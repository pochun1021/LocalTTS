"""Prepare reviewed TN-derived TTS inputs without modifying R4 subtitles."""

import argparse
import importlib.metadata
import json
from pathlib import Path

from verify_breezyvoice_p0b3_a2 import A1_RESULTS, DEFAULT_CACHE, FIXTURE, adapt, sha256


CASE_IDS = ("tw_terms", "daily_weather", "daily_reply", "mixed_brand", "numbers_date", "numbers_price")
BASELINE_HEAD = "1f442186331ecfb9499adaa006cee162e28ec6d6"


def prepare(cases, normalizer):
    """Keep source subtitles and TN-derived model inputs as separate values."""
    selected = {case["id"]: case for case in cases if case["id"] in CASE_IDS}
    if len(selected) != len(CASE_IDS) or sum(case["id"] in CASE_IDS for case in cases) != len(CASE_IDS):
        raise ValueError("missing or duplicate A3 case")
    rows = []
    for case_id in CASE_IDS:
        case = selected[case_id]
        source = case["text"]
        official = normalizer.normalize(source)
        model_input, terms = adapt(source, normalizer)
        rows.append({"id": case_id, "category": case["category"],
                     "original_subtitle": source, "official_tn": official,
                     "tts_derived_input": model_input, "protected_terms": terms})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"refusing to overwrite: {args.output}")
    versions = {name: importlib.metadata.version(name) for name in ("WeTextProcessing", "pynini", "Cython")}
    if versions != {"WeTextProcessing": "1.0.3", "pynini": "2.1.5", "Cython": "0.29.37"}:
        parser.error(f"unexpected TN environment: {versions}")
    from tn.chinese.normalizer import Normalizer

    options = {"remove_erhua": False, "full_to_half": False, "traditional_to_simple": False}
    normalizer = Normalizer(cache_dir=str(args.cache_dir), **options)
    fixture_bytes = FIXTURE.read_bytes()
    a1 = json.loads(A1_RESULTS.read_text(encoding="utf-8"))
    if sha256(FIXTURE) != a1["fixture_sha256"]:
        parser.error("R4 fixture changed since A1")
    cases = json.loads(fixture_bytes)
    rows = prepare(cases, normalizer)
    result = {"baseline_head": BASELINE_HEAD, "fixture_sha256": sha256(FIXTURE),
              "tn_versions": versions, "tn_options": options, "rows": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"prepared {len(rows)} TN-derived TTS inputs: {args.output}")


if __name__ == "__main__":
    main()
