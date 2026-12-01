#!/usr/bin/env python3
"""Opt-in disposable server test, launched only after explicit EULA acceptance."""
import argparse
from collections import Counter
import hashlib
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "compat/dragonrise_inventory.json"
PREFIX = ROOT / "compat/techquest-compat/data/techquest/recipe"
JAR = "dragonrise_reforge-1.5.1-release.jar"


def expected_recipes():
    inv = json.loads(INVENTORY.read_text(encoding="utf-8"))
    rows = {}
    for row in inv["entries"]:
        rid = row.get("recipe_id")
        if not rid:
            continue
        recipe = json.loads((PREFIX / (rid.split(":", 1)[1] + ".json")).read_text(encoding="utf-8"))
        if "inputs" in recipe:
            ingredients = Counter()
            for value in recipe["inputs"]:
                match = re.fullmatch(r"(?:(\d+) )?([a-z0-9_.-]+:[a-z0-9_./-]+)", value)
                if match is None:
                    raise ValueError("Invalid assembly ingredient: " + value)
                ingredients[match[2]] += int(match[1] or 1)
        elif "key" in recipe:
            ingredients = Counter(recipe["key"][symbol]["item"] for line in recipe["pattern"] for symbol in line if symbol != " ")
        else:
            ingredients = Counter(v["item"] for v in recipe["ingredients"])
        if rid in rows:
            raise ValueError("Duplicate recipe: " + rid)
        rows[rid] = {"kind": row["kind"], "target": row["registry_id"], "serializer": recipe["type"], "ingredients": dict(sorted(ingredients.items())), "count": recipe["result"].get("count", 1)}
    if not rows:
        raise ValueError("Empty recipe inventory")
    return rows


def recipe_fingerprint():
    digest = hashlib.sha256()
    for path in [INVENTORY, *sorted((PREFIX / "dragonrise").rglob("*.json"))]:
        digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def validate_report(report, present, expected):
    if report["dragonrise_present"] != present or report["expected"] != len(expected):
        raise ValueError("Unexpected observer configuration")
    if report["errors"]:
        raise ValueError("Observer errors: " + str(report["errors"]))
    if report["loaded"] != (len(expected) if present else 0):
        raise ValueError("Incorrect loaded count")
    if set(report["observations"]) != (set(expected) if present else set()):
        raise ValueError("Observed recipe IDs differ from inventory")
    for rid, observed in report["observations"].items():
        wanted = expected[rid]
        if observed["serializer"] != wanted["serializer"] or observed["count"] != wanted["count"]:
            raise ValueError("Decoded output contract mismatch: " + rid)
        if observed["decoded_ingredients"] != wanted["ingredients"]:
            raise ValueError("Decoded ingredient quantities mismatch: " + rid)
        if wanted["kind"] == "vehicle":
            if observed["item"] not in ("superbwarfare:container", "superbwarfare:small_container") or observed.get("deployment_entity") != wanted["target"]:
                raise ValueError("Decoded deployment mismatch: " + rid)
        elif observed["item"] != wanted["target"]:
            raise ValueError("Decoded item mismatch: " + rid)
    if not report["original_sbw_recipe_ids"]:
        raise ValueError("Missing original SBW recipes")


def validate_recipe_exercise(report, expected):
    """Validate actual executed recipe contracts, not survival progression."""
    exercises = report.get("recipe_exercise")
    if not isinstance(exercises, dict) or set(exercises) != set(expected):
        raise ValueError("Executed recipe IDs differ from inventory")
    for rid, row in exercises.items():
        wanted = expected[rid]
        is_sbw = wanted["serializer"] == "superbwarfare:vehicle_assembling"
        method = "sbw_server_menu_survival" if is_sbw else "vanilla_recipe_matches_assemble"
        observed = report["observations"][rid]
        if (row.get("method") != method or row.get("inputs_before") != wanted["ingredients"]
                or row.get("output_item") != observed["item"] or row.get("output_count") != wanted["count"]
                or row.get("output_components_match") is not True or row.get("missing_input_rejected") is not True):
            raise ValueError("Executed recipe contract mismatch: " + rid)
        if is_sbw and row.get("inputs_after") != {}:
            raise ValueError("SBW input consumption mismatch: " + rid)
    return len(exercises)


def boot(server, reports, label, present, expected, exercise=False):
    dest = reports / (label + ".json")
    log = reports / (label + ".log")
    dest.unlink(missing_ok=True)
    with log.open("w", encoding="utf-8") as stream:
        process = subprocess.Popen(["bash", "run.sh", "nogui"], cwd=server,
            stdin=subprocess.PIPE, stdout=stream, stderr=subprocess.STDOUT, text=True)
        try:
            deadline = time.monotonic() + 600
            while time.monotonic() < deadline:
                if dest.exists():
                    try:
                        report = json.loads(dest.read_text(encoding="utf-8"))
                    except json.JSONDecodeError:
                        time.sleep(1)
                        continue
                    validate_report(report, present, expected)
                    if exercise:
                        validate_recipe_exercise(report, expected)
                    break
                if process.poll() is not None:
                    raise RuntimeError("Server exited before observer: " + label)
                time.sleep(2)
            else:
                raise TimeoutError("Server observer timed out: " + label)
        finally:
            if process.poll() is None:
                try:
                    process.stdin.write("stop\n")
                    process.stdin.flush()
                    process.wait(timeout=120)
                except (OSError, subprocess.TimeoutExpired):
                    process.kill()
                    process.wait(timeout=30)
    if process.returncode != 0:
        raise RuntimeError("Server did not stop cleanly: " + label)
    if re.search(r"(?:Parsing error loading recipe|Couldn't parse recipe).*techquest:dragonrise/", log.read_text(encoding="utf-8", errors="replace")):
        raise RuntimeError("DragonRise recipe decoding errors: " + label)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--dragonrise", type=Path, required=True)
    parser.add_argument("--reports", type=Path, required=True)
    scenario = parser.add_mutually_exclusive_group()
    scenario.add_argument("--upgrade-pack", type=Path, help="Successor pack for disposable real upgrade before restart")
    scenario.add_argument("--clean-installed", action="store_true", help="Verify original from automatic fresh installation")
    parser.add_argument("--exercise-recipes", action="store_true", help="Execute actual recipe paths after upgrade/restart")
    parser.add_argument("--accept-minecraft-eula", action="store_true", required=True)
    args = parser.parse_args()
    server, reports = args.server.resolve(), args.reports.resolve()
    reports.mkdir(parents=True, exist_ok=True)
    expected = expected_recipes()
    expected_path = reports / "expected.json"
    expected_path.write_text(json.dumps(expected, indent=2), encoding="utf-8")
    (reports / "recipe-fingerprint.txt").write_text(recipe_fingerprint() + "\n", encoding="utf-8")
    inv = json.loads(INVENTORY.read_text(encoding="utf-8"))
    if args.dragonrise.name != JAR or hashlib.sha256(args.dragonrise.read_bytes()).hexdigest() != inv["source"]["dragonrise_sha256"]:
        raise ValueError("DragonRise differs from audited original")
    installed = server / "mods" / JAR
    if installed.exists() != args.clean_installed or (server / "world").exists():
        raise ValueError("Unexpected DragonRise or world state in disposable server")
    if args.clean_installed and hashlib.sha256(installed.read_bytes()).hexdigest() != inv["source"]["dragonrise_sha256"]:
        raise ValueError("Clean server did not install the verified DragonRise automatically")
    (server / "eula.txt").write_text("eula=true\n", encoding="utf-8")
    jvm = server / "user_jvm_args.txt"
    original = jvm.read_text(encoding="utf-8")
    results = {}
    phases = (("present_clean", True), ("present_restart", True)) if args.clean_installed else (
        ("absent", False), ("present_existing_world", True), ("present_restart", True))
    for label, present in phases:
        if label == "present_restart" and args.upgrade_pack is not None:
            import sys
            import zipfile
            sys.path.insert(0, str(ROOT))
            from scripts.install_server import install_pack
            from scripts.optional_mod_retention import DRAGONRISE_SHA256
            paths = [server / "world/level.dat", server / "server.properties", server / "eula.txt"]
            custom = server / "config/techquest-upgrade-fixture.toml"
            custom.write_text("personal = true\n")
            paths.append(custom)
            before = {str(p.relative_to(server)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
            observer = []
            for p in (server / "mods").glob("*.jar"):
                with zipfile.ZipFile(p) as z:
                    try:
                        if b'modId="techquest_dragonrise_probe"' in z.read("META-INF/neoforge.mods.toml"):
                            observer.append(p)
                    except KeyError:
                        pass
            if len(observer) != 1:
                raise ValueError("Expected one test observer")
            observer_path = observer[0]
            observer_bytes = observer_path.read_bytes()
            install_pack(args.upgrade_pack.resolve(), server, skip_neoforge=True)
            after = {str(p.relative_to(server)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
            if before != after:
                raise ValueError("Server upgrade modified protected world/settings")
            if hashlib.sha256((server / "mods" / JAR).read_bytes()).hexdigest() != DRAGONRISE_SHA256:
                raise ValueError("Server upgrade lost or modified DragonRise")
            (server / "mods" / observer_path.name).write_bytes(observer_bytes)
            (reports / "upgrade-evidence.json").write_text(json.dumps({
                "before": before, "after": after, "dragonrise_sha256": DRAGONRISE_SHA256,
                "candidate_pack": args.upgrade_pack.name,
                "candidate_pack_sha256": hashlib.sha256(args.upgrade_pack.read_bytes()).hexdigest()}, indent=2))
        if present and not (server / "mods" / JAR).exists():
            shutil.copyfile(args.dragonrise, server / "mods" / JAR)
        jvm.write_text(original + "\n-Xms2G\n-Xmx5G\n"
            + "-Dtechquest.dragonrise.expected=" + str(expected_path) + "\n"
            + "-Dtechquest.dragonrise.report=" + str(reports / (label + ".json")) + "\n"
            + "-Dtechquest.dragonrise.present=" + str(present).lower() + "\n"
            + "-Dtechquest.dragonrise.exercise=" + str(args.exercise_recipes and label == "present_restart").lower() + "\n", encoding="utf-8")
        results[label] = boot(server, reports, label, present, expected,
                              exercise=args.exercise_recipes and label == "present_restart")
    first, *later = results
    before = set(results[first]["original_sbw_recipe_ids"])
    for label in later:
        if not before <= set(results[label]["original_sbw_recipe_ids"]):
            raise ValueError("Original SBW recipes disappeared: " + label)
    if args.exercise_recipes:
        count = validate_recipe_exercise(results["present_restart"], expected)
        print(f"Executed {count}/{len(expected)} real recipe paths with supplied inputs; survival progression, deployment and JEI remain separate.")
    print("All real server recipe loading phases passed.")


if __name__ == "__main__":
    main()
