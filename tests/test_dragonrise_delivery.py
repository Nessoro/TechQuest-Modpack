"""Automatic client/server delivery using synthetic JARs and the real installation entry points."""
import copy
import hashlib
import io
import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from unittest.mock import patch

import build_pack
from scripts import dragonrise_delivery as delivery
from scripts import install_client, install_server
from scripts import optional_mod_retention as retention
from scripts import security_audit, release_assets
from scripts import smoke_dragonrise_server

ORIGIN = "https://github.com/TestAuthor/DragonRise/releases/download/v1.5.1/" + delivery.NAME
SBW_NAME = "superbwarfare-0.8.9.2-fixture.jar"
SBW_URL = "https://cdn.modrinth.com/data/Test/versions/Sbw/" + SBW_NAME


def jar(mod):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("META-INF/neoforge.mods.toml", f'[[mods]]\nmodId="{mod}"\n')
        archive.writestr("test-resource", b"x" * 2048)
        if mod == "superbwarfare":
            archive.writestr("mixins.superbwarfare.json", json.dumps({"mixins": ["ClientLevelMixin", "SharedMixin"], "client": ["ClientLevelMixin"]}))
    return buffer.getvalue()


def hashes(blob):
    return {name: hashlib.new(name, blob).hexdigest() for name in ("sha1", "sha256", "sha512")}


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.payload = jar("dragonrise_reforge")
        self.sbw = jar("superbwarfare")
        self.dragon_hashes = hashes(self.payload)
        for obj, values in (
                (delivery, {"SIZE": len(self.payload), "SHA256": self.dragon_hashes["sha256"],
                            "SHA512": self.dragon_hashes["sha512"]}),
                (retention, {"DRAGONRISE_SHA256": self.dragon_hashes["sha256"],
                             "SBW_SHA256": hashes(self.sbw)["sha256"]})):
            for name, value in values.items():
                mock = patch.object(obj, name, value)
                mock.start()
                self.addCleanup(mock.stop)
        self.cfg = build_pack.load_cfg()
        row = next(item for item in self.cfg["external_mods"] if item.get("id") == "dragonrise_reforge")
        self.row = dict(row, download_url=ORIGIN, authorization_evidence="https://example.test/approval/1",
                        file_size=len(self.payload), sha256=delivery.SHA256, sha512=delivery.SHA512)
        self.cfg["external_mods"] = [self.row]
        mock = patch.object(build_pack, "get_url", lambda url: self.sbw if url == SBW_URL else self.fail(url))
        mock.start()
        self.addCleanup(mock.stop)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def pack(self):
        with patch.object(delivery.urllib.request, "build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(self.payload)
            external = build_pack.external_records(self.cfg)
            self.assertEqual(external[0]["data"], self.payload)
            self.assertEqual(opener.return_value.open.call_args.args[0].full_url, ORIGIN)
            self.assertEqual(len(external), 1)
        file = {"filename": SBW_NAME, "size": len(self.sbw), "url": SBW_URL, "hashes": hashes(self.sbw)}
        pack = self.root / "fixture.mrpack"
        build_pack.make_mrpack(self.cfg, [{"file": file, "environment": delivery.SIDES}], pack,
                               external_files=external)
        with zipfile.ZipFile(pack) as archive:
            index = json.loads(archive.read("modrinth.index.json"))
            self.assertFalse(any(delivery.NAME in name for name in archive.namelist()))
        return pack, index

    def test_approval_and_exact_source_required(self):
        for changed in (
            {"download_url": None}, {"authorization_evidence": None}, {"required": False},
            {"file_size": len(self.payload) - 1}, {"curseforge_file_id": 9080151},
            {"download_url": "https://edge.forgecdn.net/files/9208/25/" + delivery.NAME},
            {"download_url": ORIGIN + "?token=secret"}, {"download_url": ORIGIN.replace("github.com", "github.com@evil.test")},
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                build_pack.external_records(dict(self.cfg, external_mods=[dict(self.row, **changed)]))

    def test_mandatory_versions_do_not_block_historical_installs(self):
        for version in ("0.3.3.22", "0.3.3.23", "0.3.3.26", "0.3.3.27", "0.3.3.28", "0.3.3.29"):
            with self.subTest(version=version):
                delivery.check_config([], version=version)
                delivery.check_index({"versionId": version, "files": []})
        for version in ("0.3.3.24", "0.3.3.25", "0.3.3.30", "0.3.3.31"):
            with self.subTest(version=version):
                with self.assertRaises(ValueError):
                    delivery.check_config([], version=version)
                with self.assertRaises(ValueError):
                    delivery.check_index({"versionId": version, "files": []})

    def test_production_manifest_binds_exact_reviewed_source(self):
        source_pack, _ = self.pack()
        version = self.cfg["version"]
        package = self.root / f"TechQuest_{version}.mrpack"
        source_pack.rename(package)
        exe = self.root / f"TechQuest_{version}.exe"
        exe.write_bytes(b"synthetic release fixture")

        def write_source(record):
            config = dict(self.cfg, external_mods=[record])
            (self.root / "modlist.json").write_text(json.dumps(config), encoding="utf-8")

        with patch.object(release_assets, "ROOT", self.root):
            write_source(self.row)
            doc = release_assets.release_manifest(package, exe, "v" + version, prerelease=False)
            self.assertFalse(doc["prerelease"])
            self.assertEqual(doc["installer"]["sha512"], hashes(exe.read_bytes())["sha512"])
            for changed in (
                {"authorization_evidence": None},
                {"download_url": ORIGIN.replace("TestAuthor", "DifferentAuthor")},
            ):
                with self.subTest(changed=changed), self.assertRaises(ValueError):
                    write_source(dict(self.row, **changed))
                    release_assets.release_manifest(package, exe, "v" + version, prerelease=False)

    def test_manifest_both_sides_and_exact_identity(self):
        pack, index = self.pack()
        row = next(entry for entry in index["files"] if entry["path"] == "mods/" + delivery.NAME)
        self.assertEqual(delivery.SIDES, row["env"])
        self.assertEqual(row["fileSize"], len(self.payload))
        self.assertEqual(row["hashes"]["sha512"], self.dragon_hashes["sha512"])
        self.assertEqual(row["downloads"], [ORIGIN])
        audited_files, _ = security_audit.manifest_entries([pack])
        with patch.object(delivery.urllib.request, "build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(self.payload)
            report = security_audit.download_and_verify(audited_files[row["path"]], self.root / "audit")
        self.assertEqual(report["sha256"], self.dragon_hashes["sha256"])
        for change in (
                {"env": {"client": "required", "server": "optional"}},
                {"hashes": {"sha1": "a" * 40, "sha512": "f" * 128}}, {"downloads": [ORIGIN + "?new=1"]}):
            bad_index = copy.deepcopy(index)
            bad_index["files"][bad_index["files"].index(row)].update(change)
            with self.assertRaises(ValueError):
                install_client.client_records(bad_index)
            with self.assertRaises(ValueError):
                list(install_server.server_records(bad_index))
        index["files"].remove(row)
        with self.assertRaises(ValueError):
            delivery.check_index(index)

    def test_clean_install_identical_and_upgrade_reuses_local_original(self):
        pack, _ = self.pack()
        locations = [(self.root / "client", install_client.install, "TECHQUEST_LAUNCHER_README.txt"),
                     (self.root / "server", lambda p, root: install_server.install_pack(p, root, skip_neoforge=True),
                      "TECHQUEST_README.txt")]
        for root, install, marker in locations:
            with patch.object(delivery.urllib.request, "build_opener") as opener:
                opener.return_value.open.return_value = io.BytesIO(self.payload)
                install(pack, root)
                opener.return_value.open.assert_called_once()
            self.assertTrue((root / marker).is_file())
            self.assertEqual((root / "mods" / delivery.NAME).read_bytes(), self.payload)
            for relative in ("saves/fixture/level.dat", "world/level.dat", "options.txt", "XaeroWorldMap/map.dat",
                             "config/user.toml"):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"protected data")
            with patch.object(delivery, "fetch_original", side_effect=AssertionError("verified local copy must be reused")):
                install(pack, root)
            for relative in ("saves/fixture/level.dat", "world/level.dat", "options.txt", "XaeroWorldMap/map.dat",
                             "config/user.toml"):
                self.assertEqual((root / relative).read_bytes(), b"protected data")
            self.assertEqual((root / "mods" / delivery.NAME).read_bytes(), self.payload)
        self.assertEqual((self.root / "client/mods" / delivery.NAME).read_bytes(),
                         (self.root / "server/mods" / delivery.NAME).read_bytes())
        self.assertEqual((self.root / "client/mods" / SBW_NAME).read_bytes(), self.sbw)
        with zipfile.ZipFile(self.root / "server/mods" / SBW_NAME) as sbw:
            self.assertEqual(json.loads(sbw.read("mixins.superbwarfare.json"))["mixins"], ["SharedMixin"])
        for root, _, _ in locations:
            with zipfile.ZipFile(root / "mods" / build_pack.COMPAT_JAR_NAME) as compat:
                recipes = [name for name in compat.namelist()
                           if name.startswith("data/techquest/recipe/dragonrise/") and name.endswith(".json")]
                self.assertEqual(len(recipes), 196)

    def test_corruption_and_refusal_do_not_activate_partial_installation(self):
        pack, _ = self.pack()
        for install in (install_client.install,
                        lambda p, root: install_server.install_pack(p, root, skip_neoforge=True)):
            for reason, data in (("checksum", bytes(len(self.payload))), ("denied", None),
                                 ("incompatible Superb Warfare", self.payload)):
                with self.subTest(reason=reason), patch.object(delivery.urllib.request, "build_opener") as opener:
                    if data is None:
                        opener.return_value.open.side_effect = urllib.error.HTTPError(ORIGIN, 403, "denied", {}, None)
                    else:
                        opener.return_value.open.return_value = io.BytesIO(data)
                    target = self.root / "broken"
                    if reason == "incompatible Superb Warfare":
                        with patch.object(retention, "SBW_SHA256", "f" * 64), self.assertRaises(ValueError):
                            install(pack, target)
                    else:
                        with self.assertRaises((ValueError, urllib.error.HTTPError)):
                            install(pack, target)
                    self.assertFalse((target / "mods").exists())

    def test_server_smoke_requires_automatic_original_before_boot(self):
        server = self.root / "server"
        mods = server / "mods"
        mods.mkdir(parents=True)
        (server / "user_jvm_args.txt").write_text("", encoding="utf-8")
        original = self.root / delivery.NAME
        original.write_bytes(self.payload)
        inventory = self.root / "inventory.json"
        inventory.write_text(json.dumps({"source": {"dragonrise_sha256": self.dragon_hashes["sha256"]}}))
        args = ["smoke", "--server", str(server), "--dragonrise", str(original), "--reports", str(self.root / "reports"),
                "--clean-installed", "--accept-minecraft-eula"]
        with patch.object(sys, "argv", args), patch.multiple(
                smoke_dragonrise_server, INVENTORY=inventory), patch.object(
                smoke_dragonrise_server, "expected_recipes", return_value=[]), patch.object(
                smoke_dragonrise_server, "recipe_fingerprint", return_value="fixture"), patch.object(
                smoke_dragonrise_server, "boot", return_value={"original_sbw_recipe_ids": ["fixture"]}) as boot:
            with self.assertRaisesRegex(ValueError, "Unexpected DragonRise"):
                smoke_dragonrise_server.main()
            boot.assert_not_called()
            self.assertFalse((server / "eula.txt").exists())
            (mods / delivery.NAME).write_bytes(self.payload)
            smoke_dragonrise_server.main()
            self.assertEqual([(call.args[2], call.args[3]) for call in boot.call_args_list],
                             [("present_clean", True), ("present_restart", True)])
            self.assertEqual((mods / delivery.NAME).read_bytes(), self.payload)

    def test_redirect_scope(self):
        redirect = delivery.ReleaseRedirect()
        request = urllib.request.Request(ORIGIN)
        with self.assertRaises(ValueError):
            redirect.redirect_request(request, None, 302, "", {}, "https://edge.forgecdn.net/" + delivery.NAME)
        with self.assertRaises(ValueError):
            redirect.redirect_request(request, None, 302, "", {}, "https://evil.test/" + delivery.NAME)
        allowed = "https://release-assets.githubusercontent.com/pinned?storage_token=short-lived"
        self.assertEqual(allowed, redirect.redirect_request(request, None, 302, "", {}, allowed).full_url)
