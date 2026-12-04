package dev.techquest.test;

import com.atsuishio.superbwarfare.entity.vehicle.base.VehicleEntity;
import com.atsuishio.superbwarfare.init.ModKeyMappings;
import com.atsuishio.superbwarfare.network.message.send.MouseMoveMessage;
import com.github.tartaricacid.touhoulittlemaid.entity.passive.EntityMaid;
import com.google.gson.Gson;
import com.maidsmart.combat.MaidRideKit;
import com.maidsmart.patrol.MaidTravelTarget;
import com.sun.management.OperatingSystemMXBean;
import java.io.IOException;
import java.lang.management.ManagementFactory;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import net.minecraft.client.Minecraft;
import net.minecraft.client.server.IntegratedServer;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.Blocks;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.client.event.ClientTickEvent;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.event.entity.player.PlayerInteractEvent;
import net.neoforged.neoforge.event.level.ChunkEvent;
import net.neoforged.neoforge.event.level.ChunkTicketLevelUpdatedEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;
import net.neoforged.neoforge.network.PacketDistributor;

/** Test-only observer for a single-player copy of the exact accepted pack. */
@Mod(value = "techquest_vehicle_calibration", dist = Dist.CLIENT)
public final class VehicleCalibration {
    private static final Gson JSON = new Gson();
    private static final int WARMUP = 180;
    private static final int MEASURE = 180;
    private static final int LAUNCH_Y = 201;
    private static final int ROUTE_LENGTH = 352;
    private static final int ROUTE_SPACING = 1024;

    private enum Case { GROUND, AIR, PROMAID }

    private final Path output;
    private final List<Case> cases;
    private final BlockPos routeOrigin;
    private final String terrain;
    private final OperatingSystemMXBean operatingSystem =
        ManagementFactory.getPlatformMXBean(OperatingSystemMXBean.class);
    private final List<Trial> trials = new ArrayList<>();
    private final List<Sample> samples = new ArrayList<>(MEASURE + 1);
    private volatile Case input;
    private volatile boolean finished;
    private volatile int tick;
    private volatile Network network = new Network(0, 0);
    private VehicleEntity vehicle;
    private EntityMaid maid;
    private long preTick, startTime, cpuStart, gcStart;
    private DiskIo ioStart;
    private long loaded, generated, effectiveTicketChanges, raisedTickets, loweredTickets;
    private boolean profiling, failed;
    private int index;
    private int stagingTicks;
    private int pitchCommands;

    public VehicleCalibration() {
        String directory = System.getProperty("techquest.vehicleCalibration.output");
        output = directory == null ? null : Path.of(directory).toAbsolutePath();
        String selection = System.getProperty("techquest.vehicleCalibration.case", "all");
        int repetitions = Integer.getInteger("techquest.vehicleCalibration.repetitions", 1);
        if (repetitions < 1 || repetitions > 3 || selection.equals("all") && repetitions != 1) {
            throw new IllegalArgumentException("repeat one calibration case at most three times");
        }
        cases = selection.equals("all") ? List.of(Case.values())
            : java.util.Collections.nCopies(repetitions, Case.valueOf(selection));
        String origin = System.getProperty("techquest.vehicleCalibration.origin");
        routeOrigin = origin == null ? null : parseOrigin(origin);
        terrain = System.getProperty("techquest.vehicleCalibration.terrain", "legacy");
        if (output == null || !Files.isRegularFile(Path.of(".techquest-vehicle-calibration"))) return;
        NeoForge.EVENT_BUS.addListener(this::inputs);
        NeoForge.EVENT_BUS.addListener(this::pre);
        NeoForge.EVENT_BUS.addListener(this::post);
        NeoForge.EVENT_BUS.addListener(this::chunkLoad);
        NeoForge.EVENT_BUS.addListener(this::ticketChange);
    }

    private static BlockPos parseOrigin(String origin) {
        String[] parts = origin.split(",", -1);
        if (parts.length != 2) throw new IllegalArgumentException("expected a route origin x,z");
        return new BlockPos(Integer.parseInt(parts[0]), LAUNCH_Y, Integer.parseInt(parts[1]));
    }

    private void inputs(ClientTickEvent.Pre event) {
        Minecraft client = Minecraft.getInstance();
        if (client.getSingleplayerServer() == null || client.player == null) return;
        if (finished && Files.isRegularFile(output.resolve("stop"))) {
            client.stop();
            return;
        }
        Case current = input;
        boolean playerDriving = current == Case.GROUND || current == Case.AIR;
        ModKeyMappings.MOVE_FORWARD.setDown(playerDriving);
        client.options.keyUp.setDown(playerDriving);
        if (terrain.equals("legacy") && current == Case.AIR && tick > 100
            && client.player.getVehicle() instanceof VehicleEntity flight) {
            double pitch = Math.clamp((15.0 - flight.getXRot()) / 10.0, -1.0, 1.0);
            PacketDistributor.sendToServer(new MouseMoveMessage(0.0, pitch));
        }
        if (client.player.tickCount % 20 == 0) {
            var connection = client.player.connection.getConnection();
            network = new Network(connection.getAverageSentPackets(), connection.getAverageReceivedPackets());
        }
    }

    private void pre(ServerTickEvent.Pre event) {
        preTick = System.nanoTime();
        // The stock mouse packet calls mouseInput. Clock the same input once
        // per server tick to remove render rate from the replay controller.
        if (!terrain.equals("legacy") && input == Case.AIR && tick > 100 && vehicle != null) {
            double pitch = Math.clamp((15.0 - vehicle.getXRot()) / 10.0, -1.0, 1.0);
            vehicle.mouseInput(0.0, pitch);
            pitchCommands++;
        }
    }

    private void post(ServerTickEvent.Post event) {
        if (finished || !(event.getServer() instanceof IntegratedServer server) || server.isPublished()
            || server.getPlayerList().getPlayers().size() != 1) return;
        ServerPlayer player = server.getPlayerList().getPlayers().getFirst();
        if (player.serverLevel() != server.overworld()) return;
        try {
            if (!profiling && server.getTickCount() > 200) {
                command(server, "spark profiler start --thread *");
                command(server, "jfr start");
                profiling = true;
            }
            if (!profiling) return;
            if (vehicle == null) {
                Case next = cases.get(index);
                if (!terrain.equals("legacy") && stagingTicks++ == 0) {
                    int z = routeZ() + (terrain.equals("warm") ? ROUTE_LENGTH / 2 : 6);
                    player.connection.teleport(routeX(next) + 0.5, LAUNCH_Y + 2, z + 0.5, 0, 0);
                    player.setNoGravity(true);
                    player.setInvulnerable(true);
                }
                if (terrain.equals("legacy") || stagingTicks >= 180) setup(player, next);
                return;
            }
            tick++;
            if (tick >= WARMUP) record(player);
            if (tick == WARMUP + MEASURE) finishTrial(server, player);
        } catch (RuntimeException exception) {
            failed = true;
            System.out.println("TECHQUEST VEHICLE CALIBRATION FAILED: " + exception);
            exception.printStackTrace();
            if (vehicle != null) cleanup(player);
            finish(server);
        }
    }

    private void setup(ServerPlayer player, Case next) {
        int x = routeX(next);
        int originZ = routeZ();
        int length = next == Case.GROUND ? ROUTE_LENGTH : 16;
        var level = player.serverLevel();
        BlockPos.MutableBlockPos floor = new BlockPos.MutableBlockPos();
        for (int z = -6; z < length; z++) {
            for (int dx = -5; dx <= 5; dx++) {
                level.setBlock(floor.set(x + dx, LAUNCH_Y - 1, originZ + z), Blocks.SMOOTH_STONE.defaultBlockState(), 2);
            }
        }
        player.connection.teleport(x + 0.5, LAUNCH_Y, originZ + 6.5, 0, 0);
        player.setNoGravity(false);
        player.setInvulnerable(true);
        String id = next == Case.GROUND ? "superbwarfare:lav_150" : "superbwarfare:ah_6";
        vehicle = (VehicleEntity) requireEntity(id, player);
        vehicle.moveTo(x + 0.5, LAUNCH_Y, originZ + 6.5, 0, 0);
        vehicle.setEnergy(vehicle.getMaxEnergy());
        if (vehicle.getEnergy() <= 0 || !level.addFreshEntity(vehicle)) {
            throw new IllegalStateException("cannot deploy a charged vehicle");
        }
        if (next == Case.PROMAID) {
            maid = (EntityMaid) requireEntity("touhou_little_maid:maid", player);
            maid.moveTo(x - 1.5, LAUNCH_Y, originZ + 6.5, 0, 0);
            maid.tame(player);
            if (!level.addFreshEntity(maid)) throw new IllegalStateException("cannot add pilot");
            bind(player, maid, vehicle);
            MaidTravelTarget.set(maid, new net.minecraft.world.phys.Vec3(x + 0.5, 245, originZ + 700));
        }
        if (!player.startRiding(vehicle, true)) throw new IllegalStateException("cannot mount observer");
        if (vehicle.getFirstPassenger() != (maid == null ? player : maid)) {
            throw new IllegalStateException("wrong driver at setup");
        }
        input = next;
        System.out.println("TECHQUEST VEHICLE CALIBRATION ARMED " + next);
    }

    private int routeX(Case next) {
        if (routeOrigin == null) return 16 + 32 * next.ordinal();
        if (terrain.equals("legacy") || cases.size() == 1) return routeOrigin.getX();
        return routeOrigin.getX() + ROUTE_SPACING * next.ordinal();
    }

    private int routeZ() {
        return routeOrigin == null ? 0 : routeOrigin.getZ();
    }

    private int residentRouteChunks(ServerPlayer player) {
        int x = routeX(input) >> 4;
        int chunks = 0;
        for (int z = routeZ() >> 4; z <= (routeZ() + ROUTE_LENGTH - 1) >> 4; z++) {
            if (player.serverLevel().getChunkSource().getChunkNow(x, z) != null) chunks++;
        }
        return chunks;
    }

    private static Entity requireEntity(String id, ServerPlayer player) {
        var entity = BuiltInRegistries.ENTITY_TYPE.get(ResourceLocation.parse(id)).create(player.serverLevel());
        if (entity == null) throw new IllegalStateException("missing entity " + id);
        return entity;
    }

    private static void bind(ServerPlayer owner, EntityMaid pilot, VehicleEntity helicopter) {
        var baton = BuiltInRegistries.ITEM.get(ResourceLocation.parse("maid_smart:ride_baton"));
        ItemStack original = owner.getMainHandItem();
        owner.setItemInHand(InteractionHand.MAIN_HAND, new ItemStack(baton));
        try {
            NeoForge.EVENT_BUS.post(new PlayerInteractEvent.EntityInteract(owner, InteractionHand.MAIN_HAND, helicopter));
            NeoForge.EVENT_BUS.post(new PlayerInteractEvent.EntityInteract(owner, InteractionHand.MAIN_HAND, pilot));
        } finally {
            owner.setItemInHand(InteractionHand.MAIN_HAND, original);
        }
        if (!MaidRideKit.isBatonBound(pilot) || helicopter.getFirstPassenger() != pilot) {
            throw new IllegalStateException("Promaid did not bind the copter pilot to seat zero");
        }
    }

    private void record(ServerPlayer player) {
        long now = System.nanoTime();
        int residentChunks = terrain.equals("legacy") ? -1 : residentRouteChunks(player);
        if (tick == WARMUP) {
            startTime = now;
            cpuStart = operatingSystem.getProcessCpuTime();
            gcStart = gcMillis();
            ioStart = diskIo();
            loaded = generated = effectiveTicketChanges = raisedTickets = loweredTickets = 0;
            pitchCommands = 0;
        }
        var runtime = Runtime.getRuntime();
        Entity pilot = maid == null ? player : maid;
        samples.add(new Sample(tick, System.currentTimeMillis(), (now - startTime) / 1e6,
            (now - preTick) / 1e6, vehicle.getX(), vehicle.getY(), vehicle.getZ(),
            vehicle.getDeltaMovement().horizontalDistance(), vehicle.getXRot(), vehicle.getYRot(),
            vehicle.getEnergy(), vehicle.getHealth(), vehicle.getMainEngineHealth(), vehicle.getPower(),
            vehicle.forwardInputDown(), vehicle.getEngineStart(), vehicle.getEngineStartOver(), vehicle.onGround(),
            vehicle.getFirstPassenger() == pilot, vehicle.getSeatIndex(pilot), vehicle.tickCount,
            maid == null ? 0 : maid.tickCount, maid != null && MaidRideKit.isBatonBound(maid),
            maid != null && MaidTravelTarget.active(maid), player.serverLevel().getChunkSource().getLoadedChunksCount(),
            runtime.totalMemory() - runtime.freeMemory(), network, residentChunks, pitchCommands,
            player.serverLevel().getServer().getTickCount()));
    }

    private void finishTrial(IntegratedServer server, ServerPlayer player) {
        var trial = new Trial(cases.get(index).name(), vehicle.computed().getEngineType().name(), terrain,
            (operatingSystem.getProcessCpuTime() - cpuStart) / 1e6, gcMillis() - gcStart,
            diskIo().minus(ioStart), loaded, generated, effectiveTicketChanges, raisedTickets, loweredTickets,
            List.copyOf(samples));
        trials.add(trial);
        writeTrials();
        cleanup(player);
        if (++index == cases.size()) finish(server);
    }

    private void cleanup(ServerPlayer player) {
        input = null;
        player.stopRiding();
        if (maid != null) {
            MaidTravelTarget.clear(maid);
            maid.discard();
        }
        vehicle.discard();
        maid = null;
        vehicle = null;
        tick = 0;
        stagingTicks = 0;
        samples.clear();
    }

    private void finish(IntegratedServer server) {
        command(server, "jfr stop");
        command(server, "spark profiler stop --save-to-file");
        writeTrials();
        finished = true;
        System.out.println("TECHQUEST VEHICLE CALIBRATION FINISHED");
    }

    private void writeTrials() {
        try {
            Files.writeString(output.resolve("trace.json"), JSON.toJson(new Trace(failed, trials)) + "\n");
        } catch (IOException exception) {
            throw new IllegalStateException("cannot write transport trace", exception);
        }
    }

    private static void command(IntegratedServer server, String command) {
        server.getCommands().performPrefixedCommand(server.createCommandSourceStack(), command);
    }

    private void chunkLoad(ChunkEvent.Load event) {
        if (tick < WARMUP || vehicle == null || event.getLevel() != vehicle.level()) return;
        loaded++;
        if (event.isNewChunk()) generated++;
    }

    private void ticketChange(ChunkTicketLevelUpdatedEvent event) {
        if (tick < WARMUP || vehicle == null || event.getLevel() != vehicle.level()) return;
        int oldLevel = event.getOldTicketLevel();
        int newLevel = event.getNewTicketLevel();
        if (newLevel == oldLevel) return;
        effectiveTicketChanges++;
        if (newLevel < oldLevel) raisedTickets++;
        else loweredTickets++;
    }

    private static long gcMillis() {
        return ManagementFactory.getGarbageCollectorMXBeans().stream()
            .mapToLong(bean -> Math.max(0, bean.getCollectionTime())).sum();
    }

    private static DiskIo diskIo() {
        long read = 0;
        long write = 0;
        try {
            for (String line : Files.readAllLines(Path.of("/proc/self/io"))) {
                if (line.startsWith("read_bytes: ")) read = Long.parseLong(line.substring(12));
                if (line.startsWith("write_bytes: ")) write = Long.parseLong(line.substring(13));
            }
        } catch (IOException exception) {
            throw new IllegalStateException("Linux I/O counters unavailable", exception);
        }
        return new DiskIo(read, write);
    }

    private record DiskIo(long readBytes, long writeBytes) {
        DiskIo minus(DiskIo previous) {
            return new DiskIo(readBytes - previous.readBytes, writeBytes - previous.writeBytes);
        }
    }

    private record Network(float clientSentPackets, float clientReceivedPackets) {}

    private record Sample(int tick, long epochMillis, double elapsedMs, double mspt, double x, double y, double z,
                          double horizontalVelocity, float pitch, float yaw, int energy, float health,
                          float mainEngineHealth, float power, boolean forward, boolean engineStarted,
                          boolean engineReady, boolean onGround, boolean driver, int seat, int vehicleTick,
                          int maidTick, boolean batonBound, boolean targetActive, int chunksLoaded, long heapBytes,
                          Network network, int residentRouteChunks, int pitchCommands, int serverTick) {}

    private record Trial(String scenario, String engineType, String terrain, double cpuMs, long gcCollectionMs, DiskIo diskIo,
                         long chunkLoads, long newChunkLoads, long ticketLevelChanges, long raisedTickets,
                         long loweredTickets, List<Sample> samples) {}

    private record Trace(boolean fixtureFailed, List<Trial> trials) {}
}
