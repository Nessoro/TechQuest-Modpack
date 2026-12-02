# Horizon upstream recovery and independence

Stage 3.1 for PR #8 preserves the existing Minecraft 26.3 build inputs. The
SDK job at `f33b426` failed during Git authentication to the upstream, before
it ran the compiler. The mirror is a transport for one pinned commit. Its
default branch is outside the build. [Failed SDK run](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46152726409)

| Project | Commit | Git tree | Root license at the pin |
| --- | --- | --- | --- |
| Horizon | `c78187dffffb60f31517eadcb87413386e8ce729` | `16cfda3ed3b1674d3f51c2fdc6c9a93237b7d275` | MIT, Ludovic Marie and Horizon contributors |
| Horizon Mixins | `5a64af938ec86b00d53d16a408aabc0038fb3e57` | `1aa65935448bae72719c7a02b503a4216593fbd1` | MIT, levzzz |

## Provenance and redistribution

An exact Git fetch from `rdbtCVS/horizon` matched the saved upstream commit,
tree, full source archive, `Cargo.lock` and `LICENSE`. The mirror's current
default-branch metadata shows LGPL-3.0. Its license file at the selected
commit is MIT and matches the prior local clone byte for byte.
[Mirror commit](https://github.com/rdbtCVS/horizon/commit/c78187dffffb60f31517eadcb87413386e8ce729)

The root MIT notices cover the two pinned projects. Horizon also contains
separately licensed vendored Rust and C code, fonts, icons and other assets.
Retain the pinned `THIRD_PARTY_NOTICES.md`, individual license files and
copyright headers. Audit the exact redistribution set and its dependency
notices before publishing any source bundle. A current-tree license check
does not clear material found only in historic commits. The recovery Git
bundles, local dependency cache, worlds and game resources are private.
The PR contains verification code, pins and documentation. The existing
native-tools CI artifact now carries the pinned license and notice files.

## Restore and build

The source lock records the commit, tree and SHA-256 of each lockfile and root
license. The checkout helper verifies them before creating the output checkout.
The CI jobs still compile from source and run their original validations. Rust
1.99.1 matches the local Horizon build. Mixins uses its own pinned Rust 1.95.0.

```sh
python3 horizon/tools/checkout_horizon_source.py horizon /path/to/horizon
python3 horizon/tools/checkout_horizon_source.py horizon /path/to/offline-horizon \
  --bundle /path/to/recovery/horizon-pinned.bundle
python3 horizon/tools/checkout_horizon_source.py mixins /path/to/offline-mixins \
  --bundle /path/to/recovery/horizon-mixins.bundle
```

In the retained cloud workspace, recovery inputs are under
`/workspace/horizon-stage31-recovery`. The registry snapshot archives cached
crate archives and their index with the original lockfiles. Restore it under
a private `CARGO_HOME` and use the recorded toolchains and system-package
inventory. Additional OS or target dependencies may be required on another
host. Verify archive hashes against `SHA256SUMS` before restoring.

```sh
cargo +1.99.1 build --manifest-path /path/to/offline-horizon/Cargo.toml \
  --profile fast --locked --offline -p cargo-horizon-mod --bin cargo-horizon-mod
cargo +1.95.0 build --manifest-path /path/to/offline-mixins/Cargo.toml \
  --release --locked --offline
```

For the TechQuest engine, apply the four sealed 11b Mixins manifests and the
reviewed world-pack corrections to a fresh copy of the pinned Horizon source.
Mixins rejects symlinks, so materialize the tree's `CLAUDE.md -> AGENTS.md`
documentation link in that staging copy and record the verified revision in
`.horizon-revision` when using a Git archive. For Mixins inputs, use the
source payloads from the four checksum-verified 11b native bundles. The
private recovery directory contains the exact local rebuild commands.

```sh
cargo +1.99.1 build --manifest-path /path/to/generated-horizon/Cargo.toml \
  --profile fast --locked --offline --no-default-features \
  --features ureq/native-certs,ureq/proxy-from-env \
  -p horizon-client --bin horizon-client
```

## Local checks and remaining recovery scope

The SDK compiled from a new Cargo home populated only from the archived
registry and built and checked Expedition Marker. Mixins compiled after a
restore from its full bundle. The TechQuest engine compiled offline with an
empty target directory. The rebuilt engine passed 768 bucket, 80 portable
item and 48 gravity cases, the filled/empty ground merge control, and a
physical reopen with matching fluid components. The dedicated profile
started, saved, stopped, physically restarted, saved and stopped again.
The sealed 11b GUI also passed bucket use, menu interaction, harvesting,
replacement and physical reopen. Verified all 17 existing profile locks
and their stopped state. The Small Tank draft remains in the working tree
and in a private patch and untracked-file archive.

All eight checks triggered by the CI repair at `cc65d3c` passed, as did
158 local Horizon and 181 repository tests.
[SDK build and real content validation](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46154940903)

The private Horizon backup has two bundles. `horizon-pinned.bundle`
contains the entire history reachable from the build pin and works on its own
for builds. `horizon-additional-refs.bundle` adds the remaining recorded
history. `upstream-refs.txt` records the original refs and object IDs. Import
both bundles, then replay the ref map to restore all original local refs.
A fresh restore reproduced all 777 named refs, the exact pinned HEAD and
complete Git object connectivity. The Mixins bundle preserves its six
named refs and pinned HEAD.

```sh
git init --bare recovered-horizon.git
git -C recovered-horizon.git bundle unbundle /path/to/recovery/horizon-pinned.bundle
git -C recovered-horizon.git bundle verify /path/to/recovery/horizon-additional-refs.bundle
git -C recovered-horizon.git bundle unbundle /path/to/recovery/horizon-additional-refs.bundle
awk '$2 ~ /^refs\// {print "create", $2, $1}' /path/to/recovery/upstream-refs.txt |
  git -C recovered-horizon.git update-ref --stdin
git -C recovered-horizon.git update-ref --no-deref HEAD "$(cat /path/to/recovery/upstream-pin.txt)"
git -C recovered-horizon.git fsck --full --no-dangling
```

The public CI checkout still depends on mirror availability. Local
reconstruction can use the private verified bundles and archived crate
payloads. The registry snapshot covers the verified Linux build paths.
Dependencies for other targets must be collected and checked separately.

## Stage 3.2 private backup

The owner’s private GitHub repository contains the verified
`TechQuest-Horizon-Stage32.zip` asset in a draft release. The ZIP contains
11 files and is 580,702,557 bytes. Its SHA-256 is
`2411102901cb047133cddcfe6da419dfe7d1051ae32e711b102be16c9f29cc69`.
GitHub Actions reconstructed the archive from its numbered parts, verified
each member against the source inventory and checked GitHub’s returned
asset digest.

On a private machine, verify the outer ZIP first. Extract the ZIP and
`stage32-support.zip` into the same recovery directory. Then run
`sha256sum -c SHA256SUMS-stage32.txt` there. A complete restore verifies 40
entries. The support ZIP contains the lockfiles, source pins, notices,
build notes, and the tracked Small Tank patch. The companion
`small-tank-untracked.tar.gz` contains the draft's untracked sources and
reports. The two Horizon bundles and original ref map restore the full
recorded Git history using the procedure above.

For draft restoration, create a new worktree at the commit in
`techquest-base`. Run `git apply --check /path/to/recovery/small-tank.patch`
from its root and apply the patch after the check. List the contents of
`small-tank-untracked.tar.gz` and extract them into that fresh worktree.
The backup includes source and build inputs for the verified Linux paths.
Game resources require separate preparation under the owner's license.

## Verified Mixins mirror

The exact Mixins revision is now also available from the public YKKULTRA
mirror. The recovery command verifies the same Git commit, tree, Cargo.lock
and MIT license as the offline bundle. Source recovery does not use a fork's
moving default branch.

```sh
python3 horizon/tools/checkout_horizon_source.py mixins /path/to/verified-mixins
```

The previous Small Tank patch, private evidence and prepared game resources
remain separate inputs. Restoring Mixins does not restore the sealed game
profiles. [Exact Mixins commit](https://github.com/YKKULTRA/horizon-mixins/commit/5a64af938ec86b00d53d16a408aabc0038fb3e57)

The private Drive copy of `stage32-support.zip` was restored and checked
against `SHA256SUMS-stage32.txt`. The tracked patch has SHA-256
`f0784ef98791a4e9294ba1a8f9641149ab4717981437e74d81682e91f8f1d26d`
and applies cleanly to `f33b426ff271052325e9d3afac25df0f444d8ad5`.
All 15 files were restored in a separate local worktree. Completing the
recovery requires the companion `small-tank-untracked.tar.gz` with SHA-256
`2fffc580c95e967e8603c9e00bfb364c05b87747a3c8a566e37f853683a4ed03`.
It contains ten Rust source files, including `small_tank.rs`. The
Sealed 11b world's native validation remains scoped to its recorded build.
