"""Export the Minecraft candidate's pinned dependencies for future port review."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))
from scripts.audit_jar_metadata import read_metadata
from scripts.release_assets import manifest_bytes


def inventory(pack, mods, cfg, lock, commit):
    with zipfile.ZipFile(pack) as bundle:
        index = json.loads(bundle.read("modrinth.index.json"))
        if index["versionId"] != cfg["version"]:
            raise ValueError("Inventory source does not match the assembled pack")
        origins = {row["filename"]: row for row in lock["mods"]}
        source = {row["file_name"]: row for row in cfg["manual_mods"] + cfg["external_mods"]}
        projects = {row["filename"]: project for project, row in cfg["modrinth_lock"].items()}
        rows = []
        for entry in sorted(index["files"], key=lambda item: item["path"]):
            filename = entry["path"].removeprefix("mods/")
            if filename != Path(filename).name or not filename.endswith(".jar") or entry["path"] != "mods/" + filename:
                raise ValueError("Invalid dependency path: " + entry["path"])
            data = (mods / filename).read_bytes()
            if len(data) != entry["fileSize"] or hashlib.sha512(data).hexdigest() != entry["hashes"]["sha512"]:
                raise ValueError("Dependency bytes differ from inventory manifest: " + filename)
            rows.append({**entry, "sha256": hashlib.sha256(data).hexdigest(),
                         "provider_project_id": projects.get(filename), "modrinth_lock": origins.get(filename),
                         "declared_source": source.get(filename),
                         "metadata": read_metadata(data, filename)})
        bundled = []
        for path in sorted(bundle.namelist()):
            if path.startswith("overrides/mods/") and path.endswith(".jar"):
                data = bundle.read(path)
                bundled.append({"path": path, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                                "sha512": hashlib.sha512(data).hexdigest(),
                                "metadata": read_metadata(data, Path(path).name)})
    return {"techquest": cfg["version"], "source_commit": commit, "java": 21,
            "platform": index["dependencies"], "downloaded_mods": rows, "bundled_first_party": bundled,
            "requested_mods": cfg["mods"], "excluded_mods": cfg["removed_mods"],
            "optional_local_mods": cfg["optional_local_mods"],
            "source_records_outside_pack": [row for name, row in source.items()
                                          if not any(item["path"] == "mods/" + name for item in rows)],
            "scope": "Pinned Minecraft client/server payload and declared NeoForge dependencies. Port and license review pending."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("pack", "mods", "lock", "output"):
        parser.add_argument("--" + flag, type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    data = inventory(args.pack, args.mods, json.loads((ROOT / "modlist.json").read_text(encoding="utf-8")),
                     json.loads(args.lock.read_text(encoding="utf-8")), args.commit)
    args.output.write_bytes(manifest_bytes(data))


if __name__ == "__main__":
    main()
