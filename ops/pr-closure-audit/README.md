# TechQuest PR closure audit — isolated operations only

**DO NOT MERGE INTO MAIN OR ANY GAME RELEASE BRANCH.** This long-lived draft PR targets only `ops/pr-closure-audit-base`. It is a coordination and evidence ledger, not a modpack candidate. No version bump, mod changes, installer changes or release are intended.

## Objective

Audit safe closure of obsolete Minecraft pull requests and preserve useful changes, exact source SHAs, branches, build reservations and artifacts. Horizon (#8) and localization (#59) are handled independently. Keep #46, #78 and #79 open unless the owner changes their scope. Keep the permanent audit PR #82 open on its isolated base.

## Procedure

1. Refresh live PR states, head/base refs, merge state, compare status, and current successor files. Never assume a closed PR was merged.
2. Inspect each candidate's actual diff against its successor. Ancestry alone does not prove that later changes did not revert functionality. Diverged history requires file-level comparison and relevant tests. Record intentional omissions. If a source branch is still a base of another PR, keep that branch intact.
3. Record the exact candidate/successor SHA, test and CI URLs/results, paths, reason and preservation verdict in `closure-ledger.md`. If a needed change is missing, create a separately reviewed game consolidation branch; never place game changes here. Check unique version reservations before building changed game content.
4. Only an explicitly authorized human/agent closes PRs after evidence is recorded. Add a closing comment linking to successor and audit record. Do not merge, delete branches/tags or publish releases. Re-fetch state and verify after each action. If a head changed since review, re-audit.
5. Run `python ops/pr-closure-audit/check.py` with `GH_TOKEN` (read-only access) or `GITHUB_TOKEN`. The audit reports live state, successor ancestry, source branch availability, active children and closure warnings. It does not close, merge or modify anything. A closed PR is not automatically certified as safe. Review ledger and tests separately.

## Required review

Boss-only tracking, EntityType.getKey linkage, Cataclysm range migration, scoped Incoming lethal and partial damage, scripted immunity, version reservation/BUILD_IDENTITY, browser CORS, docs/tests. Preserve owner-tested 0.3.3.8; do not treat 0.3.3.11's failed menu test as playable. DragonRise and construction feature PRs remain active. Do not expose secrets, accept EULA on the owner's behalf, or claim test outcomes not observed.

## Execution

The optional CI runs on pushes to this audit head and on PRs targeting the audit base. GitHub schedules and workflow_dispatch normally require workflow presence on default branch; this workflow is intentionally not merged there. To refresh the audit without changing game code, run the script locally or push an audit-only ledger update. Do not schedule background work by modifying main.

Report in Russian; AI-facing instructions in English. This record is a snapshot of the conversation's closure decisions, not a full raw conversation export.
