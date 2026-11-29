#!/usr/bin/env python3
"""Audit English and Russian Minecraft mod locale keys in downloaded client JARs.

No game launch, network access or changes to third-party JARs are required.
Read-only audit; the result is not proof that resource-pack ordering works.
"""
import argparse
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path

LOCALE = re.compile(r"^assets/([a-z0-9_.-]+)/lang/(en_us|ru_ru)\.json$")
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


def audit(mods_dir):
    # Model the explicit AFTER ordering of the first-party locale overlay.
    # Runtime client checks remain mandatory; filename order is not resource precedence.
    files = sorted(Path(mods_dir).glob("*.jar"),
                   key=lambda p: (p.name == "techquest-compat-1.0.0.jar", p.name))
    if not files:
        raise ValueError(f"No JARs in {mods_dir}")
    english = defaultdict(dict)
    russian = defaultdict(dict)
    origins = defaultdict(set)
    warnings = []
    rich_components = defaultdict(set)
    for jar_path in files:
        try:
            with zipfile.ZipFile(jar_path) as archive:
                for info in archive.infolist():
                    matched = LOCALE.fullmatch(info.filename)
                    if matched is None:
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
                    target = english if locale == "en_us" else russian
                    target[namespace].update(data)
                    origins[namespace].add(jar_path.name)
        except (OSError, zipfile.BadZipFile) as error:
            warnings.append(f"{jar_path.name}: cannot read archive: {error}")
    results = {}
    for namespace in sorted(set(english) | set(russian)):
        en = english[namespace]
        ru = russian[namespace]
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
        }
    return {
        "schema_version": 1,
        "jar_count": len(files),
        "namespace_count": len(results),
        "total_english_keys": sum(x["english_keys"] for x in results.values()),
        "total_missing_keys": sum(x["missing_count"] for x in results.values()),
        "total_placeholder_mismatches": sum(x["placeholder_mismatch_count"] for x in results.values()),
        "reviewed_owo_rich_components": {locale: sorted(keys) for locale, keys in rich_components.items()},
        "warning_count": len(warnings),
        "warnings": warnings,
        "namespaces": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mods", type=Path, default=Path("output/client/mods"))
    parser.add_argument("--output", type=Path, default=Path("output/localization-coverage.json"))
    parser.add_argument("--strict", action="store_true",
                        help="fail on missing keys, formatter mismatches, or upstream warnings")
    parser.add_argument("--require-complete", action="store_true",
                        help="fail on missing Russian keys or formatter mismatches; report upstream warnings")
    args = parser.parse_args()
    result = audit(args.mods)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print(f"Audited {result['jar_count']} JARs / {result['namespace_count']} namespaces; "
          f"{result['total_missing_keys']} Russian keys missing, "
          f"{result['total_placeholder_mismatches']} placeholder mismatches, "
          f"{result['warning_count']} warnings.")
    print(f"Report: {args.output}")
    incomplete = result["total_missing_keys"] or result["total_placeholder_mismatches"]
    if (args.require_complete or args.strict) and incomplete:
        raise SystemExit(1)
    if args.strict and result["warning_count"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
