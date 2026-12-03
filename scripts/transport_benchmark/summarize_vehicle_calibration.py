#!/usr/bin/env python3
"""Summarize engine/input and measurement coverage in a raw vehicle calibration trace."""

import argparse
from collections import Counter
from datetime import datetime
import json
from math import ceil, hypot
from pathlib import Path
import re
import subprocess


def summarize(trial):
    start, *samples = trial["samples"]
    end = samples[-1]
    ticks = end["tick"] - start["tick"]
    if len(samples) != ticks or [sample["tick"] for sample in samples] != list(range(start["tick"] + 1, end["tick"] + 1)):
        raise ValueError("trace has missing or duplicate server ticks")
    seconds = (end["elapsedMs"] - start["elapsedMs"]) / 1000
    if seconds <= 0:
        raise ValueError("measurement window has no elapsed time")
    distance = hypot(end["x"] - start["x"], end["z"] - start["z"])
    values = sorted(sample["mspt"] for sample in samples)
    scenario = trial["scenario"]
    if scenario not in {"GROUND", "AIR", "PROMAID"}:
        raise ValueError("unknown transport scenario")
    drivers = sum(sample["driver"] and sample["seat"] == 0 for sample in samples)
    powered = sum(sample["energy"] > 0 and sample["mainEngineHealth"] > 0 and sample["power"] > 0.01
                  for sample in samples)
    airborne = sum(not sample["onGround"] for sample in samples)
    ready = sum(sample["engineStarted"] and sample["engineReady"] for sample in samples)
    target = sum(sample["batonBound"] and sample["targetActive"] for sample in samples)
    forward = sum(sample["forward"] for sample in samples)
    minimum_distance = 64 if scenario == "GROUND" else 32
    reasons = []
    if ticks < 180 or distance < minimum_distance:
        reasons.append("horizontal displacement or window length below calibration minimum")
    if drivers != ticks or powered < ceil(0.9 * ticks):
        reasons.append("driver seat or engine power was not maintained")
    if scenario == "GROUND" and (ticks - airborne < ceil(0.9 * ticks) or forward < ceil(0.9 * ticks)):
        reasons.append("ground contact or forward input was not maintained")
    if scenario != "GROUND" and (airborne < ceil(0.9 * ticks) or ready < ceil(0.9 * ticks)):
        reasons.append("flight or rotor readiness was not maintained")
    if scenario == "PROMAID" and target < ceil(0.9 * ticks):
        reasons.append("Promaid baton binding or travel target was not maintained")
    if scenario == "AIR" and forward < ceil(0.9 * ticks):
        reasons.append("stock player throttle input was not maintained")
    return {
        "scenario": scenario,
        "control_calibration": "BLOCKED" if reasons else "PASS",
        "reasons": reasons,
        "ticks": ticks,
        "seconds": seconds,
        "tps": min(20.0, ticks / seconds),
        "mspt": {f"p{p}": values[ceil(len(values) * p / 100) - 1] for p in (50, 95, 99)},
        "horizontal_displacement": distance,
        "vertical_displacement": end["y"] - start["y"],
        "start_position": [start[axis] for axis in ("x", "y", "z")],
        "end_position": [end[axis] for axis in ("x", "y", "z")],
        "energy_start_end": [start["energy"], end["energy"]],
        "driver_ticks": drivers,
        "powered_ticks": powered,
        "airborne_ticks": airborne,
        "engine_ready_ticks": ready,
        "forward_input_ticks": forward,
        "promaid_target_ticks": target,
        "vehicle_tick_delta": end["vehicleTick"] - start["vehicleTick"],
        "maid_entity_tick_delta": end["maidTick"] - start["maidTick"],
        "cpu_equivalent_cores": trial["cpuMs"] / (seconds * 1000),
        "peak_java_heap_bytes": max(sample["heapBytes"] for sample in samples),
        "gc_collection_ms": trial["gcCollectionMs"],
        "disk_io_bytes": trial["diskIo"],
        "loaded_chunks_per_second": trial["chunkLoads"] / seconds,
        "new_chunk_loads": trial["newChunkLoads"],
        "ticket_level_changes": trial["ticketLevelChanges"],
        "raised_ticket_levels": trial["raisedTickets"],
        "lowered_ticket_levels": trial["loweredTickets"],
        "client_local_packet_rate_mean": {
            name: sum(sample["network"][name] for sample in samples) / ticks
            for name in ("clientSentPackets", "clientReceivedPackets")
        },
    }


def milliseconds(duration):
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:([0-9.]+)S)?", duration)
    if not match:
        raise ValueError(f"invalid JFR duration {duration!r}")
    hours, minutes, seconds = (float(part or 0) for part in match.groups())
    return (3600 * hours + 60 * minutes + seconds) * 1000


def read_events(stream):
    # A recorded stack can be much larger than its packed JFR event. Decode one
    # JSON event at a time instead of retaining the expanded recording in RAM.
    buffer = stream.read(65536)
    header = re.match(r'\s*\{\s*"recording"\s*:\s*\{\s*"events"\s*:\s*\[', buffer)
    if not header:
        raise ValueError("unexpected JFR JSON header")
    buffer = buffer[header.end():]
    decode = json.JSONDecoder().raw_decode
    while True:
        buffer = buffer.lstrip(" ,\r\n\t")
        if buffer.startswith("]"):
            return
        try:
            event, end = decode(buffer)
        except json.JSONDecodeError:
            more = stream.read(65536)
            if not more:
                raise ValueError("truncated JFR JSON") from None
            buffer += more
            continue
        yield event
        buffer = buffer[end:]


def profile_event(profile, kind, fields):
    counts = profile["counts"]
    if kind == "minecraft.ChunkGeneration":
        profile["chunk_generation_stages"][fields["status"]] += 1
        return
    if kind == "jdk.GCPhasePause":
        counts["gc_pauses"] += 1
        profile["gc_pause_ms"] += milliseconds(fields["duration"])
        return
    thread = fields.get("sampledThread", fields.get("eventThread")) or {}
    if thread.get("javaName") != "Server thread":
        return
    stack = fields.get("stackTrace") or {}
    methods = [(frame["method"]["type"]["name"].replace("/", "."), frame["method"]["name"])
               for frame in stack.get("frames", [])]
    chunk_wait = any(name.endswith("ServerChunkCache") and method == "getChunkBlocking"
                     for name, method in methods)
    if kind == "jdk.ThreadPark" and chunk_wait:
        counts["server_chunk_wait_parks"] += 1
        profile["observed_chunk_wait_park_ms"] += milliseconds(fields["duration"])
    if kind != "jdk.ExecutionSample":
        return
    counts["server_execution_samples"] += 1
    if chunk_wait:
        counts["server_chunk_wait_samples"] += 1
    for label, prefix in {
        "vehicle_frames": "com.atsuishio.superbwarfare.entity.vehicle.",
        "promaid_frames": "com.maidsmart.",
        "entity_tick_frames": "net.minecraft.server.level.ServerLevel",
    }.items():
        if any(name.startswith(prefix) and (label != "entity_tick_frames" or "tick" in method.lower())
               for name, method in methods):
            counts[label] += 1


def attach_jfr(path, trials, cases):
    windows = []
    for trial, case in zip(trials, cases):
        profile = {"counts": Counter(), "chunk_generation_stages": Counter(),
                   "observed_chunk_wait_park_ms": 0.0, "gc_pause_ms": 0.0}
        start, end = (trial["samples"][index]["epochMillis"] for index in (0, -1))
        windows.append((start, end, profile))
        case["jfr"] = profile
    event_types = "jdk.GCPhasePause,jdk.ExecutionSample,jdk.ThreadPark,minecraft.ChunkGeneration"
    command = ["jfr", "print", "--events", event_types, "--stack-depth", "128", "--json", str(path)]
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as profiler:
        try:
            for event in read_events(profiler.stdout):
                fields = event["values"]
                time = datetime.fromisoformat(fields["startTime"]).timestamp() * 1000
                for start, end, profile in windows:
                    if start <= time <= end:
                        profile_event(profile, event["type"], fields)
            if profiler.wait(timeout=60):
                raise RuntimeError("could not read JFR capture")
        finally:
            if profiler.poll() is None:
                profiler.kill()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--jfr", type=Path)
    args = parser.parse_args()
    trace = json.loads(args.trace.read_text())
    cases = [summarize(trial) for trial in trace["trials"]]
    if args.jfr:
        attach_jfr(args.jfr, trace["trials"], cases)
    print(json.dumps({"fixture_failed": trace["fixtureFailed"], "cases": cases}, indent=2))


if __name__ == "__main__":
    main()
