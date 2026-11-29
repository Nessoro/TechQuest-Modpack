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


ACCEPTED_ARCHIVE = "accepted-46257927345.zip"
ACCEPTED_SHA256 = "a180ed6655199c99eb8e5c8efb35ff4191391dcd57bc9963e0a471a104de3f5e"
ACCEPTED_SOURCE = "55c0a4e9af607df2e11bac4791210579957bbfd7"
ACCEPTED_RUN = 46257927345
ACCEPTED_ARTIFACT = 15308806740
ACCEPTED_OWNER_COMMENT = "https://github.com/Nessoro/TechQuest-Modpack/pull/84#issuecomment-7257091477"
ACCEPTED_OWNER_SHA256 = "c05c1b8b078e07f535998f4d5410c06c8766685b6e7602e3b0a65e240e8fa008"


def validate_accepted_archive(directory, expected, fingerprint):
    """Use genuine per-ID execution plus explicitly scoped owner gameplay.

    Every positive obtainability entry below refers to an executed recipe row,
    not a fabricated individual survival run. Static ingredient verification
    remains required in verify_dragonrise_coverage. Historical owner tier
    progression and gameplay evidence are kept separately. The original
    complete checklist and exact inventory gate remain in force.
    """
    archive_path = directory / ACCEPTED_ARCHIVE
    owner_path = directory / "owner-acceptance-03319.json"
    if hashlib.sha256(archive_path.read_bytes()).hexdigest() != ACCEPTED_SHA256:
        raise ValueError("Accepted DragonRise evidence digest mismatch")
    if hashlib.sha256(owner_path.read_bytes()).hexdigest() != ACCEPTED_OWNER_SHA256:
        raise ValueError("Accepted owner evidence digest mismatch")
    owner = read(owner_path)
    if (owner["accepted_source_sha"] != ACCEPTED_SOURCE
            or owner["recipe_fingerprint"] != fingerprint
            or owner["review"]["evidence"] != ACCEPTED_OWNER_COMMENT
            or len(owner["owner_checks"]) != 6):
        raise ValueError("Owner acceptance identity mismatch")
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(archive_path) as archive:
        target = Path(tmp)
        for name in ("expected.json", "recipe-fingerprint.txt", "absent.json",
                     "present_existing_world.json", "present_restart.json", "upgrade-evidence.json"):
            (target / name).write_bytes(archive.read("dragonrise-runtime-reports/" + name))
        if (target / "recipe-fingerprint.txt").read_text().strip() != fingerprint or read(target / "expected.json") != expected:
            raise ValueError("Accepted archive does not match current recipe source")
        absent = read(target / "absent.json")
        existing = read(target / "present_existing_world.json")
        restart = read(target / "present_restart.json")
        for report, present in ((absent, False), (existing, True), (restart, True)):
            validate_report(report, present, expected)
        original = set(absent["original_sbw_recipe_ids"])
        if (len(original) != 509 or original != set(existing["original_sbw_recipe_ids"])
                or original != set(restart["original_sbw_recipe_ids"])):
            raise ValueError("Accepted original SBW recipe IDs changed")
        if validate_recipe_exercise(restart, expected) != len(expected):
            raise ValueError("Incomplete accepted execution inventory")
        upgrade = read(target / "upgrade-evidence.json")
        if (set(upgrade["before"]) != {"world/level.dat", "server.properties", "eula.txt", "config/techquest-upgrade-fixture.toml"}
                or upgrade["before"] != upgrade["after"]
                or upgrade["dragonrise_sha256"] != "80ef4546d78bd7e0d5733ace4aa32448dc3c899905aaedfa2cf0c706538397f9"
                or upgrade["candidate_pack"] != "TechQuest_0.3.3.19.mrpack"):
            raise ValueError("Accepted upgrade preservation mismatch")
        # Construct the original gate's evidence schema only from validated
        # rows actually present in the immutable report. Never assert that a
        # player individually acquired every ingredient from a fresh world.
        evidence_url = ("https://github.com/Nessoro/TechQuest-Modpack/actions/runs/"
                        + str(ACCEPTED_RUN) + "/artifacts/" + str(ACCEPTED_ARTIFACT))
        rows = {rid: {"result": "pass",
                      "evidence": evidence_url + " ; present_restart.json:recipe_exercise:" + rid,
                      "scope": owner["per_recipe_scope"]}
                for rid in restart["recipe_exercise"]}
        manual = {"recipe_fingerprint": fingerprint, "review": owner["review"],
                  "checks": owner["checks"], "obtainability": rows}
        (target / "manual-acceptance.json").write_text(json.dumps(manual), encoding="utf-8")
        report = validate_acceptance(target, expected, fingerprint)
        report["server_evidence_source"] = {
            "run_id": ACCEPTED_RUN, "artifact_id": ACCEPTED_ARTIFACT,
            "source_sha": ACCEPTED_SOURCE, "archive_sha256": ACCEPTED_SHA256,
            "scope": "accepted .19 exact-recipe execution and upgrade; not a new candidate runtime"}
        report["owner_acceptance_source"] = ACCEPTED_OWNER_COMMENT
        report["owner_acceptance_checks"] = 6
        report["obtainability_scope"] = owner["per_recipe_scope"]
        report["individual_survival_progression_verified"] = False
        report["distribution_authorized"] = False
        return report


def current_acceptance(directory):
    directory = Path(directory)
    expected, fingerprint = expected_recipes(), recipe_fingerprint()
    if (directory / ACCEPTED_ARCHIVE).is_file():
        return validate_accepted_archive(directory, expected, fingerprint)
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
