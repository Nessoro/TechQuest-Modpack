import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("compat_builder", ROOT / "build_pack.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
spec = importlib.util.spec_from_file_location("compat_installer", ROOT / "scripts/install_server.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class CompatibilityTests(unittest.TestCase):
    def test_forgematica_primary_sources_cannot_replace_runtime_jar(self):
        files = [{"filename": "forgematica-0.4.3+mc1.21.1-sources.jar", "primary": True},
                 {"filename": "forgematica-0.4.3+mc1.21.1.jar", "primary": False}]
        self.assertEqual(builder.select_mod_file({"files": files}), files[1])
        with self.assertRaisesRegex(builder.BuildError, "no runtime JAR"):
            builder.select_mod_file({"files": files[:1]})

    def test_rebuild_removes_old_sodium_without_removing_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("sodium-0.8.13.jar", "sodium-0.6.13.jar", "README.txt"):
                (root / name).write_text("fixture")
            builder.remove_stale_generated_jars(root, {"sodium-0.6.13.jar"})
            self.assertEqual({p.name for p in root.iterdir()}, {"sodium-0.6.13.jar", "README.txt"})

    def test_server_keeps_compatibility_jar_and_excludes_rpg_core(self):
        cfg = {"version": "test", "pack_name": "Test", "description": "Test",
               "minecraft": "1.21.1", "loader_version": "21.1.264"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pack = root / "test.mrpack"
            builder.make_mrpack(cfg, [], pack)
            mods = root / "mods"
            mods.mkdir()
            installer.install_compatibility(pack, mods)
            self.assertEqual({p.name for p in mods.glob("*.jar")}, {builder.COMPAT_JAR_NAME})
            with zipfile.ZipFile(mods / builder.COMPAT_JAR_NAME) as jar:
                for method in ("smelting", "blasting"):
                    for metal in ("tin", "silver", "uranium"):
                        recipe = json.loads(jar.read(
                            f"data/create/recipe/{method}/ingot_{metal}_compat_ic2.json"))
                        self.assertEqual(recipe["result"]["id"], f"ic2:{metal}_ingot")
                self.assertIn("techquest-compat.mixins.json", jar.namelist())
            self.assertEqual((mods / builder.COMPAT_JAR_NAME).read_bytes(), builder.compatibility_jar())

    def test_server_patch_changes_only_common_mixin_list_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "superbwarfare-0.8.9.2-mc1.21.1-test.jar"
            config = {"mixins": ["LevelMixin", "ClientLevelMixin"], "client": ["ClientLevelMixin"]}
            original_class = b"unchanged-class-bytes"
            with zipfile.ZipFile(path, "w") as jar:
                jar.writestr("mixins.superbwarfare.json", json.dumps(config))
                jar.writestr("example.class", original_class)
            self.assertTrue(builder.patch_superb_server_jar(path))
            once = path.read_bytes()
            self.assertFalse(builder.patch_superb_server_jar(path))
            self.assertEqual(path.read_bytes(), once)
            with zipfile.ZipFile(path) as jar:
                patched = json.loads(jar.read("mixins.superbwarfare.json"))
                self.assertEqual(patched["mixins"], ["LevelMixin"])
                self.assertEqual(patched["client"], ["ClientLevelMixin"])
                self.assertEqual(jar.read("example.class"), original_class)

    def test_client_and_gui_keep_compatibility_but_exclude_rpg_core(self):
        import scripts.install_client as client
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = {"version": "0.3.3-alpha", "pack_name": "TechQuest test",
                   "description": "Test", "minecraft": "1.21.1",
                   "loader_version": "21.1.264"}
            archive_path = root / "test.mrpack"
            builder.make_mrpack(cfg, [], archive_path)
            game = root / "game"
            with zipfile.ZipFile(archive_path) as archive:
                self.assertIn("overrides/mods/" + builder.COMPAT_JAR_NAME, archive.namelist())
                self.assertNotIn("overrides/mods/techquest-rpg-core-0.1.0.jar", archive.namelist())
                client.install_guide_overrides(archive, game)
            self.assertEqual((game / "mods" / builder.COMPAT_JAR_NAME).read_bytes(), builder.compatibility_jar())
            self.assertFalse((game / "mods/techquest-rpg-core-0.1.0.jar").exists())
            gui = (ROOT / "windows-installer" / "Program.cs").read_text(encoding="utf-8")
            self.assertIn('relative == "mods/techquest-compat-1.0.0.jar"', gui)
            self.assertNotIn('relative == "mods/techquest-rpg-core-0.1.0.jar"', gui)
            self.assertIn("TransactionalMods.InstallEmbeddedAsync", gui)
            updater = (ROOT / "windows-installer" / "ReleaseUpdates.cs").read_text(encoding="utf-8")
            self.assertIn('name is not ("techquest-compat-1.0.0.jar"', updater)

    def test_pack_uses_pinned_create_and_superb_warfare(self):
        cfg = json.loads((ROOT / "modlist.json").read_text(encoding="utf-8"))
        pins = {entry["project"]: entry.get("version_id") for entry in cfg["mods"]}
        self.assertEqual(pins["create"], "UjX6dr61")
        self.assertEqual(pins["superb-warfare"], "bl7W8fjU")
        self.assertFalse(any(mod["project"] == "iris" for mod in cfg["mods"]))

    def test_installer_writes_separate_property_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            installer.prepare_properties(root)
            lines = (root / "server.properties").read_text().splitlines()
            self.assertIn("online-mode=true", lines)
            self.assertIn("enforce-whitelist=true", lines)
            self.assertFalse(any("\\n" in line for line in lines))
            self.assertIn("view-distance=14", lines)
            self.assertIn("simulation-distance=5", lines)

    def test_same_client_options_and_server_book_are_installed_without_overwriting(self):
        import scripts.install_client as client
        cfg = builder.load_cfg()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pack = root / "pack.mrpack"
            builder.make_mrpack(cfg, [], pack)
            game, server = root / "game", root / "server"
            with zipfile.ZipFile(pack) as archive:
                client.install_guide_overrides(archive, game)
            settings = (game / "options.txt").read_bytes()
            self.assertEqual(settings, builder.client_options(cfg))
            self.assertIn(b"graphicsMode:0\n", settings)
            self.assertIn(b"maxFps:60\n", settings)
            (game / "options.txt").write_text("player-settings")
            with zipfile.ZipFile(pack) as archive:
                client.install_guide_overrides(archive, game)
            self.assertEqual((game / "options.txt").read_text(), "player-settings")
            installer.install_guide_overrides(pack, server)
            book = server / "patchouli_books/techquest_guide/book.json"
            self.assertTrue(book.is_file())
            self.assertTrue((server / "config/openloader/packs/techquest_starter_guide.zip").is_file())
            book.write_text("operator-edited-book")
            installer.install_guide_overrides(pack, server)
            self.assertEqual(book.read_text(), "operator-edited-book")

    def test_reviewed_lithostitched_side_override_survives_modrinth_server_only_tag(self):
        cfg = builder.load_cfg()
        entry = next(row for row in cfg["mods"] if row["project"] == "lithostitched")
        self.assertEqual(entry["version_id"], "sPmtDq1X")
        version = {"id": "sPmtDq1X", "version_number": "1.8.0-neoforge-21.1",
                   "version_type": "release", "files": [{"filename": "lithostitched.jar"}]}
        def fetch(path, args=None):
            if path.endswith("/version"):
                return [version]
            return {"id": "litho-id", "project_type": "mod", "client_side": "unsupported", "server_side": "required"}
        with patch.object(builder, "get_json", side_effect=fetch):
            rows, skipped = builder.resolve_manifest(dict(cfg, mods=[entry], modrinth_lock={}))
        self.assertFalse(skipped)
        self.assertEqual(rows[0]["environment"], {"client": "required", "server": "required"})

    def test_structure_generators_are_pinned_and_included_for_singleplayer(self):
        cfg = builder.load_cfg()
        mods = {row["project"]: row for row in cfg["mods"]}
        for slug in ("when-dungeons-arise", "yungs-better-strongholds",
                     "yungs-better-nether-fortresses", "yungs-better-dungeons",
                     "yungs-better-mineshafts"):
            with self.subTest(project=slug):
                row = mods[slug]
                self.assertTrue(row["version_id"])
                self.assertEqual(row["environment"], {"client": "required", "server": "required"})


class ExactDependencyTests(unittest.TestCase):
    def version(self, project, version_id, number, date, deps=()):
        return {"id": version_id, "project_id": project, "version_number": number,
                "version_type": "release", "date_published": date,
                "dependencies": list(deps), "files": [{"filename": project + "-" + version_id + ".jar",
                "url": "https://example.org/mod.jar", "primary": True,
                "size": 2048, "hashes": {"sha1": "a" * 40}}]}

    def fixture(self):
        versions = {
            "iris": [self.version("iris", "iris-fixed", "1.8.12", "2026-01-01",
                     [{"dependency_type": "required", "project_id": "sodium", "version_id": "sodium-old"}])],
            "sodium": [self.version("sodium", "sodium-new", "0.8.13", "2026-02-01"),
                       self.version("sodium", "sodium-old", "0.6.13", "2025-01-01")],
        }
        def fetch(path, args=None):
            parts = path.split("/")
            slug = parts[2]
            if path.endswith("/version"):
                return versions[slug]
            return {"id": slug, "title": slug, "project_type": "mod"}
        return fetch

    def test_uses_required_version_id_instead_of_latest(self):
        cfg = {"loader": "neoforge", "minecraft": "1.21.1", "mods": [{"project": "iris"}]}
        with patch.object(builder, "get_json", side_effect=self.fixture()):
            result, skipped = builder.resolve_manifest(cfg)
        self.assertFalse(skipped)
        self.assertEqual(next(m["version_id"] for m in result if m["id"] == "sodium"), "sodium-old")

    def test_conflicting_exact_pins_fail_instead_of_emitting_broken_pack(self):
        cfg = {"loader": "neoforge", "minecraft": "1.21.1", "mods": [
            {"project": "sodium", "version_id": "sodium-new"}, {"project": "iris"}]}
        with patch.object(builder, "get_json", side_effect=self.fixture()):
            with self.assertRaisesRegex(builder.BuildError, "Exact dependency conflict"):
                builder.resolve_manifest(cfg)

    def test_pinned_version_not_in_compatible_results_is_rejected(self):
        cfg = {"loader": "neoforge", "minecraft": "1.21.1", "mods": [
            {"project": "sodium", "version_id": "wrong-minecraft-version"}]}
        with patch.object(builder, "get_json", side_effect=self.fixture()):
            with self.assertRaises(builder.BuildError):
                builder.resolve_manifest(cfg)


if __name__ == "__main__":
    unittest.main()
