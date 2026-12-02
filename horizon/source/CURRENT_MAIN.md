# Pinned NeoForge migration source

The Horizon migration input is TechQuest **0.3.3.29**, Minecraft 1.21.1 and NeoForge 21.1.264. The frozen manifest matches Git blob `eca611920b51bc3ea3b4df58f595a5b334aba761` at commit `147f50fdd2f7f9b8ed26e3b91c421de10abb6bfe`. The Horizon build still targets its own pinned 26.3 engine and SDK. [Exact NeoForge build](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46712738685)

The [PR #82 archive inventory](https://github.com/Nessoro/TechQuest-Modpack/blob/6238843ce92a195499e705dc1a948602c1354e9c/ops/pr-closure-audit/evidence/minecraft-dependencies-03329.json) is the source of [the classified records](techquest-03329-archives.json). It contains 85 top-level feature mods, 29 top-level support libraries, two first-party archives and 88 embedded dependency declarations. Two embedded payloads have two Maven coordinates each, giving 202 unique physical archive paths from 204 records. Libraries and nested dependencies are mapped to the features using them. NeoForge or Java-specific internals can be replaced by an equivalent Horizon capability. The classification describes the source payloads. Runtime evidence and port work are organized by feature in [the roadmap](../MIGRATION_ROADMAP_RU.md).

The previous input was 0.3.3.1 at `02d4dc3bc0864ba7dc231cf0e703cf196220e55c`. Its 106 shared Modrinth pins all match the new input. The three additions are Building Wands, Inventory Essentials and Touhou Little Maid. Promaid is a new fixed external source. DragonRise moved from manual-source metadata to optional local retention in the accepted pack. Its mandatory authorized acquisition is tracked separately. The former Accelerated MC Warfare option is absent. Boss behavior and localization also changed in the first-party compatibility payload, independently of Modrinth version pins. The exact manifest delta and SHA-512 identities are stored in the classification.

Reproduce the record with the exact audit input and the previous Horizon snapshot.

```sh
git show 72ff4fc3fd7fd8cbc03fe8efc3a0b647f365adda:horizon/source/current-main.json > /tmp/techquest-0331-horizon-input.json
python horizon/tools/classify_archive_inventory.py \
  --audit /path/to/minecraft-dependencies-03329.json \
  --previous /tmp/techquest-0331-horizon-input.json \
  --output /tmp/techquest-03329-archives.json
cmp /tmp/techquest-03329-archives.json horizon/source/techquest-03329-archives.json
```

The official inventory and combined SDK workflows select an exact successful build for the pinned SHA. If its artifact expires, they check out and byte-compare the same source commit before using its own `build_pack.py --resolve-only`. The fallback resolves source inputs to build data modules. Earlier worldgen, client and server results stay attached to their own Horizon builds.
