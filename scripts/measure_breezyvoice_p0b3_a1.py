"""Measure official WeTextProcessing against the existing R4 identity fallback.

Run --mode baseline in the existing BreezyVoice venv, then --mode official in
the isolated Conda environment. Neither mode loads a TTS model or makes audio.
"""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace


BASELINE_HEAD = "271448727b82d5970ad9c8ff4cdc6783c4f30cab"
FIXTURE = Path("tests/fixtures/breezyvoice_p0b2_r4.json")
R4_MANIFEST = Path("docs/evaluations/breezyvoice-p0b2-r4-audio/manifest.json")
ENGLISH_CONTROL = "The meeting starts at 9:30 on December 7, 2026."
CACHE_ROOT = Path("models/breezyvoice-p0b3-a1/fst-cache")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    if path.exists():
        raise RuntimeError(f"refusing to overwrite: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_cases():
    if subprocess.run(["git", "merge-base", "--is-ancestor", BASELINE_HEAD, "HEAD"], check=False).returncode:
        raise RuntimeError("approved A1 baseline is not an ancestor of HEAD")
    prior = json.loads(R4_MANIFEST.read_text(encoding="utf-8"))
    if digest(FIXTURE) != prior["fixture_sha256"]:
        raise RuntimeError("R4 original fixture changed")
    cases = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if [c["id"] for c in cases] != [c["id"] for c in prior["planned_cases"]]:
        raise RuntimeError("R4 case order changed")
    return cases


def baseline(cases):
    from generate_breezyvoice_p0b2 import install_identity_normalizer

    install_identity_normalizer()
    source = Path("models/breezyvoice-p0b2/source").resolve()
    if subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip() != "d592c9d3e8927a0f53f68616387060dcd32a05ea":
        raise RuntimeError("BreezyVoice source revision changed")
    sys.path[:0] = [str(source), str(source / "third_party/Matcha-TTS")]
    from single_inference import CustomCosyVoiceFrontEnd

    class Identity:
        def normalize(self, text):
            return text

    frontend = SimpleNamespace(use_ttsfrd=False, zh_tn_model=Identity(), en_tn_model=Identity())
    return {
        "baseline_head": BASELINE_HEAD, "fixture_sha256": digest(FIXTURE),
        "method": "CustomCosyVoiceFrontEnd.text_normalize_new with identity TN, original R4 subtitle text",
        "cases": [{"id": c["id"], "original_text": c["text"],
                   "identity_output": CustomCosyVoiceFrontEnd.text_normalize_new(frontend, c["text"], split=False)}
                  for c in cases],
    }


def official(cases, prior, cache_root):
    import importlib.metadata as metadata
    from tn.chinese.normalizer import Normalizer as ZhNormalizer
    from tn.english.normalizer import Normalizer as EnNormalizer

    if metadata.version("WeTextProcessing") != "1.0.3" or metadata.version("pynini") != "2.1.5":
        raise RuntimeError("fixed official TN versions changed")
    if prior["fixture_sha256"] != digest(FIXTURE) or [x["id"] for x in prior["cases"]] != [x["id"] for x in cases]:
        raise RuntimeError("baseline comparison does not match R4 fixture")
    # First configuration exactly matches the fixed upstream frontend.
    zh_upstream = ZhNormalizer(cache_dir=str(cache_root / "zh-upstream"), remove_erhua=False, full_to_half=False)
    # Same official package, one explicit option changed to evaluate retaining Traditional text.
    zh_preserve = ZhNormalizer(cache_dir=str(cache_root / "zh-preserve"), remove_erhua=False, full_to_half=False, traditional_to_simple=False)
    en = EnNormalizer(cache_dir=str(cache_root / "en-default"))
    results = []
    for case, old in zip(cases, prior["cases"]):
        if case["text"] != old["original_text"]:
            raise RuntimeError(f"original subtitle changed: {case['id']}")
        upstream = zh_upstream.normalize(case["text"])
        preserve = zh_preserve.normalize(case["text"])
        results.append({
            "id": case["id"], "category": case["category"],
            "original_text": case["text"], "identity_output": old["identity_output"],
            "official_upstream_output": upstream, "official_preserve_traditional_output": preserve,
            "upstream_differs_from_identity": upstream != old["identity_output"],
            "preserve_differs_from_upstream": preserve != upstream,
        })
        print(f"normalized {case['id']}", flush=True)
    return {
        "baseline_head": BASELINE_HEAD, "fixture_sha256": digest(FIXTURE),
        "python_executable": sys.executable,
        "wetextprocessing_version": metadata.version("WeTextProcessing"),
        "pynini_version": metadata.version("pynini"),
        "cache_policy": "separate FST directories per option set; WeTextProcessing 1.0.3 cache filenames omit options",
        "chinese_upstream_options": {"remove_erhua": False, "full_to_half": False, "traditional_to_simple": True},
        "chinese_preserve_options": {"remove_erhua": False, "full_to_half": False, "traditional_to_simple": False},
        "english_options": "Normalizer() upstream default",
        "english_control": {"original_text": ENGLISH_CONTROL, "official_output": en.normalize(ENGLISH_CONTROL)},
        "cases": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("baseline", "official"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline-json", type=Path)
    parser.add_argument("--cache-root", type=Path, default=CACHE_ROOT)
    args = parser.parse_args()
    cases = load_cases()
    if args.mode == "baseline":
        result = baseline(cases)
    else:
        if args.baseline_json is None:
            parser.error("--baseline-json is required in official mode")
        result = official(cases, json.loads(args.baseline_json.read_text(encoding="utf-8")), args.cache_root)
    write_json(args.output, result)


if __name__ == "__main__":
    main()
