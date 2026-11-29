import json
import tempfile
import shutil
import unittest
from pathlib import Path
from scripts.dragonrise_acceptance import CHECKS, current_acceptance, validate_acceptance
from scripts.smoke_dragonrise_server import expected_recipes, validate_report, validate_recipe_exercise


class DragonRiseAcceptanceTests(unittest.TestCase):
    def test_expected_manifest_counts(self):
        recipes = expected_recipes()
        self.assertEqual(len(recipes), 196)
        self.assertEqual(recipes["techquest:dragonrise/item/generator_deployer"]["ingredients"]["superbwarfare:steel_block"], 4)

    def test_imported_original_historical_server_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(__file__).resolve().parents[1] / "compat/dragonrise_runtime_evidence"
            shutil.copyfile(source / "historical-46195690602.zip", Path(tmp) / "historical-46195690602.zip")
            result = current_acceptance(Path(tmp))
        self.assertTrue(result["server_decode_verified"])
        self.assertFalse(result["runtime_verified"])
        self.assertIsNone(result["obtainable_coverage_percent"])
        self.assertEqual(result["server_evidence_source"]["run_id"], 46195690602)

    def test_genuine_accepted_execution_and_owner_scope(self):
        source = Path(__file__).resolve().parents[1] / "compat/dragonrise_runtime_evidence"
        result = current_acceptance(source)
        self.assertTrue(result["server_decode_verified"])
        self.assertTrue(result["runtime_verified"])
        self.assertEqual(result["craft_execution_verified_count"], 196)
        self.assertEqual(result["obtainable_coverage_percent"], 100.0)
        self.assertEqual(result["owner_acceptance_checks"], 6)
        self.assertFalse(result["individual_survival_progression_verified"])
        self.assertFalse(result["distribution_authorized"])
        self.assertEqual(result["server_evidence_source"]["source_sha"], "55c0a4e9af607df2e11bac4791210579957bbfd7")
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            shutil.copyfile(source / "accepted-46257927345.zip", target / "accepted-46257927345.zip")
            shutil.copyfile(source / "owner-acceptance-03319.json", target / "owner-acceptance-03319.json")
            with (target / "owner-acceptance-03319.json").open("a") as stream:
                stream.write(" ")
            with self.assertRaisesRegex(ValueError, "owner evidence digest"):
                current_acceptance(target)

    def test_no_evidence_is_not_success(self):
        with tempfile.TemporaryDirectory() as directory:
            result = validate_acceptance(Path(directory) / "absent", {"r": {}}, "hash")
            self.assertFalse(result["runtime_verified"])
            self.assertIsNone(result["obtainable_coverage_percent"])

    def test_reject_mismatched_decode(self):
        expected = {"r": {"kind":"vehicle", "target":"dragonrise_reforge:refale",
                          "serializer":"superbwarfare:vehicle_assembling",
                          "count":1, "ingredients":{"minecraft:iron_ingot":2}}}
        report = {"dragonrise_present":True, "expected":1, "loaded":1, "errors":[],
                  "original_sbw_recipe_ids":["superbwarfare:original"],
                  "observations":{"r":{"item":"superbwarfare:container",
                    "serializer":"superbwarfare:vehicle_assembling",
                    "deployment_entity":"dragonrise_reforge:refale",
                    "count":1, "decoded_ingredients":{"minecraft:iron_ingot":1}}}}
        with self.assertRaisesRegex(ValueError, "ingredient"):
            validate_report(report, True, expected)

    def test_execution_requires_real_method_contract_and_negative_case(self):
        expected = {"r": {"serializer": "superbwarfare:vehicle_assembling", "count": 1,
                           "ingredients": {"minecraft:iron_ingot": 2}}}
        report = {"observations": {"r": {"item": "superbwarfare:container"}},
                  "recipe_exercise": {"r": {"method": "sbw_server_menu_survival",
                      "inputs_before": {"minecraft:iron_ingot": 2}, "inputs_after": {},
                      "output_item": "superbwarfare:container", "output_count": 1,
                      "output_components_match": True, "missing_input_rejected": True}}}
        self.assertEqual(validate_recipe_exercise(report, expected), 1)
        for field, bad in (("inputs_after", {"minecraft:iron_ingot": 1}),
                           ("missing_input_rejected", False),
                           ("output_components_match", False),
                           ("method", "decoder_only")):
            with self.subTest(field=field):
                altered = json.loads(json.dumps(report))
                altered["recipe_exercise"]["r"][field] = bad
                with self.assertRaises(ValueError):
                    validate_recipe_exercise(altered, expected)
        report["recipe_exercise"].clear()
        with self.assertRaises(ValueError):
            validate_recipe_exercise(report, expected)

    def test_synthetic_evidence_requires_all_phases_and_every_recipe(self):
        expected = {"r": {"kind":"item", "target":"dragonrise_reforge:test",
                          "serializer":"minecraft:crafting_shapeless", "count":1,
                          "ingredients":{"minecraft:iron_ingot":1}}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            def put(name, value):
                (path / name).write_text(json.dumps(value))
            (path / "recipe-fingerprint.txt").write_text("fixture")
            put("expected.json", expected)
            for phase, present in (("absent",False),("present_existing_world",True),("present_restart",True)):
                put(phase+".json",{"dragonrise_present":present,"expected":1,"loaded":int(present),
                   "errors":[],"original_sbw_recipe_ids":["superbwarfare:original"],
                   "observations":{"r":{"item":"dragonrise_reforge:test","serializer":"minecraft:crafting_shapeless",
                       "count":1,"decoded_ingredients":{"minecraft:iron_ingot":1}}} if present else {}})
            self.assertTrue(validate_acceptance(path, expected, "fixture")["server_decode_verified"])
            self.assertFalse(validate_acceptance(path, expected, "fixture")["runtime_verified"])
            evidence = {"result":"pass","evidence":"synthetic unit-test fixture only"}
            put("manual-acceptance.json",{"recipe_fingerprint":"fixture","review":evidence,
                "checks":{k:evidence for k in CHECKS},"obtainability":{}})
            self.assertFalse(validate_acceptance(path, expected, "fixture")["runtime_verified"])
            put("manual-acceptance.json",{"recipe_fingerprint":"fixture","review":evidence,
                "checks":{k:evidence for k in CHECKS},"obtainability":{"r":evidence}})
            self.assertTrue(validate_acceptance(path, expected, "fixture")["runtime_verified"])
            self.assertFalse(validate_acceptance(path, expected, "different")["runtime_verified"])
