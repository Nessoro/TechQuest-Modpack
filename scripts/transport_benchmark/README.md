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
