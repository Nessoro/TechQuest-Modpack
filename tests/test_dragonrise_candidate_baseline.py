"""Guard the reconciled .20 candidate against accidental mod/pin drift."""
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class DragonRiseCandidateBaselineTests(unittest.TestCase):
    def test_exact_approved_reconciled_manifest(self):
        path = ROOT / "modlist.json"
        raw = path.read_bytes()
        cfg = json.loads(raw)
        self.assertEqual(cfg["version"], "0.3.3.20")
        self.assertEqual(raw.count(b"0.3.3.20"), 2)
        self.assertEqual(hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest(), "25db6d0649e90bcf5bdd7c1a971a3eba92ca8715")

    def test_optional_dragonrise_unchanged(self):
        cfg = json.loads((ROOT / "modlist.json").read_text(encoding="utf-8"))
        row = next(m for m in cfg["optional_local_mods"] if m["id"] == "dragonrise_reforge")
        self.assertFalse(row["required"])
        self.assertEqual(row["install_mode"], "manual_user_import")
        self.assertEqual(row["file_name"], "dragonrise_reforge-1.5.1-release.jar")
        self.assertEqual(row["curseforge_file_id"], 9208025)
