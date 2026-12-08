"""Run isolated, text-only P0-B3-A2 WeTextProcessing regression checks.

Use the fixed A1 Conda Python. This script does not import or run a TTS model.
"""

import argparse
import difflib
import hashlib
import importlib.metadata
import json
import re
import subprocess
import sys
from pathlib import Path


BASELINE_HEAD = "bde1649b36b892db35d1c040945c218deff67392"
FIXTURE = Path("tests/fixtures/breezyvoice_p0b2_r4.json")
A1_RESULTS = Path("docs/evaluations/breezyvoice-p0b3-a1-results.json")
DEFAULT_CACHE = Path("models/breezyvoice-p0b3-a1/fst-cache-a2/zh-preserve")
TERM = re.compile(r"(?<![A-Za-z0-9-])(?:Wi-Fi|USB-C|GPT-4)(?![A-Za-z0-9-])")
BOUNDARIES = [
    ("usb_c", "請連接 USB-C 線。", "請連接 USB-C 線。", ["USB-C"]),
    ("gpt_4", "請用 GPT-4 整理資料。", "請用 GPT-4 整理資料。", ["GPT-4"]),
    ("all_terms", "Wi-Fi USB-C GPT-4", "Wi-Fi USB-C GPT-4", ["Wi-Fi", "USB-C", "GPT-4"]),
    ("math_minus", "算式 3-2=1。", "算式 三减二等于一。", []),
    ("negative", "溫度是-5度。", "溫度是负五度。", []),
    ("range_hyphen", "範圍是3-5公里。", "範圍是三到五公里。", []),
    ("range_wave", "範圍是3～5公里。", "範圍是三～五公里。", []),
    ("math_variable", "A-2=3", "A负二等于三", []),
    ("near_match", "Wi-FiX USB-C2 GPT-40", None, []),
]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def protect_terms(text):
    """Mask only reviewed names; private-use markers survive the fixed TN FST."""
    if any("\ue000" <= char <= "\uf8ff" for char in text):
        raise ValueError("input contains private-use characters reserved for term masking")
    terms = []

    def replace(match):
        if len(terms) >= 6400:
            raise ValueError("too many protected terms")
        terms.append(match.group())
        return chr(0xE000 + len(terms) - 1)

    return TERM.sub(replace, text), terms


def adapt(text, normalizer):
    masked, terms = protect_terms(text)
    official_masked = normalizer.normalize(masked)
    for index, term in enumerate(terms):
        marker = chr(0xE000 + index)
        if official_masked.count(marker) != 1:
            raise RuntimeError(f"protected term marker lost or duplicated: {term}")
        official_masked = official_masked.replace(marker, term)
    # Cardinal's fixed rule emits 两百/两千/两万 even with conversion disabled.
    return official_masked.replace("两", "兩"), terms


def changes(before, after):
    matcher = difflib.SequenceMatcher(a=before, b=after, autojunk=False)
    return [
        {"operation": operation, "official": before[i:j], "adapted": after[k:l]}
        for operation, i, j, k, l in matcher.get_opcodes()
        if operation != "equal"
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"refusing to overwrite: {args.output}")
    if args.cache_dir.resolve() == Path("models/breezyvoice-p0b3-a1/fst-cache/zh-preserve").resolve():
        parser.error("A2 must use a separate FST cache")
    subprocess.run(["git", "merge-base", "--is-ancestor", BASELINE_HEAD, "HEAD"], check=True)
    versions = {name: importlib.metadata.version(name) for name in ("WeTextProcessing", "pynini")}
    if versions != {"WeTextProcessing": "1.0.3", "pynini": "2.1.5"}:
        raise RuntimeError(f"fixed TN versions changed: {versions}")
    from tn.chinese.normalizer import Normalizer

    options = {"remove_erhua": False, "full_to_half": False, "traditional_to_simple": False}
    first = Normalizer(cache_dir=str(args.cache_dir), **options)
    second = Normalizer(cache_dir=str(args.cache_dir), **options)
    a1 = json.loads(A1_RESULTS.read_text(encoding="utf-8"))
    r4 = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if sha256(FIXTURE) != a1["fixture_sha256"]:
        raise RuntimeError("R4 fixture digest changed")
    prior = {item["id"]: item for item in a1["cases"]}
    if [item["id"] for item in r4] != list(prior):
        raise RuntimeError("R4 order changed")

    rows = []
    for case in r4:
        original = case["text"]
        old = prior[case["id"]]
        if original != old["original_text"]:
            raise RuntimeError(f"R4 subtitle changed: {case['id']}")
        official = first.normalize(original)
        if official != old["official_preserve_traditional_output"]:
            raise RuntimeError(f"A1 isolated official TN changed: {case['id']}")
        adapted, terms = adapt(original, first)
        repeated, repeated_terms = adapt(original, second)
        if (adapted, terms) != (repeated, repeated_terms):
            raise RuntimeError(f"repeated initialization changed output: {case['id']}")
        if (adapted != official) != (case["id"] in {"mixed_brand", "numbers_price"}):
            raise RuntimeError(f"unexpected R4 adaptation scope: {case['id']}")
        rows.append({"id": case["id"], "category": case["category"],
                     "original_subtitle": original,
                     "official_upstream_default_a1": old["official_upstream_output"],
                     "official_no_conversion": official, "adapted": adapted,
                     "protected_terms": terms, "differences": changes(official, adapted)})

    boundary_rows = []
    for name, original, expected, expected_terms in BOUNDARIES:
        official = first.normalize(original)
        adapted, terms = adapt(original, first)
        repeated, repeated_terms = adapt(original, second)
        if (adapted, terms) != (repeated, repeated_terms):
            raise RuntimeError(f"repeated initialization changed output: {name}")
        if terms != expected_terms or (expected is not None and adapted != expected):
            raise RuntimeError(f"boundary regression: {name}: {adapted!r}, {terms!r}")
        if not terms and adapted != official.replace("两", "兩"):
            raise RuntimeError(f"unprotected boundary changed unexpectedly: {name}")
        boundary_rows.append({"id": name, "original_subtitle": original,
                              "official_no_conversion": official, "adapted": adapted,
                              "protected_terms": terms, "differences": changes(official, adapted)})

    result = {"baseline_head": BASELINE_HEAD, "r4_fixture_sha256": sha256(FIXTURE),
              "python_executable": sys.executable, "versions": versions,
              "options": options, "cache_dir": str(args.cache_dir),
              "repeat_initialization": "PASS: fresh build then reload, all R4 and boundary outputs identical",
              "r4": rows, "boundaries": boundary_rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: {len(rows)} original R4 cases, {len(boundary_rows)} boundaries, repeated initialization")
    print(f"saved {args.output}")


if __name__ == "__main__":
    main()
