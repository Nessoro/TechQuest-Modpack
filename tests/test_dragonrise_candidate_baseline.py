"""Guard the isolated candidate against accidental mod/pin drift."""
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class DragonRiseCandidateBaselineTests(unittest.TestCase):
    def test_baseline_manifest_unchanged_except_identity(self):
        path = ROOT / "modlist.json"
        raw = path.read_bytes()
        cfg = json.loads(raw)
        self.assertEqual(cfg["version"], "0.3.3.16")
        self.assertEqual(raw.count(b"0.3.3.16"), 2)
        old = raw.replace(b"0.3.3.16", b"0.3.3.13")
        self.assertEqual(hashlib.sha1(b"blob " + str(len(old)).encode() + b"\0" + old).hexdigest(), "420f410cedcb9b6b5188839e144ae20a9a874d51")

    def test_optional_dragonrise_unchanged(self):
        cfg = json.loads((ROOT / "modlist.json").read_text(encoding="utf-8"))
        row = next(m for m in cfg["optional_local_mods"] if m["id"] == "dragonrise_reforge")
        self.assertFalse(row["required"])
        self.assertEqual(row["install_mode"], "manual_user_import")
        self.assertEqual(row["file_name"], "dragonrise_reforge-1.5.1-release.jar")
        self.assertEqual(row["curseforge_file_id"], 9208025)
