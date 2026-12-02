#!/usr/bin/env python3
"""Classify the audited Minecraft payloads for feature-level Horizon planning."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


LIBRARY_IDS = set("""
apothic_attributes architectury athena balm bookshelf cerbons_api cloth_config
edivadlib fragmentum ftblibrary geckolib guideme irons_lib lionfishapi lithostitched
mafglib malilib owo placebo playeranimator prickle ranged_weapon_api searchables
sophisticatedcore spell_power supermartijn642configlib supermartijn642corelib yungsapi
""".split())
LIBRARY_ARCHIVES = {"kotlinforforge-5.12.0-all.jar", "mezz_config-1.21.1-neoforge-0.6.11-standalone.jar"}


def manifest_delta(previous, current):
    older, newer = previous["modrinth_lock"], current["modrinth_lock"]

    def pin(project, record):
        return {"project": project, **{k: record[k] for k in ("title", "filename", "version", "version_id", "sha512", "environment")}}

    older_direct = {row["project"] for row in previous["mods"]}
    newer_direct = {row["project"] for row in current["mods"]}
    local_sections = ("manual_mods", "external_mods", "optional_local_mods", "removed_mods")
    return {
        "previous": previous["version"],
        "previous_lock_count": len(older),
        "current_lock_count": len(newer),
        "added_pins": [pin(k, newer[k]) for k in sorted(newer.keys() - older.keys())],
        "removed_pins": [pin(k, older[k]) for k in sorted(older.keys() - newer.keys())],
        "changed_pins": [{"before": pin(k, older[k]), "after": pin(k, newer[k])}
                         for k in sorted(older.keys() & newer.keys()) if pin(k, older[k]) != pin(k, newer[k])],
        "added_direct_requests": sorted(newer_direct - older_direct),
        "removed_direct_requests": sorted(older_direct - newer_direct),
        "changed_local_sections": {key: {"before": [row for row in previous.get(key, []) if row not in current.get(key, [])],
                                          "after": [row for row in current.get(key, []) if row not in previous.get(key, [])]}
                                   for key in local_sections if previous.get(key, []) != current.get(key, [])},
    }


def classify(document, sha256, source, previous, pin):
    if (document["source_commit"], document["techquest"]) != (pin["main_commit"], source["version"]):
        raise ValueError("Audit and accepted source identity differ")
    if document["platform"] != {"minecraft": source["minecraft"], "neoforge": source["loader_version"]}:
        raise ValueError("Audit and accepted platform differ")
    downloaded = {row["path"]: row for row in document["downloaded_mods"]}
    bundled = {row["path"]: row for row in document["bundled_first_party"]}
    archives, embedded = {}, {}
    archive_counts = Counter()
    for row in document["archive_metadata"]:
        path = row["origin"]
        if path in archives and archives[path] != row:
            raise ValueError(f"Conflicting metadata for archive path: {path}")
        archives[path] = row
        archive_counts[path] += 1
        for item in row["jar_in_jar"]:
            child = path + "!/" + item["path"]
            embedded.setdefault(child, []).append(item)
    roots = downloaded | bundled
    if set(archives) != (roots.keys() | embedded.keys()) or roots.keys() & embedded.keys():
        raise ValueError("Archive paths do not match assembled roots and nested declarations")
    if len(document["archive_metadata"]) != document["archive_counts"]["archives"]:
        raise ValueError("Unexpected archive record count")
    if sum(map(len, embedded.values())) != document["archive_counts"]["nested_declarations"]:
        raise ValueError("Unexpected nested declaration count")
    rows = []
    for path, meta in sorted(archives.items()):
        mod_ids = [entry["modId"] for entry in meta["mod_metadata"]]
        record = {"path": path, "mod_ids": mod_ids, "declared_license": meta["declared_license"]}
        if path in embedded:
            parent = path.rsplit("!/", 1)[0]
            declarations = embedded[path]
            if len(declarations) != archive_counts[path] or len({d["sha512"] for d in declarations}) != 1:
                raise ValueError(f"Conflicting declarations for nested archive: {path}")
            for declaration in declarations:
                rows.append(dict(record, kind="nested_dependency", parent=parent, sha512=declaration["sha512"],
                                 maven=declaration["identifier"], version=declaration["version"],
                                 role="embedded_mod" if mod_ids else "library_or_loader_payload"))
            continue
        if path in bundled:
            record.update(kind="first_party", sha512=bundled[path]["sha512"])
        else:
            row = downloaded[path]
            if mod_ids:
                kind = "library" if set(mod_ids) <= LIBRARY_IDS else "mod"
            elif Path(path).name in LIBRARY_ARCHIVES:
                kind = "library"
            else:
                raise ValueError(f"Unclassified root without NeoForge mod metadata: {path}")
            record.update(kind=kind, environment=row["env"], sha512=row["hashes"]["sha512"])
        rows.append(record)
    return {
        "schema": 1, "source_commit": document["source_commit"], "techquest": source["version"],
        "audit_inventory_sha256": sha256, "platform": document["platform"],
        "counts": dict(sorted(Counter(row["kind"] for row in rows).items())), "unique_archive_paths": len(archives),
        "archives": rows, "manifest_delta": manifest_delta(previous, source),
        "pending_dragonrise": document["blocked_successor_dependency"],
        "scope": "Physical archive roles and manifest delta. Gameplay and native readiness are tracked per feature.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, required=True, help="exact PR #82 dependency inventory")
    parser.add_argument("--previous", type=Path, required=True, help="previous frozen Horizon migration manifest")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    base = Path(__file__).resolve().parents[1] / "source"
    data = args.audit.read_bytes()
    result = classify(json.loads(data), hashlib.sha256(data).hexdigest(),
                      json.loads((base / "current-main.json").read_bytes()),
                      json.loads(args.previous.read_bytes()), json.loads((base / "current-main-ref.json").read_bytes()))
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
