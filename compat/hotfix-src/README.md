# Better Zoom 3.1.1 early client-config hotfix

The normal Better Zoom JAR stays an original SHA-pinned Modrinth download; TechQuest
does **not** distribute a modified third-party Better Zoom binary.

In repeated headless NeoForge 21.1.264 startup tests, Better Zoom 3.1.1
`ZoomHandler.onClientTick` called `Config.HOLD_TO_ZOOM.get()` before NeoForge
loaded the CLIENT config, causing an `IllegalStateException` and blocking
the main menu. The first-party, client-only Mixin skips *only* early ticks until
`Config.SPEC.isLoaded()`; normal zoom behavior runs once loading finishes.

The source is `compat/hotfix-src/techquest/compat/mixin/BetterZoomEarlyTickMixin.java`.
The corresponding Java 21 class was compiled using `javac --release 21 -g:none`
and minimal type-only stubs matching the pinned NeoForge 21.1.264,
Better Zoom 3.1.1, and SpongePowered Mixin APIs. **Only the compiled
`BetterZoomEarlyTickMixin.class` is included in the compatibility JAR;**
compilation stubs are not distributed.

The Mixin is registered in `compat/techquest-compat/META-INF/neoforge.mods.toml`
as `techquest-compat.mixins.json`. Do not update Better Zoom without
revalidating the target method and real client startup. A menu-only
smoke test cannot prove in-game zoom behavior or keyboard conflict freedom.

**Important annotation retention:** SpongePowered `@Mixin` uses
`RetentionPolicy.CLASS` and must be encoded as a
`RuntimeInvisibleAnnotations` class attribute. `@Inject` and `@At` remain
`RetentionPolicy.RUNTIME`. An earlier stub compile accidentally used RUNTIME
for `@Mixin`, leading to the observable “missing an @Mixin annotation”
error at launch. The checked-in class uses the correct invisible annotation.


## Incoming 3.10.4 lethal-hit bridge (TechQuest 0.3.3.8)

The new `IncomingLethalCapMixin.java` targets only the Cataclysm `LLibrary_Boss_Monster.hurt` `Math.min(DamageCap(), amount)` expression. It leaves all upstream special boss guards and downstream LivingEntity combat handling intact. It does not set health directly or inject bypass-invulnerability tags. The compiled Java21 class is included in `techquest-compat-1.0.0.jar` and built deterministically from its source by the pack builder using 12 first-party type-only stubs. Unlike the client-only zoom mixin, this is a common client/server mixin. Real-game and multiplayer lethal-hit acceptance still required.


0.3.3.8 inherits the `BossTrackingRangeMixin` fix from 0.3.3.6: `EntityType.getKey(type)` replaces invalid direct `BuiltInRegistries.ENTITY_TYPE` field linkage. The first-party Incoming Mixins use the resulting 12 (not 14) type-only compilation stubs. Do not restore the two incorrect registry stubs.

## Boss compatibility on the 0.3.3.21 baseline

`BossTrackingRangeMixin` also applies the 14-chunk tracking floor to
`legendary_monsters:the_obliterator`. Rebuild its checked-in class with the same
Java 21 command used by `tests/test_boss_tracking_0334.py`.

`IncomingMonstrosityMixin` targets `IABoss_monster.hurt`, which receives both
body and multipart hits. It calls `getAttackState()` through the declaring
class `Internal_Animation_Monster`. In 0.3.3.11 the inherited `@Shadow` failed
Mixin application during loading. State 4 keeps the pinned Cataclysm cap and
attacker range on the multipart path, while the existing body guard still
rejects normal hits. Head scaling remains in Cataclysm. The existing additive
`cataclysm:bypasses_hurt_time` tag skips the separate damage bucket for the
same Incoming IDs.

`python scripts/audit_boss_targets.py` verifies the original boss JARs in both
assembled profiles. For isolated JAR inspection, pass a mods directory on the
command line. The separate `tests/runtime-boss-probe` JAR exercises in-world
behavior on the opt-in server workflow and is excluded from distributed packs.
