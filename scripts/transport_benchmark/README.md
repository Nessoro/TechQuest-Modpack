# Transport benchmark

Use the exact TechQuest `0.3.3.29` server on a disposable Linux install, Java 21, and a separate world named `transport-baseline`. The benchmark requires server-console access, `server-ip=127.0.0.1`, and `online-mode=true`. Obtain Minecraft EULA consent before starting the test server. Keep the pack's view and simulation distances and use a recorded seed and resource limits for both runs.

## Optional corridor preparation

The accepted server already includes Chunky. The helper prints a bounded selection using the server view distance in chunks and a two-chunk margin. Use a short segment first, back up the world, and schedule the task during a maintenance window. For a route with turns, split the route into shorter straight segments to avoid generating a large rectangle around the entire route.

```bash
python scripts/transport_benchmark/chunky_corridor.py 4096 4096 4096 4653 --view-distance 14
```

Run the printed commands at the server console. Review `chunky selection` before running `chunky start`. Wait for Chunky to finish, flush with `save-all flush`, and restart before comparing the generated route. `chunky pause` saves an ongoing task for `chunky continue`. A stopped task leaves already generated terrain in place. The normal server backup procedure can restore the earlier world if required.

## Collecting measurements

Set `server` to the disposable NeoForge server directory and run the following from the source checkout. The NeoForge installer must already have created its patched Minecraft libraries. The test JAR stays in the disposable installation.

```bash
server=/absolute/path/to/disposable-server
classes=$(mktemp -d)
mkdir "$classes/META-INF"
cp scripts/transport_benchmark/neoforge.mods.toml "$classes/META-INF/"
classpath=$(find "$server/libraries" "$server/mods" -type f -name '*.jar' \
  ! -name 'techquest-transport-probe.jar' -print | sort | paste -sd:)
javac -proc:none --release 21 -cp "$classpath" -d "$classes" \
  scripts/transport_benchmark/TransportProbe.java
jar --create --file "$server/mods/techquest-transport-probe.jar" -C "$classes" .
```

From the test installation, start the dedicated server with a console FIFO and log. Keep the same JVM memory flags in each comparison.

```bash
cd "$server"
mkfifo control
exec 3<>control
java -Dtechquest.transportProbe=true -Xms2G -Xmx4G \
  @libraries/net/neoforged/neoforge/21.1.264/unix_args.txt nogui <&3 >probe-server.log 2>&1
```

After the start, run cases one at a time from the source checkout. Each output directory and name must be new.

```bash
python scripts/transport_benchmark/run_case.py "$server" /absolute/path/to/first-result \
  stream_fresh stream 4096 4096 300
```

Case modes are `idle`, `walk`, `stream`, `ground`, `air`, and `npc`. The probe starts measuring after 100 server ticks and saves CPU, heap, GC collection time, I/O, tick percentiles, and chunk load events. Spark and JFR captures are saved locally and cover a wider interval than the tick window. Check actual displacement before using a run as evidence of movement. `stream` moves a server-side test entity at 1.75 blocks per tick and can isolate chunk streaming. `ground`, `air`, and `npc` exercise mounted entities in a server-side harness. Use a real client session to validate the player input path, and use authenticated multiplayer to validate the network path.

## Controlled vehicle calibration

Run this separately from the dedicated stream probe. The client must be the clean accepted `0.3.3.29` payload and requires its matching `.mrpack`, Java 21, a prepared official NeoForge `1.21.1` launcher cache, Xvfb, and Linux X11/XTest libraries. The runner verifies every client JAR against the pack, creates a temporary profile, and opens an unpublished single-player copy of a closed test world. Keep the same graphics settings, CPU quota and JVM heap for comparisons. The runner uses Xvfb to accept the experimental-world backup prompt for that copy.

```bash
python scripts/transport_benchmark/launch_vehicle_calibration.py \
  --cache /path/to/isolated/official-launcher-cache \
  --payload /path/to/verified/0.3.3.29/client \
  --mrpack /path/to/TechQuest_0.3.3.29.mrpack \
  --world /path/to/closed-test-snapshot/transport-baseline \
  --report /path/to/new-results

python scripts/transport_benchmark/summarize_vehicle_calibration.py \
  /path/to/new-results/trace.json --jfr /path/to/new-results/client-YYYY-MM-DD-HHMMSS.jfr
```

Ground and helicopter trials send stock mapped player controls through the integrated client. The helicopter pitch controller sends the stock Superb Warfare mouse-input message. The Promaid trial uses the baton interaction on the vehicle and then on the tamed maid, supplies a travel target, and observes the maid in seat zero. The test only supplies input, a charged vehicle, a road or launch pad, and an isolated rider. Normal game code supplies the engine, movement, collision and Promaid decisions.

Check the control verdict before comparing TPS. The trace requires seat zero, powered displacement, and sustained ground contact or airborne engine readiness. The raw sample records the route, server tick, energy, entity tick counters, effective ticket-level transitions, chunk loads, JVM heap, GC, Linux filesystem I/O and rolling client-side packet rates. JFR summaries use only the recorded measurement time. Chunk-blocking parks are observed JFR events and can omit shorter waits. JFR CPU sample groups can overlap. Integrated packet rates cover the local Minecraft protocol and process CPU covers both client and server.

Use `--case AIR --origin 4096 4096 --repeat 3` for repeated traversals from the same launch point within one client process. Use a fresh process for each cold replicate and restore a pristine world copy for each fresh replicate. Verify region contents before each trial, then use generation, chunk loads and route coordinates to qualify the terrain and route pairing. Consecutive runs in the same process have a shared cache and JIT history. The calibration road occupies terrain generated during setup, so its trace cannot qualify as a fresh-terrain ground benchmark. Spark and JFR files are kept in the report directory. Keep these profiles separate from the earlier synthetic evidence.

Run the analyzer with `--compare /path/to/other/trace.json` to check two trajectories. The comparison requires the same vehicle and window, qualified control, no more than eight blocks of separation horizontally or vertically at any aligned tick, and at most ten percent difference in displacement and median horizontal speed. Check cache and launch inputs separately before using a passing trajectory pair to compare performance.

For the AH-6 corridor check, keep an untouched snapshot at the test seed and a second closed snapshot with the selected corridor generated. The report uses seed `725117024`, the original separate `transport-baseline` world and the same launch point in each snapshot.

```bash
common=(--cache "$CACHE" --payload "$CLIENT" --mrpack "$PACK" --case AIR --origin 4096 4096)
launcher=scripts/transport_benchmark/launch_vehicle_calibration.py
python "$launcher" "${common[@]}" --world "$PREGENERATED" --report "$RESULTS/pregenerated-1" --repeat 3
for replicate in 1 2; do
  python "$launcher" "${common[@]}" --world "$UNEXPLORED" --report "$RESULTS/fresh-$replicate"
done
python "$launcher" "${common[@]}" --world "$PREGENERATED" --report "$RESULTS/pregenerated-2" --repeat 2
for replicate in 1 2; do
  python scripts/transport_benchmark/summarize_vehicle_calibration.py \
    "$RESULTS/fresh-$replicate/trace.json" --compare "$RESULTS/pregenerated-$replicate/trace.json"
done
```

`PREGENERATED` and `UNEXPLORED` each point to a separate directory named `transport-baseline`. Choose unused report directories and run these processes sequentially. The first run in each pregenerated directory starts a fresh JVM. File cache warmth requires separate evidence from chunk reads and disk I/O. See the [control validation report](../../docs/TRANSPORT_CONTROLLED_03329_RU.md) and [machine-readable evidence](../../docs/evidence/transport-controlled-03329.json) for the recorded inputs and results.

## Independent terrain repeats

Use `--terrain fresh`, `cold`, or `warm` with a closed snapshot and one trial per scenario in each JVM. `--case all --origin 4096 4096` starts GROUND at x=4096, AIR at x=5120 and PROMAID at x=6144. Each uses z=4096. The spacing keeps the initial player view radius of one route away from the others. Retain the same seed, pack, and launch flags. Prepare the explored snapshot with Chunky on a copy, then stop after saving the generated terrain. In the fresh snapshot none of the launch anchor chunks should exist. Both snapshots retain the same world seed.

The runner measures Linux page residency (`mincore`) on the actual copied Anvil files immediately before launching Java. A `cold` run requests eviction of those files and checks for at most 5% resident pages. A `warm` run reads the files and checks for at least 95%. Neither affects global OS caches. Read the resident fraction in `inputs.json`. Those observations describe launch. Chunks can enter the file cache or server memory during staging and warmup. The trace separately samples the 22 centerline chunks with nonloading `getChunkNow` calls. Even a resident centerline can have streamed chunks outside that line or during earlier setup. The ground road is built before measurement, so fresh generation for that case only describes terrain around the artificial road.

The replay retains stock client throttle input and uses the stock `VehicleEntity.mouseInput` handler once per server tick to drive pitch for the player AH-6. Promaid uses the same in-game baton binding, task target and autonomous vehicle controller as the original calibration. The replay has 180 ticks of staging, 180 vehicle warmup ticks and 180 measured ticks for each case. `wall_clock_tps` is the uncapped count divided by elapsed time. The legacy `tps` field is capped at 20. Tick durations exclude the baseline sample, and percentile ranks use the ceiling of the sample count times each percentile. Intervals between post-tick samples also include scheduling, catch-up, and work between tick events. The analyzer separately correlates MSPT above 50 ms and post-to-post intervals above 100 ms against recorded JFR pauses and blocking chunk parks. An overlap is temporal evidence from recorded events.

```bash
launcher=scripts/transport_benchmark/launch_vehicle_calibration.py
analyzer=scripts/transport_benchmark/summarize_vehicle_calibration.py
common=(--cache "$CACHE" --payload "$CLIENT" --mrpack "$PACK" --case all --origin 4096 4096)
for replicate in 1 2; do
  if [ "$replicate" -eq 1 ]; then order=(fresh cold warm); else order=(warm cold fresh); fi
  for terrain in "${order[@]}"; do
    snapshot=$PREGENERATED
    if [ "$terrain" = fresh ]; then snapshot=$UNEXPLORED; fi
    python "$launcher" "${common[@]}" --terrain "$terrain" --world "$snapshot" \
      --report "$RESULTS/$terrain-$replicate"
  done
done
for replicate in 1 2; do
  for other in cold warm; do
    python "$analyzer" "$RESULTS/fresh-$replicate/trace.json" \
      --compare "$RESULTS/$other-$replicate/trace.json"
  done
  python "$analyzer" "$RESULTS/cold-$replicate/trace.json" \
    --compare "$RESULTS/warm-$replicate/trace.json"
done
```

Review every result and report failed fixture, cache or route qualifications. Use `--jfr` on each trace to correlate slow ticks with blocking chunk waits and GC. Region reads and writes on the measured Overworld route are tracked separately from all region activity. Review the counts of native vehicle and Promaid stack samples separately from the raw entity tick counters. The integrated connection provides local packet rates. Authenticated multiplayer and the dedicated server reported by the owner require their own runs.
