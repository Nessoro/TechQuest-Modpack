#!/usr/bin/env python3
"""Summarize engine/input and measurement coverage in a raw vehicle calibration trace."""

import argparse
from collections import Counter
from datetime import datetime
import json
from math import ceil, floor, hypot, isfinite
from pathlib import Path
import re
from statistics import median
import subprocess


def tick_percentiles(values):
    ordered = sorted(values)
    return {f"p{p}": ordered[ceil(len(ordered) * p / 100) - 1] for p in (50, 95, 99)}


def summarize(trial):
    start, *samples = trial["samples"]
    if not samples:
        raise ValueError("trace has no measured server ticks")
    end = samples[-1]
    ticks = end["tick"] - start["tick"]
    if len(samples) != ticks or [sample["tick"] for sample in samples] != list(range(start["tick"] + 1, end["tick"] + 1)):
        raise ValueError("trace has missing or duplicate server ticks")
    if "serverTick" in start and any(sample["serverTick"] != start["serverTick"] + offset
                                    for offset, sample in enumerate(samples, 1)):
        raise ValueError("server tick counter is not contiguous")
    times = [start["elapsedMs"], *(sample["elapsedMs"] for sample in samples)]
    intervals = [later - earlier for earlier, later in zip(times, times[1:])]
    if not all(isfinite(value) and value > 0 for value in intervals):
        raise ValueError("measurement timestamps must be finite and increasing")
    seconds = (end["elapsedMs"] - start["elapsedMs"]) / 1000
    if seconds <= 0:
        raise ValueError("measurement window has no elapsed time")
    distance = hypot(end["x"] - start["x"], end["z"] - start["z"])
    values = [sample["mspt"] for sample in samples]
    if not all(isfinite(value) and value >= 0 for value in values):
        raise ValueError("invalid measured tick duration")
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
    terrain = trial.get("terrain", "legacy")
    pitch_commands = end.get("pitchCommands", 0) - start.get("pitchCommands", 0)
    resident_route = [sample.get("residentRouteChunks", -1) for sample in (start, *samples)]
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
    if scenario == "AIR" and terrain != "legacy" and pitch_commands != ticks:
        reasons.append("tick-aligned mouse input was not applied for all measured ticks")
    return {
        "scenario": scenario,
        "terrain": terrain,
        "control_calibration": "BLOCKED" if reasons else "PASS",
        "reasons": reasons,
        "ticks": ticks,
        "seconds": seconds,
        "tps": min(20.0, ticks / seconds),
        "wall_clock_tps": ticks / seconds,
        "mspt": tick_percentiles(values),
        "mspt_total_ms": sum(values),
        "post_to_post_interval_ms": {**tick_percentiles(intervals), "max": max(intervals)},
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
        "pitch_commands": pitch_commands,
        "route_chunk_residency": {"start": resident_route[0], "min": min(resident_route), "end": resident_route[-1]},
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


def compare_routes(left, right, summaries):
    left_stats, right_stats = summaries
    lhs, rhs = left["samples"], right["samples"]
    if (left["scenario"] != right["scenario"] or len(lhs) != len(rhs)
        or (left_stats["terrain"] == "legacy") != (right_stats["terrain"] == "legacy")
        or left_stats["control_calibration"] != "PASS" or right_stats["control_calibration"] != "PASS"):
        return {"verdict": "BLOCKED", "reason": "scenario, window, fixture or control qualification differs"}
    distance_delta = abs(left_stats["horizontal_displacement"] - right_stats["horizontal_displacement"])
    distance_ratio = distance_delta / left_stats["horizontal_displacement"]
    left_speed, right_speed = (median(tick["horizontalVelocity"] for tick in series[1:]) for series in (lhs, rhs))
    speed_ratio = abs(left_speed - right_speed) / left_speed if left_speed > 0 else None
    horizontal = max(hypot(a["x"] - b["x"], a["z"] - b["z"]) for a, b in zip(lhs, rhs))
    vertical = max(abs(a["y"] - b["y"]) for a, b in zip(lhs, rhs))
    matched = (horizontal <= 8 and vertical <= 8 and distance_ratio <= 0.1
               and speed_ratio is not None and speed_ratio <= 0.1)
    return {"verdict": "PASS" if matched else "BLOCKED", "max_horizontal_separation": horizontal,
            "max_vertical_separation": vertical, "relative_distance_delta": distance_ratio,
            "relative_median_velocity_delta": speed_ratio}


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
        return "gc_pause"
    if kind in ("minecraft.ChunkRegionRead", "minecraft.ChunkRegionWrite"):
        counter = "chunk_region_reads" if kind.endswith("Read") else "chunk_region_writes"
        counts[counter] += 1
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
        return "chunk_wait_park"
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
        baseline, *samples = trial["samples"]
        slow_ticks = [(sample["tick"], sample["epochMillis"] - sample["mspt"], sample["epochMillis"])
                      for sample in samples if sample["mspt"] > 50.0]
        delayed_ticks = [(after["tick"], before["epochMillis"], after["epochMillis"])
                         for before, after in zip(trial["samples"], samples)
                         if after["elapsedMs"] - before["elapsedMs"] > 100.0]
        route_chunks = {(floor(sample["x"]) // 16, floor(sample["z"]) // 16) for sample in trial["samples"]}
        intervals = {"mspt_over_50_ms": slow_ticks, "post_to_post_over_100_ms": delayed_ticks}
        overlaps = {label: {"gc_pause": set(), "chunk_wait_park": set()} for label in intervals}
        windows.append((baseline["epochMillis"], samples[-1]["epochMillis"], profile, intervals, overlaps, route_chunks))
        case["jfr"] = profile
    event_types = ("jdk.GCPhasePause,jdk.ExecutionSample,jdk.ThreadPark,minecraft.ChunkGeneration,"
                   "minecraft.ChunkRegionRead,minecraft.ChunkRegionWrite")
    command = ["jfr", "print", "--events", event_types, "--stack-depth", "128", "--json", str(path)]
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as profiler:
        try:
            for event in read_events(profiler.stdout):
                fields = event["values"]
                time = datetime.fromisoformat(fields["startTime"]).timestamp() * 1000
                for start, end, profile, intervals, overlaps, route_chunks in windows:
                    if start <= time <= end:
                        kind = event["type"]
                        reason = profile_event(profile, kind, fields)
                        if kind in ("minecraft.ChunkRegionRead", "minecraft.ChunkRegionWrite"):
                            position = (fields["chunkPosX"], fields["chunkPosZ"])
                            dimension = fields.get("dimension") or ""
                            if position in route_chunks and "minecraft:overworld" in dimension:
                                operation = "reads" if kind.endswith("Read") else "writes"
                                profile["counts"][f"route_chunk_region_{operation}"] += 1
                        if reason:
                            finish = time + milliseconds(fields["duration"])
                            for label, ticks in intervals.items():
                                overlaps[label][reason].update(tick for tick, before, after in ticks
                                                               if time < after and finish > before)
            if profiler.wait(timeout=60):
                raise RuntimeError("could not read JFR capture")
        finally:
            if profiler.poll() is None:
                profiler.kill()
    for _, _, profile, intervals, overlaps, _ in windows:
        profile["slow_intervals"] = {label: {"count": len(ticks), "overlaps": {
            reason: len(matching) for reason, matching in overlaps[label].items()}}
            for label, ticks in intervals.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--jfr", type=Path)
    parser.add_argument("--compare", type=Path, help="check trajectory matching against another trace")
    args = parser.parse_args()
    trace = json.loads(args.trace.read_text())
    cases = [summarize(trial) for trial in trace["trials"]]
    if args.jfr:
        attach_jfr(args.jfr, trace["trials"], cases)
    result = {"fixture_failed": trace["fixtureFailed"], "cases": cases}
    if args.compare:
        other = json.loads(args.compare.read_text())["trials"]
        references = [summarize(trial) for trial in other]
        result["route_comparisons"] = [
            dict(compare_routes(left, right, (cases[i], references[j])), trial=i + 1, reference=j + 1)
            for i, left in enumerate(trace["trials"]) for j, right in enumerate(other)
            if left["scenario"] == right["scenario"]]
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
