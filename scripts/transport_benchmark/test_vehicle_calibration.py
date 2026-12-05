import io
import json
import mmap
from datetime import datetime
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from summarize_vehicle_calibration import attach_jfr, compare_routes, read_events, summarize
from launch_vehicle_calibration import has_chunk, resident_file_pages, route_origins


def trial(scenario, distance, *, airborne, ready, target):
    start = int(datetime.fromisoformat("2026-12-03T19:00:00+03:00").timestamp() * 1000)
    samples = [
        {
            "tick": tick, "epochMillis": start + tick * 50, "elapsedMs": tick * 50,
            "mspt": 1 + tick % 20, "x": 0, "y": 100, "z": distance * tick / 180,
            "horizontalVelocity": distance / 180,
            "driver": True, "seat": 0, "power": 1.0, "energy": 10000 - tick,
            "mainEngineHealth": 50, "onGround": not airborne, "engineStarted": ready,
            "engineReady": ready, "batonBound": target, "targetActive": target,
            "forward": scenario != "PROMAID", "vehicleTick": tick, "maidTick": tick if target else 0,
            "heapBytes": 1024, "network": {"clientSentPackets": 10, "clientReceivedPackets": 20},
        }
        for tick in range(181)
    ]
    return {"scenario": scenario, "samples": samples, "cpuMs": 3000, "gcCollectionMs": 0,
            "diskIo": {}, "chunkLoads": 100, "newChunkLoads": 100, "ticketLevelChanges": 30,
            "raisedTickets": 20, "loweredTickets": 10}


class ControlEvidenceTests(unittest.TestCase):
    def test_static_ground_control_does_not_pass(self):
        case = summarize(trial("GROUND", 0, airborne=False, ready=False, target=False))
        self.assertEqual(case["control_calibration"], "BLOCKED")
        self.assertEqual(case["driver_ticks"], 180)

    def test_power_and_altitude_are_required_to_count_air_travel(self):
        case = trial("AIR", 90, airborne=True, ready=True, target=False)
        self.assertEqual(summarize(case)["control_calibration"], "PASS")
        for sample in case["samples"]:
            sample["power"] = 0
        self.assertEqual(summarize(case)["control_calibration"], "BLOCKED")

    def test_promaid_needs_a_bound_pilot_with_an_active_target(self):
        case = trial("PROMAID", 100, airborne=True, ready=True, target=False)
        self.assertEqual(summarize(case)["control_calibration"], "BLOCKED")
        for sample in case["samples"]:
            sample["batonBound"] = True
            sample["targetActive"] = True
        self.assertEqual(summarize(case)["control_calibration"], "PASS")

    def test_two_valid_flights_with_different_routes_are_not_comparable(self):
        left = trial("AIR", 90, airborne=True, ready=True, target=False)
        right = trial("AIR", 120, airborne=True, ready=True, target=False)
        self.assertEqual(compare_routes(left, right, (summarize(left), summarize(right)))["verdict"], "BLOCKED")
        self.assertEqual(compare_routes(left, left, (summarize(left), summarize(left)))["verdict"], "PASS")

    def test_summary_checks_counts_and_keeps_raw_wall_clock_tps(self):
        candidate = trial("GROUND", 90, airborne=False, ready=False, target=False)
        for sample in candidate["samples"]:
            sample["elapsedMs"] *= 0.9
            sample["serverTick"] = sample["tick"] + 300
        stats = summarize(candidate)
        self.assertEqual(stats["ticks"], 180)
        self.assertEqual(stats["mspt"], {"p50": 10, "p95": 19, "p99": 20})
        self.assertEqual(stats["tps"], 20)
        self.assertAlmostEqual(stats["wall_clock_tps"], 180 / 8.1)
        self.assertAlmostEqual(stats["post_to_post_interval_ms"]["p99"], 45)
        candidate["samples"][13]["serverTick"] += 1
        with self.assertRaisesRegex(ValueError, "server tick counter"):
            summarize(candidate)

    def test_tick_aligned_flight_requires_one_pitch_command_per_tick(self):
        candidate = trial("AIR", 90, airborne=True, ready=True, target=False)
        candidate["terrain"] = "cold"
        for sample in candidate["samples"]:
            sample["pitchCommands"] = sample["tick"]
            sample["residentRouteChunks"] = 22
        self.assertEqual(summarize(candidate)["control_calibration"], "PASS")
        self.assertEqual(summarize(candidate)["route_chunk_residency"]["min"], 22)
        candidate["samples"][-1]["pitchCommands"] -= 1
        self.assertEqual(summarize(candidate)["control_calibration"], "BLOCKED")

    def test_route_anchors_and_file_residency(self):
        self.assertEqual(route_origins((4096, 4096), "all", "fresh"), [(4096, 4096), (5120, 4096), (6144, 4096)])
        with tempfile.TemporaryDirectory() as scratch:
            regions = Path(scratch)
            path = regions / "r.8.8.mca"
            path.write_bytes(b"\x00\x00\x02\x01" + bytes(8188))
            self.assertTrue(has_chunk(regions, 256, 256))
            self.assertFalse(has_chunk(regions, 257, 256))
            with path.open("rb") as stream:
                stream.read()
                pages = (8192 + mmap.PAGESIZE - 1) // mmap.PAGESIZE
                self.assertEqual(resident_file_pages(stream), (pages, pages))

    def test_jfr_parser_handles_an_event_split_across_reads(self):
        events = [{"type": "fixture", "values": {"padding": "}" * 66000}}, {"type": "second"}]
        text = json.dumps({"recording": {"events": events}})
        self.assertEqual(list(read_events(io.StringIO(text))), events)

    def test_jfr_uses_only_the_measured_window_and_chunk_wait_stack(self):
        candidate = trial("GROUND", 100, airborne=False, ready=False, target=False)
        candidate["samples"][21]["mspt"] = 80
        for sample in candidate["samples"][21:]:
            sample["epochMillis"] += 100
            sample["elapsedMs"] += 100
        measured = "2026-12-03T19:00:01.0+03:00"
        outside = "2026-12-03T18:59:59.0+03:00"
        events = [
            {"type": "jdk.ThreadPark", "values": {
                "startTime": time,
                "duration": "PT0.125S",
                "eventThread": {"javaName": "Server thread"},
                "stackTrace": {"frames": [{"method": {
                    "type": {"name": "net/minecraft/server/level/ServerChunkCache"},
                    "name": method}}]},
            }}
            for time, method in ((outside, "getChunkBlocking"), (measured, "getChunkBlocking"),
                                 (measured, "waitUntilNextTick"))
        ]
        events.extend({"type": "minecraft.ChunkRegionRead", "values": {
            "startTime": measured, "chunkPosX": x, "chunkPosZ": 0, "dimension": dimension}}
            for x, dimension in ((0, "minecraft:overworld"), (0, "minecraft:the_end"), (15, "minecraft:overworld")))
        cases = [{}]
        with patch("summarize_vehicle_calibration.subprocess.Popen") as launch:
            process = launch.return_value.__enter__.return_value
            process.stdout = io.StringIO(json.dumps({"recording": {"events": events}}))
            process.wait.return_value = 0
            process.poll.return_value = 0
            attach_jfr("unused.jfr", [candidate], cases)
        jfr = cases[0]["jfr"]
        self.assertEqual(jfr["counts"]["server_chunk_wait_parks"], 1)
        self.assertEqual(jfr["observed_chunk_wait_park_ms"], 125)
        self.assertEqual(jfr["counts"]["chunk_region_reads"], 3)
        self.assertEqual(jfr["counts"]["route_chunk_region_reads"], 1)
        self.assertEqual(jfr["slow_intervals"], {
            label: {"count": 1, "overlaps": {"gc_pause": 0, "chunk_wait_park": 1}}
            for label in ("mspt_over_50_ms", "post_to_post_over_100_ms")
        })


if __name__ == "__main__":
    unittest.main()
