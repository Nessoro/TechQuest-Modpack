# Closure ledger

Initial scope: conversation of 28 November 2026; live snapshot from GitHub before creating this PR. **No closure performed by creating this ledger.** Prior compare results are preliminary and must be refreshed before closure.

| PR | Successor | Preliminary evidence | State |
|---|---|---|---|
| #76 | #77 | Duplicate .10 reservation, diverged; weaker bridge abandoned | Pending final review |
| #75 | #77 | Ancestor; compare ahead 1, behind 0 | Pending final review |
| #74 | #77 | Ancestor; compare ahead 2, behind 0 | Pending final review |
| #72 | #73 | Ancestor of #77; invalid .7 superseded by .8 | Pending final review |
| #70 | #77 | Ancestor; source branch is base of #73 | Pending final review |
| #66 | #77 | Ancestor; stacked base for #67/#68 | Pending final review |
| #68 | #73 | Diverged from #77; verify ported mixins and tests | Pending file review |
| #67 | #77 | Version guard; earlier comparison failed, retry with exact live SHA | Pending file review |
| #63 | #77 | Diverged; check additive tags | Pending file review |
| #62 | #77 | Diverged; check range and migration | Pending file review |
| #58 | #77 | Diverged; CORS constant observed, verify usage | Pending file review |

Protected active: #73, #77, #78, #79, #71, #81, #46. Out of scope: #8, #59.

## Per-PR evidence template

- Candidate PR, head SHA, base ref:
- Successor PR, head SHA:
- Actual comparison and files reviewed:
- Required changes preserved / intentionally abandoned:
- Test commands and actual results, CI URLs:
- Dependent PRs and branch retention:
- Decision: safe / blocked / already closed (not automatically certified)
- Closing comment URL and verified final state:
- Reviewer/date:

## 2026-11-28 — independent live audit (first pass)

Operational head at inspection: `689187a7bc17e50be4a0f8dc4ce4520ec28ac508`; #82 open/draft, base ops/pr-closure-audit-base. Policy read; excluded PRs not individually inspected or mutated. All scoped candidates and protected PRs were open at initial snapshot. Actual changed file lists (including page 2 where necessary) compared against successor recursive Git trees, not only ancestry. Matching count includes preserved deletions.

| PR | Source SHA | Successor | Matched paths | Decision |
|---|---|---|---|---|
| #76 | 58837a25587ea29d7ad320b926589d049fd35ece | #77 | 93/112 | HOLD: missing tests/test_monstrosity_03310.py; bridge, build and probe differ |
| #75 | 8fab112290dc07a4eb73d4aee5ae5ce1d6122dc7 | #77 | 100/111 | HOLD: changed CI, tests, metadata and journal need semantic review |
| #74 | 93af3dbc56b53b08d942abf3a188194b9b6e876a | #77 | 92/106 | HOLD: tracking registration/build/tests differ; semantic review pending |
| #72 | d32be20602b9a572fe800f16f42b99e71e03531c | #73 | 19/34 | CLOSED without merge; renamed docs/spec/test preserved; version-only changes, corrected assertion and preserved journal |
| #70 | ea76d901a6f90a0f268dc1b3ff77d543eba11a0e | #77; verified direct successor #73 | 3/15 vs #77 | CLOSED without merge based on #73: source and compiled tracking class and EntityType stub identical; two erroneous stubs remain deleted, test stub count 6→12, version metadata updated; #77 validation independent |
| #66 | d47cacd8ac71674123c5d471d3361ce99c01d7d4 | #77 | 53/76 | HOLD: registry/stubs/tracking migration and tests require semantic review |
| #68 | 1cba3622e71dc7592fb278098b1d6e1454c8a90b | #73 | 17/31 | HOLD: build, tests and docs differ; lethal damage mixins retained but remaining review incomplete |
| #67 | bc449af6f5edddecd10fcae457e9d98072f7713e | #77 | 3/12 | HOLD: guard/test preserved by blob; workflow/version metadata and reservation audit pending |
| #63 | 56c29938a39e0a11dbfbf52b631bd6faa6185c1c | #77 | 50/65 | HOLD: additive damage tag and regression tests changed |
| #62 | 418785887b1c419437dba6d2d6995b76dda65e28 | #77 | 54/68 | HOLD: build and client/server installer differences need semantic review |
| #58 | 9e88f4ec74146448f363f26c59572c268934ddc2 | #77 | 0/1 | CLOSED without merge: actual scripts/check_site_browser.py comparison confirms success/403 CORS retained and all mocked API responses now use CORS constant; Pages CI passed |

Successor heads: #73 `56dab792a3ea4778bd8be2fae7140b903fa850ab`; #77 `f593ec72087e9d0f8981e32a3c55390c58a435a7`.
Closure comments and API-confirmed final states (closed, merged=false): [#58](https://github.com/Nessoro/TechQuest-Modpack/pull/58#issuecomment-7245397562), [#72](https://github.com/Nessoro/TechQuest-Modpack/pull/72#issuecomment-7245398520), [#70](https://github.com/Nessoro/TechQuest-Modpack/pull/70#issuecomment-7245399471). Branches retained; no merge or publication. #70 branch remains base of #73.
CI links (exact head): #58 Pages failed [44566649185](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/44566649185); #72 build failed [46129677793](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46129677793); #73 build [46129825684](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46129825684), validate [46129825703](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46129825703), menu smoke [46129825669](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46129825669) all success. #77 Pages [46140828834](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46140828834) and validate [46140828831](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46140828831) success; build [46140828788](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46140828788) and menu smoke [46140828797](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46140828797) failed.

Protected active snapshot (keep open; CI results only, no fresh gameplay claims):
- #73 `56dab792a3ea4778bd8be2fae7140b903fa850ab`: baseline build and menu success; dedicated server and gameplay not independently tested in this pass.
- #77 `f593ec72087e9d0f8981e32a3c55390c58a435a7`: build/menu failures.
- #78 `0b19f7aa1cd1cab232e40e46c47fdfe3d56bafe1`: [auth diagnostic failed](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46149951231).
- #79 `928e0d1da81bbff01ce9dc4376fced9aaeba3da1`: [local staging success](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46153344050), not distribution/gameplay.
- #71 `7d2b325d29334852f4d83031d442804cd1aec106`: [dedicated server recipe decoding success](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46152268087), [static crafting audit failed](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46152268140).
- #81 `aabd3c9ae95de8917e3ffe299144e1427a9493a9`: [PR evidence success](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46165619872), [push evidence failed](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46165608037).
- #46 `bfda0e1d339ca9604e2fb927eae1350fed26cd7f`: [build success](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/44528058088), [menu smoke success](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/44528058024); rollback acceptance not independently verified.

Audit workflow [46182675127](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46182675127) on original operational head: inspected job steps, both Test read-only audit logic and Read live GitHub PR states succeeded. Not a fresh local execution. Full version reservation enumeration, artifact BUILD_IDENTITY.json verification, full active PR code review and runtime/world/installer acceptance not complete; no release approved. Next focus: build/menu failure #77, authenticated delivery #78, static recipes #71, and semantic review of remaining closure candidates.

### CI job-level clarification

- #77 build [46140828788](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46140828788): actual pack/hash, Windows GUI and ClamAV jobs succeeded; required DragonRise distribution-consent/original-file-pin gate failed, publish skipped. Separate real-client smoke [46140828797](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46140828797) failed: client did not reach TitleScreen without an overlay. Root cause not established.
- #73 build [46129825684](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46129825684): version guard, pack/hash validation, isolated bootstrap tests, Windows GUI EXE smoke, immutable build identity writing, source/checksum verification and ClamAV scan all succeeded in CI. Actual artifact identity contents not independently inspected; publication skipped.
- #78 diagnostic failed authorized download/hash verification; #71 static audit log reports unresolved targets or missing runtime obtainability evidence; #81 push failure was CurseForge evidence job, Modrinth job passed. No changes to those PRs.
- Audit CI [46182675127](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46182675127), job 141095541341: 3 tests passed (ancestor not auto-certified, diverged closed missing branch, merge not safe closure); live read-only audit and snapshot upload succeeded. Prior run on original operational head, not a new local run.

## 2026-11-29 — DragonRise owner gameplay report

New scoped test PR #83 remains open at `54e3fec262daa4b1f836ed857f39b90588a69bbf` (0.3.3.14; base #81 `9504ea3b5af645fcfc0280c049d47df10677e7e0`, recipe source #71 `7d2b325d29334852f4d83031d442804cd1aec106`). Owner reported 28/29 preliminary checks passed: launch/worlds 4/4, JEI/crafting 5/5, progression 5/5, equipment 6/6, multiplayer 5/5, installer/compatibility 3/4. Failure: DragonRise disappears after update. Exact installed artifact identity and per-recipe evidence not independently supplied. Prior exact-head CI: [build/EXE/security](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46195716907) success, [client menu](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46195716889) success, [real dedicated-server recipe decoding](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46195690602) success, [static release gate](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46195716876) failure. Owner report recorded in [#83](https://github.com/Nessoro/TechQuest-Modpack/pull/83#issuecomment-7248722340) and [#71](https://github.com/Nessoro/TechQuest-Modpack/pull/71#issuecomment-7248722654). Keep both open; investigate safe retention of original JAR across client/server upgrades separately from authorized automatic delivery #78. Full 196-recipe obtainability and version-bound acceptance remain unproven. No source/game branch changes, merge, publication, or closure performed.

## 2026-11-29 — owner requested integration of verified PRs into main

Owner explicitly authorized merging verified PRs, not publication or unverified changes. Main inspected at `88a07ce659b98a83df0f8b27591722875523b436`. #73 `56dab792a3ea4778bd8be2fae7140b903fa850ab` diverged from main (22 ahead, 9 behind); #81 `9504ea3b5af645fcfc0280c049d47df10677e7e0` includes #73 (4 ahead, 0 behind), diverged from main (26 ahead, 9 behind). #83 `54e3fec262daa4b1f836ed857f39b90588a69bbf` includes #81 (1 ahead, 0 behind), transplants #71 recipe changes. #71 `7d2b325d29334852f4d83031d442804cd1aec106` is 11 ahead, 0 behind main. Main-only compare lists 57 changed paths; actual head-tree blob comparison confirms 46 identical (including retained deletion), 11 differ: .github/workflows/build-alpha.yml, .github/workflows/hybrid-armor-prototype.yml (missing from #81), README.md, build_pack.py, docs/AIRCRAFT_0.3.3_RU.md, docs/INSTALL_0.3.3_PC_RU.md, docs/index.html, modlist.json, scripts/install_client.py, scripts/install_server.py, windows-installer/Program.cs. Main-only aircraft documentation includes DragonRise text absent from #81; reconcile stale AMW references instead of blindly overwriting. Source review of Python installers shows additions for config migration and server settings, not proof of full merged-tree behavior. Preserve main-only Hybrid Warfare prototype workflow and review overlapping build/manifest/installer files.

Decision: no direct merge into main. #81 has reported keybind regression (comment 7246661089), #83 has failed DragonRise update retention (comment 7248722340), #71 full obtainability gate remains incomplete. #73 is already included in #81; no independent stacked merge. #79 is diagnostic-only. #77/#78 blocked, #46 unverified. Prepare reconciled development candidate outside #82, reserve unique version if new SHA requires it, rerun exact-tree CI and gameplay regression checks before integration; current tested artifacts immutable. #82 stays open; no protected/excluded PR changes, branch deletions, merges, or publications performed.

## 2026-11-29 — final consolidation execution: initial live audit and branch reservation

Owner's new integration specification explicitly permits #59 localization review and conditional verified merges into main; no release publication, branch deletion, #82 merge/closure, or involvement of excluded project. Main remains `88a07ce659b98a83df0f8b27591722875523b436` (0.3.3.1; Minecraft 1.21.1, NeoForge 21.1.264). Created [integration/verified-main-consolidation](https://github.com/Nessoro/TechQuest-Modpack/tree/integration/verified-main-consolidation) directly from that exact SHA; no gameplay source transferred yet. #83 is 27 ahead/9 behind main, #81 26 ahead/9 behind, common ancestor `2f6dcffef8dfe02b1bb36ad0fca0bed0f7491ec4`. Candidate comparison hit 300-file response cap; not a complete tree reconciliation. Main-only comparison lists 57 changed paths; previous 11 differences require refresh and semantic reconciliation. Current build-alpha blobs differ (main `6628d811a942ef364d0776cfcddcfe2356267f26`, #83 `fce559f36e9d9f07241dd381ed9a737cc51de745`); main-only hybrid-armor-prototype workflow is absent at #83. Preserve it.

Live heads confirmed, all listed PRs open:
- #73 `56dab792a3ea4778bd8be2fae7140b903fa850ab`; #81 `9504ea3b5af645fcfc0280c049d47df10677e7e0`; #83 `54e3fec262daa4b1f836ed857f39b90588a69bbf`; #71 `7d2b325d29334852f4d83031d442804cd1aec106`; #59 `ca92e932ddb8c695fb824d506c8b905175cba5d0`; #77 `f593ec72087e9d0f8981e32a3c55390c58a435a7`; #78 `0b19f7aa1cd1cab232e40e46c47fdfe3d56bafe1`; #79 `928e0d1da81bbff01ce9dc4376fced9aaeba3da1`; #46 `bfda0e1d339ca9604e2fb927eae1350fed26cd7f`.
- Closure candidates (no closure without successor verification): #62 `418785887b1c419437dba6d2d6995b76dda65e28`, #63 `56c29938a39e0a11dbfbf52b631bd6faa6185c1c`, #66 `d47cacd8ac71674123c5d471d3361ce99c01d7d4`, #67 `bc449af6f5edddecd10fcae457e9d98072f7713e`, #68 `1cba3622e71dc7592fb278098b1d6e1454c8a90b`, #74 `93af3dbc56b53b08d942abf3a188194b9b6e876a`, #75 `8fab112290dc07a4eb73d4aee5ae5ce1d6122dc7`, #76 `58837a25587ea29d7ad320b926589d049fd35ece`.

Exact-head CI inspected: #81 [build](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46187510086) and #83 [build](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46195716907) pack/hash, Windows GUI, ClamAV jobs passed; publish skipped. Both validate, Pages and menu smoke passed. #83 [static gate](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46195716876) failed: unresolved=[] and errors=[], but runtime_verified=false, obtainable_coverage_percent=null, server_decode_verified=false in the static report. PR-triggered [server workflow](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46195716882) compile succeeded, runtime skipped; separate [runtime run](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46195690602) had actual runtime job 141136454115 and recipe decode/existing world/restart step succeed. These do not prove complete obtainability. #71 static gate failed [46152268140](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46152268140). #59 exact-head PR-triggered run query returned empty; not proof of no other runs.

Owner comments reviewed: #81 25/28, optional BG2 three unconfirmed; [keybinding regression](https://github.com/Nessoro/TechQuest-Modpack/pull/81#issuecomment-7246661089); #83 [28/29](https://github.com/Nessoro/TechQuest-Modpack/pull/83#issuecomment-7248722340), DragonRise update retention failed. Installed artifact identity not independently supplied. Source at #83: Python scripts/mods_transaction.py and Windows Program.cs ActivateStagedMods swap entire mods directory with backup; optional JARs not retained automatically. GUI help explicitly says reimport DragonRise. Import records local SHA256 fingerprint, explicitly NOT independently verified, so receipt alone cannot authorize preservation. Preserve only supported independently pinned original JAR and dependency compatibility, with atomic rollback; do not trust filename or receipt alone. Existing options sentinel tests do not establish real keybind retention; no confirmed root cause yet. #59 scripts/audit_localizations.py prints total_placeholder_mismatches but both --strict and --require-complete exit conditions omit that count; strict gate needs a real regression test and upstream warning handling. #59 is 221 ahead/10 behind main; do not merge old logic wholesale.

No candidate version reserved: branch-name search 03315 returned none but full failed/cancelled build/version registry enumeration has not been completed. No new code tests or integrated build run, no new merge or closure, no release readiness. Work remains blocked on full three-way source reconciliation and executable integrated QA; only the integration branch and this operational audit entry were created in this pass. Keep #82 open and isolated.
