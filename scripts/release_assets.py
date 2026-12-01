"""Prepare offline signing inputs from one verified TechQuest CI build."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPO = "Nessoro/TechQuest-Modpack"
VERSION = re.compile(r"0\.3\.3\.[1-9][0-9]{0,8}")


def asset(path, name, limit):
    size = path.stat().st_size
    if path.name != name or not 0 < size <= limit:
        raise ValueError(f"Expected {name} within the release size limit")
    with path.open("rb") as source:
        sha256 = hashlib.file_digest(source, "sha256").hexdigest()
        source.seek(0)
        sha512 = hashlib.file_digest(source, "sha512").hexdigest()
    return {"name": name, "size": size, "sha256": sha256, "sha512": sha512}


def release_manifest(pack, installer, tag, *, prerelease):
    with zipfile.ZipFile(pack) as archive:
        index = json.loads(archive.read("modrinth.index.json"))
    version = index["versionId"]
    if (index["game"] != "minecraft" or
            index["dependencies"] != {"minecraft": "1.21.1", "neoforge": "21.1.264"} or
            not VERSION.fullmatch(version) or tag != "v" + version):
        raise ValueError("The release tag, version and pinned Minecraft/NeoForge must match")
    if not prerelease:
        cfg = json.loads((ROOT / "modlist.json").read_text(encoding="utf-8"))
        sources = cfg.get("external_mods", [])
        if cfg["version"] != version or not any(row.get("id") == "dragonrise_reforge" for row in sources):
            raise ValueError("Stable releases require the authorized mandatory DragonRise source")
        from scripts import dragonrise_delivery
        dragonrise_delivery.check_config(sources, version)
        dragonrise_delivery.check_index(index)
        source = next(row for row in sources if row.get("id") == "dragonrise_reforge")
        entry = next(row for row in index["files"] if row["path"] == "mods/" + dragonrise_delivery.NAME)
        if entry["downloads"] != [source["download_url"]]:
            raise ValueError("DragonRise manifest and reviewed source differ")
    return {"schema": 2, "repository": REPO, "tag": tag, "versionId": version,
            "prerelease": prerelease, "pack": asset(pack, f"TechQuest_{version}.mrpack", 64 * 1024**2),
            "installer": asset(installer, f"TechQuest_{version}.exe", 250 * 1024**2)}


def manifest_bytes(doc):
    return (json.dumps(doc, indent=2) + "\n").encode("utf-8")


def write_checksums(directory, doc):
    for algorithm, name in (("sha256", "SHA256SUMS.txt"), ("sha512", "SHA512SUMS.txt")):
        (directory / name).write_bytes("".join(
            f"{item[algorithm]}  {item['name']}\n" for item in (doc["installer"], doc["pack"])
        ).encode("ascii"))


def prepare(pack, installer, identity_path, scan_sha_path, scan_status_path, output, commit, run_id):
    cfg = json.loads((ROOT / "modlist.json").read_text(encoding="utf-8"))
    version = cfg["version"]
    prerelease = not any(row.get("id") == "dragonrise_reforge" for row in cfg.get("external_mods", []))
    doc = release_manifest(pack, installer, "v" + version, prerelease=prerelease)
    identity = json.loads(identity_path.read_text(encoding="utf-8-sig"))
    expected = {"commit": commit, "version": version, "filename": installer.name,
                "run_id": run_id, "sha256": doc["installer"]["sha256"]}
    if any(str(identity.get(key)) != value for key, value in expected.items()):
        raise ValueError("Windows build identity differs from the selected commit, run or EXE")
    if (scan_sha_path.read_text().split()[0] != doc["installer"]["sha256"] or
            "ClamAV exit code: 0" not in scan_status_path.read_text().splitlines()):
        raise ValueError("This EXE has no matching successful ClamAV report")
    output.mkdir(parents=True, exist_ok=False)
    (output / "techquest-release.unsigned.json").write_bytes(manifest_bytes(doc))
    write_checksums(output, doc)
    names = [doc["installer"]["name"], doc["pack"]["name"], "techquest-release.json",
             "techquest-release.sig", "SHA256SUMS.txt", "SHA512SUMS.txt"]
    plan = {"status": "UNSIGNED_INTERNAL_INPUTS", "build_identity": identity,
            "production_source_gate_passed": not prerelease,
            "assets": {name: f"https://github.com/{REPO}/releases/download/{doc['tag']}/{name}" for name in names}}
    (output / "release-inputs.json").write_bytes(manifest_bytes(plan))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pack", "installer", "identity", "scan-sha", "scan-status", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    prepare(args.pack, args.installer, args.identity, args.scan_sha, args.scan_status,
            args.output, args.commit, args.run_id)


if __name__ == "__main__":
    # Support the direct script command documented for CI.
    sys.path.insert(0, str(ROOT))
    main()
