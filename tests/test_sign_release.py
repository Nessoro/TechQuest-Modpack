import base64
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import zipfile

from scripts.sign_release import openssl, sign_release


@unittest.skipUnless(shutil.which("openssl"), "OpenSSL required")
class ReleaseSigningTest(unittest.TestCase):
    def test_offline_signature_matches_both_assets_and_rejects_wrong_identity(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            private_key = root / "fixture-private.pem"
            public_key = root / "fixture-public.pem"
            private_key.write_bytes(openssl(["genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:3072"]))
            public_key.write_bytes(openssl(["pkey", "-in", str(private_key), "-pubout"]))
            pack = root / "TechQuest_0.3.3.23.mrpack"
            installer = root / "TechQuest_0.3.3.23.exe"
            installer.write_bytes(b"test installer, never executed")
            with zipfile.ZipFile(pack, "w") as archive:
                archive.writestr("modrinth.index.json", json.dumps({
                    "game": "minecraft", "versionId": "0.3.3.23",
                    "dependencies": {"minecraft": "1.21.1", "neoforge": "21.1.264"},
                }))
            out = root / "released"
            with self.assertRaisesRegex(ValueError, "signing key does not match"):
                sign_release(pack, installer, "v0.3.3.23", private_key, out)
            with self.assertRaisesRegex(ValueError, "release tag"):
                sign_release(pack, installer, "v0.3.3.24", private_key, out, public_key=public_key)
            self.assertFalse(out.exists())
            with self.assertRaisesRegex(ValueError, "authorized mandatory DragonRise"):
                sign_release(pack, installer, "v0.3.3.23", private_key, out, public_key=public_key)
            sign_release(pack, installer, "v0.3.3.23", private_key, out, prerelease=True, public_key=public_key)
            manifest = out / "techquest-release.json"
            signature = root / "signature.bin"
            signature.write_bytes(base64.b64decode((out / "techquest-release.sig").read_bytes()))
            self.assertEqual(signature.stat().st_size, 384)
            self.assertIn(b"Verified OK", openssl(
                ["dgst", "-sha256", "-verify", str(public_key), "-signature", str(signature), str(manifest)]
            ))
            data = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(data["tag"], "v0.3.3.23")
            self.assertTrue(data["prerelease"])
            self.assertEqual({item.name for item in out.iterdir()},
                             {pack.name, installer.name, "techquest-release.json", "techquest-release.sig",
                              "SHA256SUMS.txt", "SHA512SUMS.txt"})
            for algorithm in ("sha256", "sha512"):
                lines = (out / (algorithm.upper() + "SUMS.txt")).read_text().splitlines()
                self.assertEqual(lines, [
                    hashlib.new(algorithm, file.read_bytes()).hexdigest() + "  " + file.name
                    for file in (installer, pack)
                ])
            for field, source in [("pack", pack), ("installer", installer)]:
                content = source.read_bytes()
                self.assertEqual(data[field], {
                    "name": source.name, "size": len(content),
                    "sha256": hashlib.sha256(content).hexdigest(),
                    "sha512": hashlib.sha512(content).hexdigest(),
                })
                self.assertEqual((out / source.name).read_bytes(), content)
