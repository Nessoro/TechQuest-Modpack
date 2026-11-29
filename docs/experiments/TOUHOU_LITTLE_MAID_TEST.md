# Touhou Little Maid — isolated experiment

**Тестирование, добавление в main пока нет необходимости.**

TEST ONLY — do not merge into main or publish as a stable release without explicit owner approval.

Goal: determine whether Touhou Little Maid alone (plus mandatory dependencies) enables NPC control of Superb Warfare and DragonRise aircraft in TechQuest.

- Use Minecraft 1.21.1 / NeoForge / Java 21, matching the existing TechQuest profile. Verify official releases and required dependencies before pinning any versions or hashes.
- Install only Touhou Little Maid and dependencies required by the selected release in an isolated test profile. Do not add Promaid or Doggie's New Vehicle at this stage. Keep Superb Warfare and DragonRise versions unchanged. Use a disposable world, not a production save.
- Verify client launch, NPC acquisition and boarding, whether NPCs can independently take off, fly, land, and control vehicles from both Superb Warfare and DragonRise. Record exact steps, available controls, errors and observed limitations. Check server startup if feasible.
- Provide a test installer/artifact or precise local installation instructions, official download links, pinned versions and actual CI/runtime results. Do not claim successful autonomous flight without observing it.
- No gameplay rebalance, version bump, recipe changes, or changes to unrelated mods. No merge or stable release.

## Implementation and evidence

- Base TechQuest 0.3.3.1; NeoForge 21.1.264, Java 21. Existing mod entries and locks preserved.
- Touhou Little Maid 1.4.6-neoforge+mc1.21.1, Modrinth project R0bDWFAW/version X9LKPySd, client and server required. Original JAR SHA-512 and NeoForge metadata verified in [Actions run 46246398091](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46246398091); no new mandatory library identified. KubeJS integration optional. The initial full build failed four historical exact-count assertions (82 vs 83); the assertions are updated for this isolated branch, not suppressed.
- Official release: https://modrinth.com/mod/touhou-little-maid/version/X9LKPySd . Upstream 1.4.0 release notes document seat assignment and mounted combat, requiring SBW >=0.8.7.1: https://modrinth.com/mod/touhou-little-maid/version/YNhJ0P2x . Neither autonomous flight nor ground locomotion is established by that evidence.
- DragonRise Reforge 1.5.1 remains an optional original manual import from https://www.curseforge.com/minecraft/mc-mods/sbw-drr/files/9208025 ; use the identical original JAR on both sides. Do not treat baseline CI as DragonRise runtime coverage.

## Windows manual test (RU)

1. Open the PR's latest successful Build TechQuest alpha run (verify its head SHA and security audit); download TechQuest-Windows-GUI-Installer, extract `TechQuest_0.3.3.12_T.exe`. Owner-assigned installer number: `0.3.3.12_T` (PR #85 experiment only); PR #71's assigned installer number is `0.3.3.12`. The embedded modpack version remains `0.3.3.1`. Use a separate test directory. No modpack version bump or release.
2. Use a new game directory e.g. C:\\Minecraft\\TechQuest-Pilot85, never a production save. Select NeoForge 21.1.264 in the official Launcher with Java 21. For the second test phase, manually import the original DragonRise JAR into mods (and server mods for multiplayer). First test SBW alone.
3. Create a disposable Creative world with cheats. Search Creative inventory/JEI for Maid Spawn Egg (not Fairy Maid); spawn the maid, offer Image Cake by right-click to tame if needed, and check ownership/follow behavior. Alternatively use the initial Soul Spell or altar as described in the in-game guide Memorizable Gensokyo. If item names differ, use JEI and tab completion, not assumed IDs.
4. Open the maid UI (right-click), select Gun task, provide compatible equipment/ammunition for in-game hostile mobs. Test unmounted combat first. With an empty driver's seat, use a saddle to pick up the maid and right-click the vehicle to seat her. Check passenger behavior separately. This is manual boarding, not autonomous piloting. No dedicated Pilot task is confirmed; do not invent one.
5. Record separately: unaided approach/boarding, engine start, takeoff, sustained controlled flight, steering, landing, dismount and engagement of hostile Minecraft mobs without player control; test fixed-wing and helicopter if available, then DragonRise aircraft. Ground: test starting, acceleration, steering, braking, obstacle avoidance and mounted combat. Repeat with no player in vehicle; distinguish mounted combat from locomotion. Record vehicle IDs, task, seat, inputs, video/logs and pass/fail/blocked per case.
6. Dedicated server: install same manifest, Java 21 and NeoForge 21.1.264, use disposable world, connect two clients, test owner controls, reconnect, save/reload, chunk unload/reload, and entity cleanup. Compare baseline vs pilot at same world seed, render/simulation distance, RAM and JVM flags; measure FPS/1% lows, RAM, TPS/MSPT with 0, 1, 5 and 10 maids for at least 5 minutes per case. Record median and worst observed values. No performance claims without measurements.

Runtime tests are pending. CI packaging and checksum validation are not Minecraft gameplay or dedicated-server startup. Keep PR #85 open as draft; no stable release or merge.
