#!/usr/bin/env python3
"""Create the release assets and checksums with the offline TechQuest signing key."""
import argparse
import base64
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))
from scripts.release_assets import manifest_bytes, release_manifest, write_checksums

PUBLIC_KEY = ROOT / "windows-installer/assets/update-public-key.pem"


def openssl(args, *, data=None):
    return subprocess.run(["openssl", *args], input=data, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, check=True).stdout


def sign_release(pack, installer, tag, private_key, output, *, prerelease=False, public_key=PUBLIC_KEY):
    private_key = private_key.resolve(strict=True)
    output = output.resolve()
    if private_key.is_relative_to(ROOT) or output.is_relative_to(ROOT):
        raise ValueError("Keep the private key and output outside the repository")
    public_der = openssl(["pkey", "-pubin", "-in", str(public_key), "-outform", "DER"])
    if openssl(["pkey", "-in", str(private_key), "-pubout", "-outform", "DER"]) != public_der:
        raise ValueError("The signing key does not match the public key embedded in TechQuest")
    original = release_manifest(pack, installer, tag, prerelease=prerelease)
    with tempfile.TemporaryDirectory(prefix=".techquest-sign-", dir=output.parent) as temp:
        stage = Path(temp) / "assets"
        stage.mkdir()
        pack_asset = stage / pack.name
        exe_asset = stage / installer.name
        shutil.copyfile(pack, pack_asset)
        shutil.copyfile(installer, exe_asset)
        doc = release_manifest(pack_asset, exe_asset, tag, prerelease=prerelease)
        if doc != original:
            raise ValueError("Release inputs changed during staging")
        data = manifest_bytes(doc)
        signature = openssl(["dgst", "-sha256", "-sign", str(private_key)], data=data)
        if len(signature) != 384:
            raise ValueError("The signing key must be RSA-3072")
        (stage / "techquest-release.json").write_bytes(data)
        (stage / "techquest-release.sig").write_bytes(base64.b64encode(signature) + b"\n")
        write_checksums(stage, doc)
        if output.exists():
            raise FileExistsError("Choose an output directory that does not already exist")
        stage.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--pack", required=True, type=Path)
    parser.add_argument("--installer", required=True, type=Path)
    parser.add_argument("--private-key", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--prerelease", action="store_true")
    args = parser.parse_args()
    sign_release(args.pack, args.installer, args.tag, args.private_key, args.out,
                 prerelease=args.prerelease)
    print(f"Created signed release assets and checksums in {args.out}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        print(f"Signing failed: {exc}", file=sys.stderr)
        sys.exit(1)
