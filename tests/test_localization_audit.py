"""Unit tests for offline locale coverage without downloading or launching Minecraft."""
import importlib.util
import json
import tempfile
import unittest
from unittest import mock
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("l10n_audit", ROOT / "scripts" / "audit_localizations.py")
audit_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit_mod)


class LocalizationAuditTests(unittest.TestCase):
    def test_detects_untranslated_keys_and_respects_overlay_jar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with zipfile.ZipFile(root / "one.jar", "w") as z:
                z.writestr("assets/example/lang/en_us.json", json.dumps({
                    "item.example.test": "Test item",
                    "gui.example.ok": "Ready",
                }))
                z.writestr("assets/example/lang/ru_ru.json", json.dumps({
                    "gui.example.ok": "Готово",
                }, ensure_ascii=False))
            report = audit_mod.audit(root)
            self.assertEqual(report["jar_count"], 1)
            self.assertEqual(report["total_missing_keys"], 1)
            self.assertEqual(report["namespaces"]["example"]["missing_keys"], ["item.example.test"])
            with zipfile.ZipFile(root / "two.jar", "w") as z:
                z.writestr("assets/example/lang/ru_ru.json", json.dumps({
                    "item.example.test": "Тестовый предмет",
                }, ensure_ascii=False))
            report = audit_mod.audit(root)
            self.assertEqual(report["total_missing_keys"], 0)
            self.assertEqual(report["namespaces"]["example"]["russian_keys"], 2)

    def test_corrupt_locale_is_reported_not_silently_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with zipfile.ZipFile(root / "bad.jar", "w") as z:
                z.writestr("assets/example/lang/en_us.json", '{"x":"One"}')
                z.writestr("assets/example/lang/ru_ru.json", '{"x":')
            report = audit_mod.audit(root)
            self.assertEqual(report["warning_count"], 1)
            self.assertEqual(report["namespaces"]["example"]["missing_count"], 1)

    def test_reports_placeholder_mismatch_without_claiming_missing_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with zipfile.ZipFile(root / "format.jar", "w") as z:
                z.writestr("assets/example/lang/en_us.json", json.dumps({
                    "message.example.count": "Found %1$d blocks in %2$s",
                    "message.example.safe": "Progress 100%%: %s",
                }))
                z.writestr("assets/example/lang/ru_ru.json", json.dumps({
                    "message.example.count": "Найдено %1$d блоков",
                    "message.example.safe": "Прогресс 100%%: %s",
                }, ensure_ascii=False))
            report = audit_mod.audit(root)
            self.assertEqual(report["total_missing_keys"], 0)
            self.assertEqual(report["total_placeholder_mismatches"], 1)
            self.assertEqual(report["namespaces"]["example"]["placeholder_mismatch_count"], 1)
            self.assertIn("message.example.count",
                          report["namespaces"]["example"]["placeholder_mismatches"])

    def test_formatter_argument_order_and_explicit_indices(self):
        signature = audit_mod.placeholder_signature
        self.assertEqual(signature("Name %s, count %d"),
                         signature("Количество %2$d, название %1$s"))
        self.assertNotEqual(signature("Name %s, count %d"),
                            signature("Количество %d, название %s"))
        self.assertEqual(signature("Progress 100%%: %s"),
                         signature("Прогресс 100%%: %s"))
        self.assertEqual(signature("Repeated %1$s, %<s"),
                         signature("Повтор %1$s, %1$s"))

    def test_prose_percentages_are_not_java_printf_arguments(self):
        signature = audit_mod.placeholder_signature
        self.assertEqual(signature("Increases damage by 25% of its base value"), [])
        self.assertEqual(signature("100% chance of victory"), [])
        self.assertEqual(signature("25% protection and 5% increased healing"), [])
        self.assertEqual(signature("Chance: %1$s%% / Damage: %2$d"), [(1, "s"), (2, "d")])
        self.assertEqual(signature("Value: %s"), [(1, "s")])


    def test_require_complete_exits_on_missing_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with zipfile.ZipFile(root / "incomplete.jar", "w") as jar:
                jar.writestr("assets/example/lang/en_us.json", '{"missing": "Not translated"}')
            argv = ["audit_localizations.py", "--mods", str(root),
                    "--output", str(root / "report.json"), "--require-complete"]
            with mock.patch("sys.argv", argv):
                with self.assertRaises(SystemExit) as ctx:
                    audit_mod.main()
            self.assertEqual(ctx.exception.code, 1)
            self.assertEqual(json.loads((root / "report.json").read_text())["total_missing_keys"], 1)

    def test_require_complete_allows_upstream_warning_but_preserves_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with zipfile.ZipFile(root / "warning.jar", "w") as jar:
                jar.writestr("assets/example/lang/en_us.json", '{"done": "Done"}')
                jar.writestr("assets/example/lang/ru_ru.json", '{"done": "Готово"}')
                jar.writestr("assets/broken/lang/ru_ru.json", '{"broken":')
            argv = ["audit_localizations.py", "--mods", str(root),
                    "--output", str(root / "report.json"), "--require-complete"]
            with mock.patch("sys.argv", argv):
                audit_mod.main()
            report = json.loads((root / "report.json").read_text())
            self.assertEqual(report["total_missing_keys"], 0)
            self.assertEqual(report["warning_count"], 1)

    def test_strict_modes_fail_on_formatter_mismatch_even_with_complete_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with zipfile.ZipFile(root / "format.jar", "w") as jar:
                jar.writestr("assets/example/lang/en_us.json", '{"key": "%1$d %2$s"}')
                jar.writestr("assets/example/lang/ru_ru.json", '{"key": "%1$s %2$d"}')
            for mode in ("--strict", "--require-complete"):
                with self.subTest(mode=mode):
                    argv = ["audit_localizations.py", "--mods", str(root),
                            "--output", str(root / "report.json"), mode]
                    with mock.patch("sys.argv", argv):
                        with self.assertRaises(SystemExit) as ctx:
                            audit_mod.main()
                    self.assertEqual(ctx.exception.code, 1)
                    report = json.loads((root / "report.json").read_text())
                    self.assertEqual(report["total_missing_keys"], 0)
                    self.assertEqual(report["total_placeholder_mismatches"], 1)

    def test_mixed_locale_values_keep_valid_strings_and_report_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with zipfile.ZipFile(root / "mixed.jar", "w") as jar:
                jar.writestr("assets/example/lang/en_us.json", '{"good":"Good","_comment":42,"bad":{"nested":1}}')
                jar.writestr("assets/example/lang/ru_ru.json", '{"good":"Хорошо"}')
            report = audit_mod.audit(root)
            self.assertEqual(report["total_english_keys"], 1)
            self.assertEqual(report["total_missing_keys"], 0)
            self.assertEqual(report["warning_count"], 1)
            self.assertIn("bad", report["warnings"][0])

    def test_first_party_locale_priority_is_not_filename_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with zipfile.ZipFile(root / "waystones-fixture.jar", "w") as jar:
                jar.writestr("assets/waystones/lang/en_us.json", '{"edit":"Edit %s"}')
                jar.writestr("assets/waystones/lang/ru_ru.json", '{"edit":"Настройки"}')
            with zipfile.ZipFile(root / "techquest-compat-1.0.0.jar", "w") as jar:
                jar.writestr("assets/waystones/lang/ru_ru.json", '{"edit":"Настройки %s"}')
            report = audit_mod.audit(root)
            self.assertEqual(report["total_placeholder_mismatches"], 0)

    def test_owo_rich_components_preserve_indices_and_styles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            en = [{"text":"Model: ","color":"yellow"},{"index":0,"color":"gray"}]
            ru = [{"text":"Модель: ","color":"yellow"},{"index":0,"color":"gray"}]
            def write(russian):
                with zipfile.ZipFile(root / "owo.jar", "w") as jar:
                    jar.writestr("assets/owo/lang/en_us.json", json.dumps({"k":en}))
                    jar.writestr("assets/owo/lang/ru_ru.json", json.dumps({"k":russian}))
            write(ru)
            result = audit_mod.audit(root)
            self.assertEqual(result["total_english_keys"], 1)
            self.assertEqual(result["total_missing_keys"], 0)
            self.assertEqual(result["total_placeholder_mismatches"], 0)
            self.assertEqual(result["warning_count"], 0)
            ru[1]["index"] = 1
            write(ru)
            self.assertEqual(audit_mod.audit(root)["total_placeholder_mismatches"], 1)
            write({"unknown": True})
            result = audit_mod.audit(root)
            self.assertEqual(result["total_missing_keys"], 1)
            self.assertEqual(result["warning_count"], 1)

    def test_detects_cjk_only_keys_and_visible_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            legacy = {"old": "旧"}
            exceptions = root / "exceptions.json"
            exceptions.write_text(json.dumps({"legacy_groups": [
                {"namespace": "example", "locale": "lzh", "count": 1,
                 "sha256": audit_mod.stable_digest(legacy), "reason": "Old key"},
            ]}))
            with zipfile.ZipFile(root / "mod.jar", "w") as jar:
                jar.writestr("assets/example/lang/en_us.json", '{"credit":"Translated by 王"}')
                jar.writestr("assets/example/lang/ru_ru.json", '{"credit":"Перевёл 王"}')
                jar.writestr("assets/example/lang/lzh.json", json.dumps(legacy))
                jar.writestr("assets/example/lang/zh_cn.json", '{"current":"新"}')
                jar.writestr("assets/example/patchouli_books/book/en_us/entries/1.json", '{"text":"请翻译"}')
                jar.writestr("assets/example/patchouli_books/book/zh_cn/entries/1.json", '{"text":"原文"}')
            report = audit_mod.audit(root, exceptions)
            self.assertEqual(report["chinese_missing_english_count"], 1)
            self.assertEqual(report["chinese_missing_russian_count"], 1)
            self.assertEqual(report["han_value_count"], 2)
            self.assertEqual(report["han_resource_count"], 1)
            self.assertEqual(report["reviewed_cjk_exceptions"][0]["count"], 1)
            self.assertFalse(audit_mod.has_han("[[@原名|Display label]]"))
            self.assertTrue(audit_mod.has_han("[[@original|原名]]"))

    def test_promaid_overlay_preserves_formats_from_the_pinned_literal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = "§a已完成 %1$s"
            key = audit_mod.promaid_literal_key(source)
            literals = root / "literals.json"
            literals.write_text(json.dumps({key.removeprefix(audit_mod.PROMAID_KEY_PREFIX): source}))
            with zipfile.ZipFile(root / "promaid.jar", "w") as jar:
                jar.writestr(audit_mod.PROMAID_DICTIONARY, json.dumps({source: source}))
            with zipfile.ZipFile(root / "techquest-compat-1.0.0.jar", "w") as jar:
                jar.writestr("assets/techquest_compat/lang/en_us.json", json.dumps({key: "§aDone %1$s"}))
                jar.writestr("assets/techquest_compat/lang/ru_ru.json", json.dumps({key: "§cГотово %1$s"}))
            report = audit_mod.audit(root, promaid_literals_path=literals)
            self.assertEqual(report["promaid_dictionary_keys"], 1)
            self.assertEqual(report["promaid_reviewed_literals"], 1)
            self.assertEqual(report["han_resource_count"], 0)
            self.assertEqual(report["promaid_literal_format_or_coverage_problems"], {key: ["ru_ru"]})

    def test_empty_directory_must_not_look_like_full_translation(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "No JARs"):
                audit_mod.audit(tmp)


if __name__ == "__main__":
    unittest.main()
