"""Validate submitted, reviewable runtime evidence; never fabricate acceptance."""
import hashlib
import json
import tempfile
import zipfile
from pathlib import Path
from scripts.smoke_dragonrise_server import expected_recipes, recipe_fingerprint, validate_report, validate_recipe_exercise

CHECKS = {
    "client_with_dragonrise", "workstation_and_jei", "survival_each_tier",
    "vehicle_deployment", "ammunition_and_repair", "generator_fuel_and_retrieval",
    "multiplayer_synchronization", "existing_world", "optional_absence",
    "client_server_packaging", "windows_installer_update",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def evidence_ref(row):
    return (isinstance(row, dict) and row.get("result") == "pass"
            and isinstance(row.get("evidence"), str) and bool(row["evidence"].strip()))


def validate_acceptance(directory, expected, fingerprint):
    """All evidence must refer to the exact recipe bundle and be reviewed in PR."""
    if not directory.is_dir():
        return {"server_decode_verified": False, "runtime_verified": False,
                "obtainable_coverage_percent": None, "acceptance_blockers": ["No runtime evidence submitted"]}
    blockers = []
    server_ok = False
    try:
        if (directory / "recipe-fingerprint.txt").read_text().strip() != fingerprint:
            raise ValueError("Server recipe fingerprint mismatch")
        if read(directory / "expected.json") != expected:
            raise ValueError("Server expected recipe list mismatch")
        reports = {}
        for phase, present in (("absent", False), ("present_existing_world", True), ("present_restart", True)):
            reports[phase] = read(directory / (phase + ".json"))
            validate_report(reports[phase], present, expected)
        original = set(reports["absent"]["original_sbw_recipe_ids"])
        for phase in ("present_existing_world", "present_restart"):
            if not original <= set(reports[phase]["original_sbw_recipe_ids"]):
                raise ValueError("Original SBW recipe IDs disappeared")
        server_ok = True
    except (OSError, ValueError, KeyError, TypeError) as exc:
        blockers.append("Server decoding: " + str(exc))
    execution_count = None
    if server_ok and "recipe_exercise" in reports["present_restart"]:
        try:
            execution_count = validate_recipe_exercise(reports["present_restart"], expected)
        except (ValueError, KeyError, TypeError) as exc:
            blockers.append("Automated recipe execution: " + str(exc))
    proven = set()
    try:
        manual = read(directory / "manual-acceptance.json")
        if manual["recipe_fingerprint"] != fingerprint:
            raise ValueError("Manual evidence is stale")
        if not evidence_ref(manual["review"]):
            raise ValueError("Missing review evidence")
        if set(manual["checks"]) != CHECKS or not all(evidence_ref(v) for v in manual["checks"].values()):
            raise ValueError("Manual runtime checklist incomplete")
        rows = manual["obtainability"]
        if set(rows) != set(expected):
            raise ValueError("Obtainability entries do not match recipe inventory")
        proven = {rid for rid, row in rows.items() if evidence_ref(row)}
        if proven != set(expected):
            blockers.append("Some recipes have no positive obtainability evidence")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        blockers.append("Manual acceptance: " + str(exc))
    complete = server_ok and not blockers and proven == set(expected)
    return {"server_decode_verified": server_ok, "runtime_verified": complete,
            "obtainable_coverage_percent": 100.0 * len(proven) / len(expected) if server_ok and proven else None,
            "craft_execution_verified_count": execution_count,
            "craft_execution_coverage_percent": (100.0 * execution_count / len(expected)
                                                  if execution_count is not None else None),
            "acceptance_blockers": blockers}


HISTORICAL_ARCHIVE = "historical-46195690602.zip"
HISTORICAL_SHA256 = "c7b1fc88ff74246de0ab64403da778047e11f8f8f06df19d76a997ab6cfbe53d"


def current_acceptance(directory):
    directory = Path(directory)
    expected, fingerprint = expected_recipes(), recipe_fingerprint()
    historical = directory / HISTORICAL_ARCHIVE
    if historical.is_file() and not (directory / "expected.json").exists():
        if hashlib.sha256(historical.read_bytes()).hexdigest() != HISTORICAL_SHA256:
            raise ValueError("Historical DragonRise evidence digest mismatch")
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(historical) as archive:
            target = Path(tmp)
            for name in ("expected.json", "recipe-fingerprint.txt", "absent.json",
                         "present_existing_world.json", "present_restart.json"):
                (target / name).write_bytes(archive.read("dragonrise-runtime-reports/" + name))
            if (directory / "manual-acceptance.json").is_file():
                (target / "manual-acceptance.json").write_bytes((directory / "manual-acceptance.json").read_bytes())
            report = validate_acceptance(target, expected, fingerprint)
            report["server_evidence_source"] = {
                "run_id": 46195690602, "artifact_id": 15282774085,
                "source_sha": "54e3fec262daa4b1f836ed857f39b90588a69bbf",
                "archive_sha256": HISTORICAL_SHA256,
                "scope": "historical exact-recipe decoding; not current candidate runtime or obtainability"}
            return report
    return validate_acceptance(directory, expected, fingerprint)
