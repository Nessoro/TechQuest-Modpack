"""PR 85 only: phase 2 exact releases; no Doggie add-on."""
import json
import unittest
from pathlib import Path

class TouhouPilotTests(unittest.TestCase):
    def test_exact_release_and_sides(self):
        cfg = json.loads((Path(__file__).resolve().parents[1] / "modlist.json").read_text(encoding="utf-8"))
        self.assertEqual(("0.3.3.26","1.21.1","neoforge","21.1.264"), (cfg["version"],cfg["minecraft"],cfg["loader"],cfg["loader_version"]))
        rows = [m for m in cfg["mods"] if m["project"] == "touhou-little-maid"]
        self.assertEqual(1,len(rows))
        self.assertEqual("tXG1TkGx", rows[0]["version_id"])
        self.assertTrue(rows[0]["required"])
        self.assertEqual({"client":"required","server":"required"},rows[0]["environment"])
        self.assertEqual({"title":"Touhou Little Maid","version":"1.5.3-neoforge+mc1.21.1","version_id":"tXG1TkGx","filename":"touhoulittlemaid-1.5.3-neoforge+mc1.21.1.jar","sha512":"147bc10f5cc7159ee16c4918795155b3e52cf6bab5e09f588ed3fec14f8b47bbc512948bb8fef30346a47feba2692b6dbe20781c6cc1dc1d2c6b9377a9649bbe","environment":{"client":"required","server":"required"}},cfg["modrinth_lock"]["R0bDWFAW"])
        self.assertFalse(any("doggie" in str(m).lower() for section in ("mods","external_mods","optional_local_mods") for m in cfg[section]))
        rows = [m for m in cfg["external_mods"] if m["name"] == "Promaid"]
        self.assertEqual(1,len(rows))
        self.assertEqual({"name":"Promaid","file_name":"Touhou.Little.Maid-Promaid-1.21.1-neoforge-1.3.4.1.jar","version":"1.3.4.1","group":"NPC","source":"https://www.curseforge.com/minecraft/mc-mods/promaid/files/9341971","download_url":"https://mediafilez.forgecdn.net/files/9341/971/Touhou.Little.Maid-Promaid-1.21.1-neoforge-1.3.4.1.jar","sha256":"7f7e437f95a893753719c0533a59980c303c7169b20d95c622fe025cc4c3d865","file_size":18261971,"required":True,"note":"PR #85 phase 2 only; MIT, official CurseForge file 9341971. SHA-1 matched listing and SHA-256/SHA-512 measured from official CDN in run 46270693723. Requires Touhou Little Maid >=1.5.0; both sides. No bundled third-party JAR."},rows[0])
        self.assertEqual("bl7W8fjU",next(m["version_id"] for m in cfg["mods"] if m["project"]=="superb-warfare"))
        self.assertEqual("1.5.1",next(m["version"] for m in cfg["optional_local_mods"] if m["id"]=="dragonrise_reforge"))

    def test_promaid_build_rotate_unbound_by_default(self):
        import build_pack
        from scripts.audit_keybinds import analyze, verify_zoom
        cfg = build_pack.load_cfg()
        overrides = cfg["performance_profile"]["key_defaults"]
        self.assertEqual("key.keyboard.unknown", overrides["key.promaid.build_rotate"])
        self.assertEqual("key.keyboard.z", overrides["key.betterzoom.zoom"])
        self.assertIn(b"key_key.promaid.build_rotate:key.keyboard.unknown\n", build_pack.client_options(cfg))
        rows = [{"id": name, "code": code} for name, code in (
            ("key.promaid.build_rotate", 90), ("key.betterzoom.zoom", 90),
            ("gui.xaero_enlarge_map", 90), ("key.sophisticatedbackpacks.toggle_upgrade_1", 90))]
        report = analyze(rows, overrides)
        verify_zoom(report)
        self.assertEqual("key.keyboard.unknown", report["bindings"][0]["effective_key"])

    def test_server_warning_classifier_is_exact_and_fail_closed(self):
        from scripts.pilot_phase2_server import inspect_dist_warnings
        camera = "Attempted to load class net/minecraft/client/Camera for invalid dist DEDICATED_SERVER"
        observed = "\n".join((
            "[main/ERROR] [common.asm.RuntimeDistCleaner/DISTXFORM]: " + camera,
            "[main/WARN] [mixin/]: Error loading class: net/minecraft/client/Camera (java.lang.RuntimeException: " + camera + ")",
            "[main/WARN] [mixin/]: @Mixin target net.minecraft.client.Camera was not found legendary_monsters.mixins.json:CameraInvoker from mod legendary_monsters"))
        known, unexpected = inspect_dist_warnings(observed)
        self.assertEqual(3, len(known))
        self.assertEqual([], unexpected)
        for text in (observed.replace("from mod legendary_monsters", "from mod promaid"),
                     camera, observed + "\nClientLevelMixin from mod superbwarfare",
                     observed + "\nAttempted to load class net/minecraft/client/Minecraft for invalid dist DEDICATED_SERVER"):
            self.assertTrue(inspect_dist_warnings(text)[1])
