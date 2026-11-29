"""Synthetic fixtures exercise retention and the real mod-directory transaction."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import optional_mod_retention as retention
from scripts.mods_transaction import activate_staged_mods


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.active = self.root / "mods"
        self.stage = self.root / ".staging"
        self.active.mkdir()
        self.stage.mkdir()
        self.original = b"synthetic DragonRise fixture"
        self.dependency = b"synthetic Superb Warfare fixture"
        self.source = self.active / retention.DRAGONRISE_NAME
        self.source.write_bytes(self.original)
        self.sbw = self.stage / "superbwarfare-test.jar"
        self.sbw.write_bytes(self.dependency)
        for name, payload in (("DRAGONRISE_SHA256", self.original), ("SBW_SHA256", self.dependency)):
            mock = patch.object(retention, name, hashlib.sha256(payload).hexdigest())
            mock.start()
            self.addCleanup(mock.stop)

    def test_upgrade_and_settings_unchanged(self):
        for relative, payload in {"options.txt": b"key_key.jump:key.keyboard.unknown\nkey_mod.action:key.keyboard.k\n",
                                  "config/player.toml": b"custom=true", "saves/world/level.dat": b"world",
                                  "XaeroWaypoints/points.txt": b"waypoints"}.items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file() and p.parent not in (self.active, self.stage)}
        (self.active / "untrusted.jar").write_bytes(b"other")
        self.assertTrue(retention.retain_dragonrise(self.active, self.stage))
        activate_staged_mods(self.root, self.stage)
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertFalse((self.active / "untrusted.jar").exists())
        self.assertEqual((self.root / ".techquest-previous-mods" / self.source.name).read_bytes(), self.original)
        self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_failed_activation_restores_original_and_prior_backup(self):
        backup = self.root / ".techquest-previous-mods"
        backup.mkdir()
        (backup / "older.jar").write_bytes(b"older")
        retention.retain_dragonrise(self.active, self.stage)
        def fail():
            raise OSError("simulated activation failure")
        with self.assertRaises(OSError):
            activate_staged_mods(self.root, self.stage, fail)
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertEqual((backup / "older.jar").read_bytes(), b"older")
        self.assertEqual((self.stage / self.source.name).read_bytes(), self.original)

    def test_absent(self):
        self.source.unlink()
        self.assertFalse(retention.retain_dragonrise(self.active, self.stage))

    def test_bad_original(self):
        self.source.write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            retention.retain_dragonrise(self.active, self.stage)
        self.assertEqual(self.source.read_bytes(), b"tampered")

    def test_bad_dependency(self):
        self.sbw.write_bytes(b"incompatible")
        with self.assertRaises(ValueError):
            retention.retain_dragonrise(self.active, self.stage)
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_duplicate_dependency(self):
        (self.stage / "superbwarfare-other.jar").write_bytes(self.dependency)
        with self.assertRaises(ValueError):
            retention.retain_dragonrise(self.active, self.stage)

    def test_collision(self):
        (self.stage / self.source.name).write_bytes(b"existing staged data")
        with self.assertRaises(ValueError):
            retention.retain_dragonrise(self.active, self.stage)
        self.assertEqual((self.stage / self.source.name).read_bytes(), b"existing staged data")

    def test_symlink(self):
        self.source.unlink()
        external = self.root / "external.jar"
        external.write_bytes(self.original)
        self.source.symlink_to(external)
        with self.assertRaises(ValueError):
            retention.retain_dragonrise(self.active, self.stage)


if __name__ == "__main__":
    unittest.main()
