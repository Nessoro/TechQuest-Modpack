# Touhou Little Maid — isolated experiment

**Тестирование, добавление в main пока нет необходимости.**

TEST ONLY — do not merge into main or publish as a stable release without explicit owner approval.

Goal: determine whether Touhou Little Maid alone (plus mandatory dependencies) enables NPC control of Superb Warfare and DragonRise aircraft in TechQuest.

- Use Minecraft 1.21.1 / NeoForge / Java 21, matching the existing TechQuest profile. Verify official releases and required dependencies before pinning any versions or hashes.
- Install only Touhou Little Maid and dependencies required by the selected release in an isolated test profile. Do not add Promaid or Doggie's New Vehicle at this stage. Keep Superb Warfare and DragonRise versions unchanged. Use a disposable world, not a production save.
- Verify client launch, NPC acquisition and boarding, whether NPCs can independently take off, fly, land, and control vehicles from both Superb Warfare and DragonRise. Record exact steps, available controls, errors and observed limitations. Check server startup if feasible.
- Provide a test installer/artifact or precise local installation instructions, official download links, pinned versions and actual CI/runtime results. Do not claim successful autonomous flight without observing it.
- No gameplay rebalance, version bump, recipe changes, or changes to unrelated mods. No merge or stable release.

Initial state: experiment specification only; no mod installation or runtime test has been performed.
