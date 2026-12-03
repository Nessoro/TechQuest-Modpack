package dev.techquest.test;

import com.atsuishio.superbwarfare.entity.vehicle.base.VehicleEntity;
import com.github.tartaricacid.touhoulittlemaid.entity.passive.EntityMaid;
import com.google.gson.Gson;
import com.maidsmart.combat.MaidMountCompat;
import com.mojang.authlib.GameProfile;
import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.arguments.StringArgumentType;
import com.sun.management.OperatingSystemMXBean;
import io.netty.channel.embedded.EmbeddedChannel;
import java.io.IOException;
import java.lang.management.ManagementFactory;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import net.minecraft.commands.Commands;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.Connection;
import net.minecraft.network.PacketSendListener;
import net.minecraft.network.protocol.Packet;
import net.minecraft.network.protocol.PacketFlow;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.dedicated.DedicatedServer;
import net.minecraft.server.level.ClientInformation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.network.CommonListenerCookie;
import net.minecraft.server.network.ServerGamePacketListenerImpl;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.MoverType;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.phys.Vec3;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.event.RegisterCommandsEvent;
import net.neoforged.neoforge.event.level.ChunkEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;

@Mod("techquest_transport_probe")
public final class TransportProbe {
    private static final Gson JSON = new Gson();
    private static final Set<String> MODES = Set.of("idle", "walk", "stream", "air", "ground", "npc");
    private final OperatingSystemMXBean system = ManagementFactory.getPlatformMXBean(OperatingSystemMXBean.class);
    private Run run;

    public TransportProbe() {
        if (!Boolean.getBoolean("techquest.transportProbe")) return;
        NeoForge.EVENT_BUS.addListener(this::register);
        NeoForge.EVENT_BUS.addListener(this::pre);
        NeoForge.EVENT_BUS.addListener(this::post);
        NeoForge.EVENT_BUS.addListener(this::chunk);
    }

    private void register(RegisterCommandsEvent event) {
        var ticks = Commands.argument("ticks", IntegerArgumentType.integer(100, 2400))
            .executes(ctx -> start(ctx.getSource().getLevel(),
                StringArgumentType.getString(ctx, "name"), StringArgumentType.getString(ctx, "mode"),
                IntegerArgumentType.getInteger(ctx, "x"), IntegerArgumentType.getInteger(ctx, "z"),
                IntegerArgumentType.getInteger(ctx, "ticks")));
        var z = Commands.argument("z", IntegerArgumentType.integer(-20000, 20000)).then(ticks);
        var x = Commands.argument("x", IntegerArgumentType.integer(-20000, 20000)).then(z);
        var mode = Commands.argument("mode", StringArgumentType.word()).then(x);
        var name = Commands.argument("name", StringArgumentType.word()).then(mode);
        event.getDispatcher().register(Commands.literal("transportprobe")
            .requires(source -> source.getEntity() == null && source.hasPermission(4)).then(name));
    }

    private int start(ServerLevel level, String name, String mode, int x, int z, int ticks) {
        if (!(level.getServer() instanceof DedicatedServer server)
            || !server.getProperties().serverIp.equals("127.0.0.1")
            || !server.getProperties().levelName.equals("transport-baseline")
            || run != null || !name.matches("[a-z0-9_-]+") || !MODES.contains(mode)) {
            return 0;
        }
        var player = new BenchmarkPlayer(level);
        player.setNoGravity(true);
        player.setInvulnerable(true);
        double y = mode.equals("ground") || mode.equals("walk") ? 211.0 : 240.0;
        level.getChunkAt(new BlockPos(x, 211, z));
        if (y == 211.0) {
            BlockPos.MutableBlockPos floor = new BlockPos.MutableBlockPos();
            for (int dz = -160; dz <= 160; dz++) {
                for (int dx = -4; dx <= 4; dx++) {
                    level.setBlock(floor.set(x + dx, 210, z + dz), Blocks.SMOOTH_STONE.defaultBlockState(), 2);
                }
            }
        }
        player.moveTo(x + 0.5, y, z + 0.5, 0, 0);
        level.addNewPlayer(player);
        level.getChunkSource().move(player);
        VehicleEntity vehicle = null;
        EntityMaid maid = null;
        if (mode.equals("air") || mode.equals("ground") || mode.equals("npc")) {
            String id = mode.equals("ground") ? "superbwarfare:lav_150" : "superbwarfare:ah_6";
            vehicle = (VehicleEntity) BuiltInRegistries.ENTITY_TYPE.get(ResourceLocation.parse(id)).create(level);
            if (vehicle == null) throw new IllegalStateException("missing vehicle " + id);
            vehicle.moveTo(x + 0.5, y, z + 0.5, 0, 0);
            vehicle.getEntityData().set(VehicleEntity.ENERGY, 1_000_000);
            vehicle.setEngineStart(true);
            vehicle.setEngineStartOver(true);
            level.addFreshEntity(vehicle);
            Entity rider = player;
            if (mode.equals("npc")) {
                maid = (EntityMaid) BuiltInRegistries.ENTITY_TYPE
                    .get(ResourceLocation.parse("touhou_little_maid:maid")).create(level);
                if (maid == null) throw new IllegalStateException("missing maid");
                maid.moveTo(x + 0.5, y, z + 0.5, 0, 0);
                maid.tame(player);
                level.addFreshEntity(maid);
                rider = maid;
            }
            if (!rider.startRiding(vehicle, true)) throw new IllegalStateException("could not mount " + id);
        }
        run = new Run(name, mode, player, vehicle, maid, ticks);
        System.out.println("TRANSPORT armed " + name);
        return 1;
    }

    private void pre(ServerTickEvent.Pre event) {
        Run work = run;
        if (work == null) return;
        work.startTickNanos = System.nanoTime();
        if (work.warmup == 0 && work.startNanos == 0) {
            work.startNanos = work.startTickNanos;
            work.cpuStart = system.getProcessCpuTime();
            work.gcStart = gcMillis();
            work.startPos = work.vehicle == null ? work.player.position() : work.vehicle.position();
            work.startIo = diskIo();
            System.out.println("TRANSPORT measuring " + work.name);
        }
        if (work.warmup == 0 && (work.mode.equals("walk") || work.mode.equals("stream"))) {
            work.player.move(MoverType.SELF, new Vec3(0, 0, work.mode.equals("walk") ? 0.215 : 1.75));
        }
        if (work.maid != null && work.vehicle != null) {
            Vec3 target = new Vec3(work.origin.x, 244, work.origin.z + 2400);
            if (MaidMountCompat.drive(work.vehicle, target, 1.0, work.maid) && work.warmup == 0) {
                work.npcControlTicks++;
            }
            work.player.setPos(work.vehicle.getX(), work.vehicle.getY(), work.vehicle.getZ());
        } else if (work.vehicle != null) {
            work.vehicle.setForwardInputDown(true);
            work.vehicle.setUpInputDown(work.mode.equals("air") && work.vehicle.getY() < 250);
            if (work.mode.equals("air")) work.vehicle.setXRot(10);
        }
    }

    private void post(ServerTickEvent.Post event) {
        Run work = run;
        if (work == null) return;
        work.player.serverLevel().getChunkSource().move(work.player);
        if (work.warmup > 0) {
            work.warmup--;
            return;
        }
        if (work.startNanos == 0) return;
        long end = System.nanoTime();
        work.samples.add((end - work.startTickNanos) / 1e6);
        var memory = Runtime.getRuntime();
        work.peakHeap = Math.max(work.peakHeap, memory.totalMemory() - memory.freeMemory());
        if (work.samples.size() < work.ticks) return;
        run = null;
        double wall = (end - work.startNanos) / 1e9;
        var result = new LinkedHashMap<String, Object>();
        result.put("name", work.name);
        result.put("mode", work.mode);
        result.put("ticks", work.ticks);
        result.put("seconds", wall);
        result.put("average_tps", Math.min(20.0, work.ticks / wall));
        result.put("cpu_equivalent_cores", (system.getProcessCpuTime() - work.cpuStart) / 1e9 / wall);
        result.put("peak_java_heap_bytes", work.peakHeap);
        result.put("gc_collection_millis", gcMillis() - work.gcStart);
        result.put("disk_io_bytes", ioDelta(work.startIo, diskIo()));
        result.put("loaded_chunks", work.loaded);
        result.put("new_chunk_load_events", work.generated);
        result.put("loaded_chunks_per_second", work.loaded / wall);
        Vec3 endPos = work.vehicle == null ? work.player.position() : work.vehicle.position();
        result.put("horizontal_distance", endPos.subtract(work.startPos).horizontalDistance());
        result.put("vertical_delta", endPos.y - work.startPos.y);
        result.put("still_mounted", work.vehicle != null && (work.maid == null
            ? work.player.getVehicle() : work.maid.getVehicle()) == work.vehicle);
        result.put("npc_control_ticks", work.npcControlTicks);
        work.samples.sort(Comparator.naturalOrder());
        result.put("median_mspt", percentile(work.samples, 0.5));
        result.put("p95_mspt", percentile(work.samples, 0.95));
        result.put("p99_mspt", percentile(work.samples, 0.99));
        work.player.stopRiding();
        if (work.maid != null) work.maid.discard();
        if (work.vehicle != null) work.vehicle.discard();
        work.player.serverLevel().removePlayerImmediately(work.player, Entity.RemovalReason.DISCARDED);
        work.player.testChannel.finishAndReleaseAll();
        try {
            Files.writeString(Path.of("transport-" + work.name + ".json"), JSON.toJson(result) + "\n");
        } catch (IOException e) {
            throw new IllegalStateException("benchmark result write failed", e);
        }
        System.out.println("TRANSPORT done " + work.name);
    }

    private void chunk(ChunkEvent.Load event) {
        if (run == null || run.startNanos == 0 || event.getLevel() != run.player.serverLevel()) return;
        run.loaded++;
        if (event.isNewChunk()) run.generated++;
    }

    private static double percentile(ArrayList<Double> samples, double quantile) {
        return samples.get((int) Math.ceil(samples.size() * quantile) - 1);
    }

    private static long gcMillis() {
        return ManagementFactory.getGarbageCollectorMXBeans().stream()
            .mapToLong(bean -> Math.max(0, bean.getCollectionTime())).sum();
    }

    private static Map<String, Long> diskIo() {
        var counts = new LinkedHashMap<String, Long>();
        try {
            for (String line : Files.readAllLines(Path.of("/proc/self/io"))) {
                String[] parts = line.split(": ");
                if (parts[0].equals("read_bytes") || parts[0].equals("write_bytes")) counts.put(parts[0], Long.parseLong(parts[1]));
            }
        } catch (IOException ignored) {
            // Block-device accounting is only available on the Linux test runner.
        }
        return counts;
    }

    private static Map<String, Long> ioDelta(Map<String, Long> start, Map<String, Long> end) {
        var delta = new LinkedHashMap<String, Long>();
        end.forEach((key, bytes) -> { if (start.containsKey(key)) delta.put(key, bytes - start.get(key)); });
        return delta;
    }

    private static final class Run {
        final String name, mode;
        final BenchmarkPlayer player;
        final VehicleEntity vehicle;
        final EntityMaid maid;
        final Vec3 origin;
        final int ticks;
        final ArrayList<Double> samples = new ArrayList<>();
        int warmup = 100, npcControlTicks;
        long startTickNanos, startNanos, cpuStart, gcStart, loaded, generated, peakHeap;
        Vec3 startPos;
        Map<String, Long> startIo;
        Run(String name, String mode, BenchmarkPlayer player, VehicleEntity vehicle, EntityMaid maid, int ticks) {
            this.name = name;
            this.mode = mode;
            this.player = player;
            this.vehicle = vehicle;
            this.maid = maid;
            this.origin = player.position();
            this.ticks = ticks;
        }
    }

    private static final class BenchmarkPlayer extends ServerPlayer {
        private final EmbeddedChannel testChannel;

        BenchmarkPlayer(ServerLevel level) {
            super(level.getServer(), level, new GameProfile(UUID.randomUUID(), "TransportProbe"), ClientInformation.createDefault());
            var transport = new Connection(PacketFlow.SERVERBOUND);
            testChannel = new EmbeddedChannel(transport);
            connection = new ServerGamePacketListenerImpl(level.getServer(), transport, this,
                CommonListenerCookie.createInitial(getGameProfile(), false)) {
                @Override public void send(Packet<?> packet) { }
                @Override public void send(Packet<?> packet, PacketSendListener listener) { }
            };
        }
    }
}
