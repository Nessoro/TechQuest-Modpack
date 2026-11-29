"""PR 85 only: exact pilot release; no optional add-ons."""
import json
import unittest
from pathlib import Path

class TouhouPilotTests(unittest.TestCase):
    def test_exact_release_and_sides(self):
        cfg = json.loads((Path(__file__).resolve().parents[1] / "modlist.json").read_text(encoding="utf-8"))
        self.assertEqual(("0.3.3.1","1.21.1","neoforge","21.1.264"), (cfg["version"],cfg["minecraft"],cfg["loader"],cfg["loader_version"]))
        rows = [m for m in cfg["mods"] if m["project"] == "touhou-little-maid"]
        self.assertEqual(1,len(rows))
        self.assertEqual("X9LKPySd", rows[0]["version_id"])
        self.assertTrue(rows[0]["required"])
        self.assertEqual({"client":"required","server":"required"},rows[0]["environment"])
        self.assertEqual({"title":"Touhou Little Maid","version":"1.4.6-neoforge+mc1.21.1","version_id":"X9LKPySd","filename":"touhoulittlemaid-1.4.6-neoforge+mc1.21.1.jar","sha512":"8ac0bc57ec419abfb0baf523a56ede0c76c8bd22e84d242cf7fef08a3d0b0896bddcf933afa6a58a2b5ee2777e4f2ed7f5caafc9ecfc44ed3cd945675f87523d","environment":{"client":"required","server":"required"}},cfg["modrinth_lock"]["R0bDWFAW"])
        self.assertFalse(any("promaid" in m["project"].lower() or "doggie" in m["project"].lower() for m in cfg["mods"]))
        self.assertEqual("bl7W8fjU",next(m["version_id"] for m in cfg["mods"] if m["project"]=="superb-warfare"))
        self.assertEqual("1.5.1",next(m["version"] for m in cfg["optional_local_mods"] if m["id"]=="dragonrise_reforge"))
