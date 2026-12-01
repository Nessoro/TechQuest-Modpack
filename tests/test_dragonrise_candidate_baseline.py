"""Lock the accepted pack apart from the DragonRise delivery record and version."""
import hashlib
import json
import unittest
from pathlib import Path

from scripts import dragonrise_delivery as delivery

ROOT = Path(__file__).resolve().parents[1]


class DragonRiseCandidateBaselineTests(unittest.TestCase):
    def test_exact_approved_reconciled_manifest(self):
        cfg = json.loads((ROOT / "modlist.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg.pop("version"), "0.3.3.30")
        cfg.pop("pack_name")
        self.assertEqual(cfg.pop("optional_local_mods"), [])
        cfg["external_mods"] = [row for row in cfg["external_mods"] if row.get("id") != "dragonrise_reforge"]
        canonical = json.dumps(cfg, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        self.assertEqual(hashlib.sha256(canonical).hexdigest(),
                         "65e298338b276473af17048bf671f922aa256120815cc49cc57b42c9d947f04d")

    def test_required_original_on_both_sides(self):
        cfg = json.loads((ROOT / "modlist.json").read_text(encoding="utf-8"))
        row = next(m for m in cfg["external_mods"] if m.get("id") == "dragonrise_reforge")
        self.assertIs(row["required"], True)
        self.assertEqual((delivery.NAME, delivery.PROJECT_ID, delivery.FILE_ID,
                          delivery.SIZE, delivery.SHA256, delivery.SHA512, delivery.SIDES),
                         tuple(row[k] for k in ("file_name", "curseforge_project_id", "curseforge_file_id",
                                                "file_size", "sha256", "sha512", "environment")))
