import io
import json
from datetime import datetime
import unittest
from unittest.mock import patch

from summarize_vehicle_calibration import attach_jfr, compare_routes, read_events, summarize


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

    def test_jfr_parser_handles_an_event_split_across_reads(self):
        events = [{"type": "fixture", "values": {"padding": "}" * 66000}}, {"type": "second"}]
        text = json.dumps({"recording": {"events": events}})
        self.assertEqual(list(read_events(io.StringIO(text))), events)

    def test_jfr_uses_only_the_measured_window_and_chunk_wait_stack(self):
        candidate = trial("GROUND", 100, airborne=False, ready=False, target=False)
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


if __name__ == "__main__":
    unittest.main()
