#!/usr/bin/env python3
"""Create the four versioned release assets with the offline TechQuest signing key."""
import argparse
import base64
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "Nessoro/TechQuest-Modpack"
PUBLIC_KEY = ROOT / "windows-installer/assets/update-public-key.pem"
VERSION = re.compile(r"0\.3\.3\.[1-9][0-9]{0,8}")


def openssl(args, *, data=None):
    return subprocess.run(["openssl", *args], input=data, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, check=True).stdout


def asset(path, name, limit):
    size = path.stat().st_size
    if path.name != name or not 0 < size <= limit:
        raise ValueError(f"Expected {name} within the release size limit")
    with path.open("rb") as source:
        sha256 = hashlib.file_digest(source, "sha256").hexdigest()
        source.seek(0)
        sha512 = hashlib.file_digest(source, "sha512").hexdigest()
    return {"name": name, "size": size, "sha256": sha256, "sha512": sha512}


def sign_release(pack, installer, tag, private_key, output, *, prerelease=False, public_key=PUBLIC_KEY):
    private_key = private_key.resolve(strict=True)
    output = output.resolve()
    if private_key.is_relative_to(ROOT) or output.is_relative_to(ROOT):
        raise ValueError("Keep the private key and output outside the repository")
    public_der = openssl(["pkey", "-pubin", "-in", str(public_key), "-outform", "DER"])
    if openssl(["pkey", "-in", str(private_key), "-pubout", "-outform", "DER"]) != public_der:
        raise ValueError("The signing key does not match the public key embedded in TechQuest")
    with zipfile.ZipFile(pack) as archive:
        index = json.loads(archive.read("modrinth.index.json"))
    deps = index["dependencies"]
    version = index["versionId"]
    if (index["game"] != "minecraft" or deps["minecraft"] != "1.21.1" or
            deps["neoforge"] != "21.1.264" or not VERSION.fullmatch(version) or tag != "v" + version):
        raise ValueError("The release tag, version and pinned Minecraft/NeoForge must match")
    with tempfile.TemporaryDirectory(prefix=".techquest-sign-", dir=output.parent) as temp:
        stage = Path(temp) / "assets"
        stage.mkdir()
        pack_asset = stage / f"TechQuest_{version}.mrpack"
        exe_asset = stage / f"TechQuest_{version}.exe"
        asset(pack, pack_asset.name, 64 * 1024**2)
        asset(installer, exe_asset.name, 250 * 1024**2)
        shutil.copyfile(pack, pack_asset)
        shutil.copyfile(installer, exe_asset)
        doc = {
            "schema": 2, "repository": REPO, "tag": tag, "versionId": version, "prerelease": prerelease,
            "pack": asset(pack_asset, pack_asset.name, 64 * 1024**2),
            "installer": asset(exe_asset, exe_asset.name, 250 * 1024**2),
        }
        data = (json.dumps(doc, indent=2) + "\n").encode("utf-8")
        signature = openssl(["dgst", "-sha256", "-sign", str(private_key)], data=data)
        if len(signature) != 384:
            raise ValueError("The signing key must be RSA-3072")
        (stage / "techquest-release.json").write_bytes(data)
        (stage / "techquest-release.sig").write_bytes(base64.b64encode(signature) + b"\n")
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
    print(f"Created four signed release assets in {args.out}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        print(f"Signing failed: {exc}", file=sys.stderr)
        sys.exit(1)
