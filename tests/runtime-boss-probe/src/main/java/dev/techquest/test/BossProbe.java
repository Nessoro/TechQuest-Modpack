package dev.techquest.test;

import java.util.ArrayList;
import java.util.List;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.damagesource.DamageType;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.level.block.Blocks;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.event.server.ServerStartedEvent;
import net.neoforged.neoforge.event.tick.ServerTickEvent;

/** Runs only when its separate test JAR is installed in a disposable server. */
@Mod("techquest_boss_probe")
public final class BossProbe {
    private static final String MONSTROSITY = "cataclysm:netherite_monstrosity";
    private static final String LEVIATHAN = "cataclysm:the_leviathan";
    private static final List<String> CATACLYSM_TRACKED = List.of(
            "ender_golem", "ender_guardian", "netherite_monstrosity", "ignis", "the_harbinger",
            "the_leviathan", "ancient_remnant", "scylla", "clawdian", "maledictus", "the_prowler");
    private final List<Mob> guardians = new ArrayList<>();
    private int observationTicks;
    private int deathDuration;

    public BossProbe() {
        NeoForge.EVENT_BUS.addListener(this::onStarted);
        NeoForge.EVENT_BUS.addListener(this::onTick);
    }

    private static void check(boolean condition, String caseName) {
        if (!condition) throw new IllegalStateException("TechQuest boss probe FAIL: " + caseName);
        System.out.println("TechQuest boss probe: " + caseName);
    }

    private static EntityType<?> type(String id) {
        return BuiltInRegistries.ENTITY_TYPE.getOptional(ResourceLocation.parse(id)).orElseThrow();
    }

    private static Mob boss(ServerLevel world, BlockPos pos, String id) {
        Mob result = (Mob) type(id).create(world);
        if (result == null) throw new IllegalStateException("Could not create " + id);
        result.setPos(pos.getX() + 0.5, pos.getY(), pos.getZ() + 0.5);
        result.setNoGravity(true);
        result.setNoAi(true);
        return result;
    }

    private static Mob monstrosity(ServerLevel world, BlockPos pos, int state) throws ReflectiveOperationException {
        Mob result = boss(world, pos, MONSTROSITY);
        result.getClass().getMethod("setAttackState", int.class).invoke(result, state);
        return result;
    }

    private static Entity head(Mob boss) throws ReflectiveOperationException {
        var field = boss.getClass().getDeclaredField("headPart");
        field.setAccessible(true);
        return (Entity) field.get(boss);
    }

    private static DamageSource source(ServerLevel world, String id, Entity attacker) {
        ResourceKey<DamageType> key = ResourceKey.create(Registries.DAMAGE_TYPE, ResourceLocation.parse(id));
        var damageTypes = world.registryAccess().registryOrThrow(Registries.DAMAGE_TYPE);
        return new DamageSource(damageTypes.getHolderOrThrow(key), attacker);
    }

    private static float hit(Mob boss, Entity target, DamageSource source, float damage) {
        float before = boss.getHealth();
        target.hurt(source, damage);
        return before - boss.getHealth();
    }

    private static void tracking() {
        int obliterator = type("legendary_monsters:the_obliterator").clientTrackingRange();
        check(obliterator >= 14, "Obliterator tracking = " + obliterator + " chunks");
        for (String id : CATACLYSM_TRACKED) {
            check(type("cataclysm:" + id).clientTrackingRange() >= 14, id + " tracking >= 14 chunks");
        }
        for (String id : List.of("legendary_monsters:the_obliterator_clone",
                "legendary_monsters:the_obliterator_clone_armed", "minecraft:zombie")) {
            int range = type(id).clientTrackingRange();
            check(range < 14, id + " tracking control = " + range + " chunks");
        }
    }

    private static void damage(ServerLevel world, BlockPos pos) throws ReflectiveOperationException {
        Mob ordinaryBoss = monstrosity(world, pos, 0);
        float cap = (float) ordinaryBoss.getClass().getMethod("DamageCap").invoke(ordinaryBoss);
        double range = (double) ordinaryBoss.getClass().getMethod("RangeLimit").invoke(ordinaryBoss);
        Entity attacker = EntityType.ARMOR_STAND.create(world);
        if (attacker == null) throw new IllegalStateException("Could not create attack source");
        attacker.setPos(pos.getX() + 2, pos.getY(), pos.getZ());
        DamageSource nearOrdinary = source(world, "minecraft:generic", attacker);
        DamageSource incoming = source(world, "incoming:shockwave", attacker);
        float ordinary = hit(ordinaryBoss, ordinaryBoss, nearOrdinary, cap * 4);
        check(ordinary > 0 && ordinary <= cap, "Ordinary hit capped: " + ordinary + " (cap " + cap + ")");

        Mob body = monstrosity(world, pos, 0);
        Mob multipart = monstrosity(world, pos, 0);
        float partial = hit(body, body, incoming, cap * 4);
        float headDamage = hit(multipart, head(multipart), incoming, cap * 4);
        check(body.getHealth() > 0 && partial > cap, "Partial Incoming hit remains partial: " + partial);
        check(multipart.getHealth() > 0 && headDamage > partial, "Head part multiplier: " + headDamage);

        Mob protectedBody = monstrosity(world, pos, 4);
        check(hit(protectedBody, protectedBody, incoming, Float.MAX_VALUE) == 0,
                "Scripted state 4 body immunity");
        Mob protectedHead = monstrosity(world, pos, 4);
        float guardedPart = hit(protectedHead, head(protectedHead), incoming, cap * 4);
        check(protectedHead.getHealth() > 0 && guardedPart <= cap, "State 4 head keeps original cap: " + guardedPart);
        attacker.setPos(pos.getX() + range * 2 + 2, pos.getY(), pos.getZ());
        Mob distant = monstrosity(world, pos, 0);
        check(hit(distant, distant, nearOrdinary, cap * 4) == 0, "Ordinary source beyond original range");
        check(hit(protectedHead, head(protectedHead), incoming, Float.MAX_VALUE) == 0,
                "State 4 head keeps original attacker range");
        float distantPartial = hit(distant, distant, incoming, cap * 4);
        check(distant.getHealth() > 0 && Math.abs(distantPartial - partial) < 0.01f,
                "Incoming uses its supplied damage at range: " + distantPartial);
        Mob lethal = monstrosity(world, pos, 0);
        check(hit(lethal, lethal, incoming, Float.MAX_VALUE) > 0 && lethal.isDeadOrDying(),
                "Lethal Incoming hit goes through the death pipeline");
    }

    private static void leviathan(ServerLevel world, BlockPos pos) {
        DamageSource incoming = source(world, "incoming:shockwave", null);
        Mob dry = boss(world, pos, LEVIATHAN);
        check(hit(dry, dry, incoming, 100) == 0, "Dry Leviathan retains immunity");
        BlockPos pool = pos.offset(8, 0, 0);
        for (BlockPos p : BlockPos.betweenClosed(pool.offset(-5, 0, -5), pool.offset(5, 8, 5))) {
            world.setBlock(p, Blocks.WATER.defaultBlockState(), 2);
        }
        Mob wet = boss(world, pool, LEVIATHAN);
        wet.baseTick();
        float actual = hit(wet, wet, incoming, 100);
        check(actual > 0 && wet.getHealth() > 0, "Submerged Leviathan accepts partial Incoming hit: " + actual);
    }

    private void onStarted(ServerStartedEvent event) {
        try {
            ServerLevel world = event.getServer().overworld();
            BlockPos pos = world.getSharedSpawnPos().above(16);
            tracking();
            damage(world, pos);
            leviathan(world, pos);
            DamageSource incoming = source(world, "incoming:shockwave", null);
            for (int i = 0; i < 3; i++) {
                Mob guardian = boss(world, pos.offset(i * 5, 18, 0), "cataclysm:ender_guardian");
                check(world.addFreshEntity(guardian), "Guardian spawn " + (i + 1));
                var animation = guardian.getClass().getMethod("getDeathAnimation").invoke(guardian);
                deathDuration = (int) animation.getClass().getMethod("getDuration").invoke(animation);
                check(hit(guardian, guardian, incoming, Float.MAX_VALUE) > 0 && guardian.getHealth() == 0
                        && guardian.isDeadOrDying(), "Guardian reaches zero HP and enters death pipeline " + (i + 1));
                guardians.add(guardian);
            }
        } catch (ReflectiveOperationException ex) {
            throw new IllegalStateException("TechQuest boss probe: pinned Cataclysm reflection failed", ex);
        }
    }

    private void onTick(ServerTickEvent.Post event) {
        if (guardians.isEmpty()) return;
        ++observationTicks;
        if (guardians.stream().allMatch(Entity::isRemoved)) {
            System.out.println("TechQuest boss probe PASS: three unmodified Guardian death animations completed after "
                    + observationTicks + " server ticks (animation duration " + deathDuration + ")");
            guardians.clear();
        } else if (observationTicks > deathDuration + 40) {
            throw new IllegalStateException("TechQuest boss probe FAIL: Guardian lingered at zero HP for "
                    + observationTicks + " server ticks");
        }
    }
}
