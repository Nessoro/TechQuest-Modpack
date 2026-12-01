"""Check the packed Promaid templates and their actual Java interpolation."""
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
import zipfile

import build_pack
from scripts.audit_localizations import COLOR_CODES, placeholder_signature

ROOT = Path(__file__).resolve().parents[1]
ASSET = "techquest/compat/promaid-templates.tsv"
PREFIX = "techquest_compat.promaid.template."

HARNESS = """
package techquest.compat.localization;

import java.util.Set;
import net.minecraft.locale.Language;

public class TemplateHarness {
    public static void main(String[] args) {
        for (int index = 0; index < args.length; index += 5) {
            String expectedKey = args[index];
            String format = args[index + 1];
            String sample = args[index + 2];
            var language = new Language() {
                @Override
                public String getOrDefault(String key, String fallback) {
                    return expectedKey.equals(key) ? format : fallback;
                }
            };
            String actual = PromaidDisplayTemplates.translate(sample, Set.of(args[index + 3]), language);
            if (!args[index + 4].equals(actual)) throw new AssertionError(expectedKey + ": " + actual);
            String chat = PromaidDisplayTemplates.translate(sample, Set.of("other.PlayerChat"), language);
            if (chat != null) throw new AssertionError("Player message changed: " + chat);
        }
    }
}
"""


class PromaidDisplayTemplateTests(unittest.TestCase):
    def test_packed_translations_preserve_every_argument_and_color(self):
        with zipfile.ZipFile(io.BytesIO(build_pack.compatibility_jar())) as archive:
            rows = archive.read(ASSET).decode().splitlines()
            for locale in ("en_us", "ru_ru"):
                translations = json.loads(archive.read(f"assets/techquest_compat/lang/{locale}.json"))
                expected = set()
                for row in rows[1:]:
                    key, screens, source, argument_types = row.split("\t")
                    argument_types = "" if argument_types == "-" else argument_types
                    self.assertTrue(all(name.startswith("com.maidsmart.") for name in screens.split(",")))
                    self.assertEqual(len(argument_types), source.count("{}"))
                    self.assertRegex(argument_types, "^[nds]*$")
                    text = translations[PREFIX + key]
                    self.assertEqual(placeholder_signature(text),
                                     [(index, "s") for index in range(1, len(argument_types) + 1)])
                    self.assertEqual(COLOR_CODES.findall(text), COLOR_CODES.findall(source))
                    self.assertNotIn(PREFIX + key, expected)
                    expected.add(PREFIX + key)
                self.assertEqual(expected, {key for key in translations if key.startswith(PREFIX)})

    def test_java_interpolation_preserves_arguments_and_ignores_chat(self):
        jar = build_pack.compatibility_jar()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            harness = out / "TemplateHarness.java"
            harness.write_text(HARNESS, encoding="utf-8")
            stub = ROOT / "compat/locale-stubs/net/minecraft/locale/Language.java"
            with zipfile.ZipFile(io.BytesIO(jar)) as archive:
                archive.extract(ASSET, out)
                rows = archive.read(ASSET).decode().splitlines()[1:]
                cases = []
                for locale in ("en_us", "ru_ru"):
                    translations = json.loads(archive.read(f"assets/techquest_compat/lang/{locale}.json"))
                    for row in rows:
                        key, screens, source, argument_types = row.split("\t")
                        argument_types = "" if argument_types == "-" else argument_types
                        args = [{"n": str(index + 12), "d": "0.5", "s": "家%1$s"}[kind]
                                for index, kind in enumerate(argument_types)]
                        sample = source.replace("{}", "%s") % tuple(args)
                        text = translations[PREFIX + key]
                        expected = re.sub(r"%(\d+)\$s", lambda match: args[int(match[1]) - 1], text)
                        cases.extend((PREFIX + key, text, sample, screens.split(",")[0], expected))
                for name in ("PromaidDisplayTemplate", "PromaidDisplayTemplates"):
                    archive.extract(f"techquest/compat/localization/{name}.class", out)
            subprocess.run(["javac", "--release", "21", "-cp", str(out), "-d", str(out),
                            str(stub), str(harness)], check=True)
            subprocess.run(["java", "-cp", str(out), "techquest.compat.localization.TemplateHarness", *cases],
                           check=True)
