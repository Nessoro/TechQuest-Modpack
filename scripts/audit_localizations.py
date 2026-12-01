#!/usr/bin/env python3
"""Audit English, Russian and Chinese player-facing resources in client JARs.

No game launch, network access or changes to third-party JARs are required.
Read-only audit; the result is not proof that resource-pack ordering works.
"""
import argparse
import hashlib
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path

LOCALE = re.compile(r"^assets/([a-z0-9_.-]+)/lang/(en_us|ru_ru|zh_cn|zh_tw|zh_hk|lzh)\.json$")
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U000323af]")
GUIDE_LOCALE = re.compile(r"(?:^|/)_?(en_us|ru_ru)(?:/|\.)")
GUI_LINK = re.compile(r"\[\[@[^|\]]+\|")
COLOR_CODES = re.compile(r"§.")
PROMAID_DICTIONARY = "assets/promaid/i18n/en_us.json"
PROMAID_KEY_PREFIX = "techquest_compat.promaid.literal."
EXCEPTIONS = Path(__file__).resolve().parents[1] / "compat/localization/cjk-exceptions.json"
PROMAID_LITERALS = EXCEPTIONS.with_name("promaid-literals.json")
MAX_LANG_BYTES = 8 * 1024 * 1024

# Java Formatter indices matter: swapping bare %s and %d is unsafe, but
# repositioning %1$s/%2$d is fine if each argument keeps its type.
# Only accept Java Formatter conversions, not arbitrary letters. In particular,
# "25% of damage" must not be mistaken for a "% o" numeric formatter.
# The intentional omission of whitespace from flags is safe for these locales:
# a space after % is overwhelmingly prose, not a numeric padding flag.
PRINTF = re.compile(
    r"%(?:([1-9]\d*)\$)?([-#+0,(<]*)(?:\d+)?(?:\.\d+)?([bBhHsScCdoxXeEfgGaAtTn])"
)


def placeholder_signature(value):
    """Return (argument index, conversion) pairs, ignoring literal %% and %n."""
    implicit_index = 0
    previous_index = None
    signature = []
    for match in PRINTF.finditer(value.replace("%%", "")):
        explicit, flags, conversion = match.groups()
        conversion = conversion.lower()
        if conversion == "n":
            continue
        if explicit is not None:
            index = int(explicit)
        elif "<" in flags and previous_index is not None:
            index = previous_index
        else:
            implicit_index += 1
            index = implicit_index
        previous_index = index
        signature.append((index, conversion))
    return sorted(signature)



def component_signature(value):
    """Reviewed oωo rich-language format: preserve layout, styles and argument indices."""
    if isinstance(value, str):
        return ("text", placeholder_signature(value))
    if isinstance(value, list) and value:
        return ("list", tuple(component_signature(child) for child in value))
    if isinstance(value, dict):
        if set(value) - {"text", "index", "color", "underlined"}:
            raise ValueError("Unknown rich-text component fields")
        if ("text" in value) == ("index" in value):
            raise ValueError("Rich-text component must have text or index")
        if "text" in value and not isinstance(value["text"], str):
            raise ValueError("Invalid component text")
        if "index" in value and (type(value["index"]) is not int or value["index"] < 0):
            raise ValueError("Invalid component index")
        if "color" in value and not isinstance(value["color"], str):
            raise ValueError("Invalid component color")
        if "underlined" in value and type(value["underlined"]) is not bool:
            raise ValueError("Invalid underline flag")
        return ("component", tuple(sorted((key, component_signature(val) if key == "text" else val)
                                           for key, val in value.items())))
    raise ValueError("Unsupported rich-text component")


def value_signature(value):
    return placeholder_signature(value) if isinstance(value, str) else component_signature(value)


def has_han(value):
    """Check displayed strings, keeping source keys and link IDs out of the scan."""
    if isinstance(value, str):
        return bool(HAN.search(GUI_LINK.sub("[[@", value)))
    if isinstance(value, list):
        return any(has_han(child) for child in value)
    if isinstance(value, dict):
        return any(has_han(child) for child in value.values())
    return False


def stable_digest(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def promaid_literal_key(source):
    return PROMAID_KEY_PREFIX + hashlib.sha256(source.encode("utf-8")).hexdigest()


def audit(mods_dir, exceptions_path=EXCEPTIONS, promaid_literals_path=PROMAID_LITERALS):
    # Model the explicit AFTER ordering of the first-party locale overlay.
    # Runtime client checks remain mandatory; filename order is not resource precedence.
    files = sorted(Path(mods_dir).glob("*.jar"),
                   key=lambda p: (p.name == "techquest-compat-1.0.0.jar", p.name))
    if not files:
        raise ValueError(f"No JARs in {mods_dir}")
    english = defaultdict(dict)
    russian = defaultdict(dict)
    chinese = defaultdict(lambda: defaultdict(dict))
    guide_resources = {}
    promaid_dictionary = {}
    exceptions = json.loads(exceptions_path.read_text(encoding="utf-8")) if exceptions_path and exceptions_path.is_file() else {}
    origins = defaultdict(set)
    warnings = []
    rich_components = defaultdict(set)
    for jar_path in files:
        try:
            with zipfile.ZipFile(jar_path) as archive:
                for info in archive.infolist():
                    matched = LOCALE.fullmatch(info.filename)
                    if matched is None:
                        name = info.filename
                        if info.file_size > MAX_LANG_BYTES:
                            continue
                        guide = name.endswith((".json", ".md", ".txt")) and GUIDE_LOCALE.search(name) and any(
                            part in name for part in ("patchouli_books/", "guidebook/", "/books/", "/manual/"))
                        if name != PROMAID_DICTIONARY and not guide:
                            continue
                        try:
                            payload = archive.read(info).decode("utf-8-sig")
                            payload = json.loads(payload) if name.endswith(".json") else payload
                            if name == PROMAID_DICTIONARY:
                                if not isinstance(payload, dict) or not all(isinstance(value, str) for value in payload.values()):
                                    raise ValueError("Invalid Promaid dictionary")
                                promaid_dictionary = payload
                            else:
                                guide_resources[name] = payload
                        except (UnicodeError, ValueError) as error:
                            warnings.append(f"{jar_path.name}: {name}: {error}")
                        continue
                    namespace, locale = matched.groups()
                    if info.file_size > MAX_LANG_BYTES:
                        raise ValueError(f"Oversized language file in {jar_path.name}: {info.filename}")
                    try:
                        text = archive.read(info).decode("utf-8-sig")
                        data = json.loads(text)
                    except (UnicodeError, ValueError) as error:
                        warnings.append(f"{jar_path.name}: {info.filename}: {error}")
                        continue
                    if not isinstance(data, dict):
                        warnings.append(f"{jar_path.name}: invalid locale root in {info.filename}")
                        continue
                    # Exclude metadata before validating player-facing strings.
                    data = {key: value for key, value in data.items()
                            if not key.startswith("_")}
                    valid = {}
                    invalid = []
                    for key, value in data.items():
                        if isinstance(value, str):
                            valid[key] = value
                        elif namespace == "owo":
                            try:
                                component_signature(value)
                                valid[key] = value
                                rich_components[locale].add(key)
                            except ValueError:
                                invalid.append(key)
                        else:
                            invalid.append(key)
                    if invalid:
                        warnings.append(f"{jar_path.name}: non-string locale values in {info.filename}: {sorted(invalid)}")
                    data = valid
                    if locale in ("en_us", "ru_ru"):
                        target = english if locale == "en_us" else russian
                        target[namespace].update(data)
                    else:
                        chinese[namespace][locale].update(data)
                    origins[namespace].add(jar_path.name)
        except (OSError, zipfile.BadZipFile) as error:
            warnings.append(f"{jar_path.name}: cannot read archive: {error}")
    results = {}
    cjk_exceptions = []
    observed_cjk_exceptions = set()
    for namespace in sorted(set(english) | set(russian) | set(chinese)):
        en = english[namespace]
        ru = russian[namespace]
        reference = {}
        for locale in ("lzh", "zh_hk", "zh_tw", "zh_cn"):
            reference.update(chinese[namespace].get(locale, {}))
        legacy = {}
        for entry in exceptions.get("legacy_groups", []):
            if entry["namespace"] != namespace:
                continue
            locale = entry["locale"]
            current = set(en) | set(ru)
            for other_locale, translations in chinese[namespace].items():
                if other_locale != locale:
                    current.update(translations)
            candidates = {key: value for key, value in chinese[namespace][locale].items() if key not in current}
            if len(candidates) == entry["count"] and stable_digest(candidates) == entry["sha256"]:
                legacy.update(candidates)
                cjk_exceptions.append({**entry, "category": "legacy_unreferenced"})
        cjk_missing_en = sorted(set(reference) - set(en) - set(legacy))
        cjk_missing_ru = sorted(set(reference) - set(ru) - set(legacy))
        locale_han = {}
        for locale, values in (("en_us", en), ("ru_ru", ru)):
            locale_han[locale] = {}
            for key, value in values.items():
                if not has_han(value):
                    continue
                identity = f"{namespace}/{locale}/{key}"
                exception = exceptions.get("intentional_text", {}).get(identity)
                if exception and stable_digest(value) == exception["sha256"]:
                    observed_cjk_exceptions.add(identity)
                    cjk_exceptions.append({"id": identity, "category": "intentional_text", **exception})
                else:
                    locale_han[locale][key] = value
        missing = sorted(set(en) - set(ru))
        unchanged = sorted(k for k in set(en) & set(ru) if en[k] == ru[k])
        # Compare formatter argument indices and types, not just the number
        # of placeholders. A dropped or reordered unindexed %s/%d is unsafe.
        mismatches = {
            key: {"english": value_signature(en[key]),
                  "russian": value_signature(ru[key])}
            for key in sorted(set(en) & set(ru))
            if value_signature(en[key]) != value_signature(ru[key])
        }
        results[namespace] = {
            "english_keys": len(en),
            "russian_keys": len(ru),
            "missing_count": len(missing),
            "missing_keys": missing,
            "missing_english": {key: en[key] for key in missing},
            "unchanged_count": len(unchanged),
            "unchanged_keys": unchanged,
            "placeholder_mismatch_count": len(mismatches),
            "placeholder_mismatches": mismatches,
            "source_jars": sorted(origins[namespace]),
            "chinese_reference_keys": len(reference),
            "chinese_reference_locales": {locale: len(keys) for locale, keys in sorted(chinese[namespace].items())},
            "chinese_missing_english": cjk_missing_en,
            "chinese_missing_russian": cjk_missing_ru,
            "han_values": locale_han,
        }
    guide_resource_count = len(guide_resources)
    for source, original in promaid_dictionary.items():
        key = promaid_literal_key(source)
        text = english["techquest_compat"].get(key, original)
        if has_han(text):
            identity = "promaid_dictionary/en_us/" + key
            exception = exceptions.get("intentional_text", {}).get(identity)
            if exception and stable_digest(text) == exception["sha256"]:
                observed_cjk_exceptions.add(identity)
                cjk_exceptions.append({"id": identity, "category": "intentional_text", **exception})
            else:
                guide_resources[identity] = text
    resource_han = {path: value for path, value in guide_resources.items() if has_han(value)}
    unmatched_exceptions = sorted(set(exceptions.get("intentional_text", {})) - observed_cjk_exceptions)
    literal_problems = {}
    literals = {}
    if promaid_dictionary and promaid_literals_path and promaid_literals_path.is_file():
        literals = json.loads(promaid_literals_path.read_text(encoding="utf-8"))
        for digest, source in literals.items():
            key = PROMAID_KEY_PREFIX + digest
            if key != promaid_literal_key(source):
                literal_problems[key] = ["source digest"]
                continue
            expected = (placeholder_signature(source), COLOR_CODES.findall(source))
            for locale, dictionary in (("en_us", english), ("ru_ru", russian)):
                translated = dictionary["techquest_compat"].get(key)
                if translated is None or expected != (placeholder_signature(translated), COLOR_CODES.findall(translated)):
                    literal_problems.setdefault(key, []).append(locale)
    return {
        "schema_version": 2,
        "jar_count": len(files),
        "namespace_count": len(results),
        "total_english_keys": sum(x["english_keys"] for x in results.values()),
        "total_missing_keys": sum(x["missing_count"] for x in results.values()),
        "total_placeholder_mismatches": sum(x["placeholder_mismatch_count"] for x in results.values()),
        "reviewed_owo_rich_components": {locale: sorted(keys) for locale, keys in rich_components.items()},
        "warning_count": len(warnings),
        "warnings": warnings,
        "namespaces": results,
        "chinese_missing_english_count": sum(len(x["chinese_missing_english"]) for x in results.values()),
        "chinese_missing_russian_count": sum(len(x["chinese_missing_russian"]) for x in results.values()),
        "han_value_count": sum(len(values) for x in results.values() for values in x["han_values"].values()),
        "guide_resource_count": guide_resource_count,
        "han_resource_count": len(resource_han),
        "han_resources": sorted(resource_han),
        "promaid_dictionary_keys": len(promaid_dictionary),
        "promaid_reviewed_literals": len(literals),
        "promaid_literal_format_or_coverage_problems": literal_problems,
        "reviewed_cjk_exceptions": cjk_exceptions,
        "unmatched_intentional_exceptions": unmatched_exceptions,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mods", type=Path, default=Path("output/client/mods"))
    parser.add_argument("--output", type=Path, default=Path("output/localization-coverage.json"))
    parser.add_argument("--strict", action="store_true",
                        help="fail on missing keys, formatter mismatches, or upstream warnings")
    parser.add_argument("--require-complete", action="store_true",
                        help="fail on missing Russian keys or formatter mismatches; report upstream warnings")
    parser.add_argument("--require-cjk-complete", action="store_true",
                        help="fail on untranslated Chinese in English, Russian, or audited guide resources")
    args = parser.parse_args()
    result = audit(args.mods)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"Audited {result['jar_count']} JARs / {result['namespace_count']} namespaces; "
          f"{result['total_missing_keys']} Russian keys missing, "
          f"{result['total_placeholder_mismatches']} placeholder mismatches, "
          f"{result['warning_count']} warnings.")
    print(f"Chinese entries missing English: {result['chinese_missing_english_count']}, "
          f"missing Russian: {result['chinese_missing_russian_count']}, "
          f"unexplained Han values: {result['han_value_count']}, resources: {result['han_resource_count']}.")
    print(f"Report: {args.output}")
    incomplete = result["total_missing_keys"] or result["total_placeholder_mismatches"]
    if (args.require_complete or args.strict) and incomplete:
        raise SystemExit(1)
    if args.require_cjk_complete and any(result[key] for key in
            ("chinese_missing_english_count", "chinese_missing_russian_count", "han_value_count",
             "han_resource_count", "promaid_literal_format_or_coverage_problems")):
        raise SystemExit(1)
    if args.strict and result["warning_count"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
