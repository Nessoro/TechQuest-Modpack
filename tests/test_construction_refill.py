import json
import tomllib
import unittest
from pathlib import Path
import build_pack

ROOT = Path(__file__).resolve().parents[1]

class ConstructionRefillTests(unittest.TestCase):
    def test_exact_pins_and_exclusion(self):
        cfg = build_pack.load_cfg()
        rows = {m["project"]: m for m in cfg["mods"]}
        for slug, pid, vid in (("building-wands", "XkisZUfp", "nvMyIx0w"),
                               ("inventory-essentials", "Boon8xwi", "MVsaPKmO")):
            self.assertEqual(rows[slug]["version_id"], vid)
            self.assertEqual(cfg["modrinth_lock"][pid]["version_id"], vid)
            self.assertEqual(rows[slug]["environment"], {"client": "required", "server": "required"})
        for slug in rows:
            self.assertNotIn("building-gadgets", slug)
            self.assertNotIn("inventory-profiles-next", slug)
        for extra in cfg.get("external_mods", []):
            self.assertNotIn("buildinggadgets", extra["file_name"].lower())
    def test_refill_config_and_installer_paths(self):
        path = "config/inventoryessentials-common.toml"
        data = tomllib.loads(build_pack.construction_config_overrides(build_pack.load_cfg())[path].decode())
        self.assertIs(data["enableStackRefill"], True)
        self.assertIs(data["enableToolRefill"], False)
        for file in ("scripts/install_client.py", "scripts/install_server.py", "windows-installer/Program.cs"):
            self.assertIn(path, (ROOT / file).read_text(encoding="utf-8"))
