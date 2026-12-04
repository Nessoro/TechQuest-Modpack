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
