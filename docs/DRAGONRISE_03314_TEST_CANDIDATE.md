# TechQuest 0.3.3.14 — isolated DragonRise test candidate

- Exact baseline: PR #81, 0.3.3.13, `9504ea3b5af645fcfc0280c049d47df10677e7e0`.
- Recipe source: PR #71, `7d2b325d29334852f4d83031d442804cd1aec106`, 196 recipes (137 vehicles, 59 items).
- New candidate only; original 0.3.3.13 and both source PRs remain untouched. No release, merge, or publication. Version guard stays enabled.
- Mod list, pins, side assignments, performance settings, existing boss/Incoming mixins and construction configs unchanged. DragonRise remains the same optional manual original CurseForge import, file 9208025. No third-party JAR distribution change.
- Test on a new dedicated profile; do not overwrite the existing installation. Copy worlds before opening them in the candidate. Both multiplayer sides need the identical original DragonRise JAR.
- Base evidence: [full build](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46187510086), [client menu](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46187510157). Source recipe evidence: [server decode](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46152264162). These do not establish candidate runtime acceptance.
- Candidate CI builds .mrpack, Windows installer, checks hashes/security and automatically tests actual server recipe decoding on trusted pushes to this branch (owner confirmed project EULA). Final obtainability gate remains fail-closed. Client menu alone is not survival, JEI, deployment, world or multiplayer acceptance.
