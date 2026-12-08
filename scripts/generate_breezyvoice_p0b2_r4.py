"""Generate the fixed P0-B2-R4 listening set once per subtitle."""

import argparse
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path

from generate_breezyvoice_p0b2 import PROMPT_TEXT, install_identity_normalizer, sha256
from generate_breezyvoice_p0b2_r2 import MODEL_FILES, PROMPT_SHA256, SOURCE_REVISION


BASELINE_HEAD = "c6b232b87a8bddcc63386a0b9d3e964a941d06e6"
SEEDS = tuple(range(1986, 2002))  # Declared before any R4 generation or listening.


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--g2pw-model", type=Path, required=True)
    parser.add_argument("--bert-tokenizer", type=Path, required=True)
    parser.add_argument("--fixtures", type=Path, default=Path("tests/fixtures/breezyvoice_p0b2_r4.json"))
    parser.add_argument("--tn-plan", type=Path, help="A3 TN-derived inputs; skips the R4 spoken-text overrides")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    source, model, output = (p.resolve() for p in (args.source, args.model, args.output))
    if output.exists() and any(output.iterdir()):
        parser.error(f"output directory is not empty: {output}")
    if subprocess.run(["git", "merge-base", "--is-ancestor", BASELINE_HEAD, "HEAD"], check=False).returncode != 0:
        parser.error("approved R4 baseline must be an ancestor of HEAD")
    if subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip() != SOURCE_REVISION:
        parser.error("BreezyVoice source revision changed")
    prompt_audio = source / "data/example.wav"
    if sha256(prompt_audio) != PROMPT_SHA256:
        parser.error("reference voice changed")
    prior = json.loads(Path("docs/evaluations/breezyvoice-p0b2-r3-results.json").read_text(encoding="utf-8"))
    model_hashes = {name: sha256(model / name) for name in MODEL_FILES}
    if model_hashes != prior["model_files_sha256"]:
        parser.error("model snapshot changed")
    for path in (args.g2pw_model / "version", args.bert_tokenizer / "vocab.txt"):
        if not path.is_file():
            parser.error(f"missing preprocessing asset: {path}")

    cases = json.loads(args.fixtures.read_text(encoding="utf-8"))
    if not 12 <= len(cases) <= 20 or len({case["id"] for case in cases}) != len(cases) or len(cases) != len(SEEDS):
        parser.error("expected 12–20 unique cases with one predefined seed each")
    for case in cases:
        if any(char.isdigit() for char in case["text"]) and "spoken_text" not in case:
            parser.error(f"digit case needs explicit spoken text: {case['id']}")
    tn_plan = None
    if args.tn_plan:
        tn_plan = json.loads(args.tn_plan.read_text(encoding="utf-8"))
        if tn_plan["baseline_head"] != "1f442186331ecfb9499adaa006cee162e28ec6d6" or tn_plan["fixture_sha256"] != sha256(args.fixtures):
            parser.error("A3 baseline or fixture mismatch")
        by_id = {case["id"]: case for case in cases}
        expected_ids = {"tw_terms", "daily_weather", "daily_reply", "mixed_brand", "numbers_date", "numbers_price"}
        if len(tn_plan["rows"]) != 6 or {row["id"] for row in tn_plan["rows"]} != expected_ids:
            parser.error("A3 plan must contain the six approved cases")
        if tn_plan["tn_versions"] != {"WeTextProcessing": "1.0.3", "pynini": "2.1.5", "Cython": "0.29.37"}:
            parser.error("A3 TN versions changed")
        if tn_plan["tn_options"] != {"remove_erhua": False, "full_to_half": False, "traditional_to_simple": False}:
            parser.error("A3 TN options changed")
        for row in tn_plan["rows"]:
            if row["id"] not in by_id or row["original_subtitle"] != by_id[row["id"]]["text"]:
                parser.error(f"A3 source subtitle mismatch: {row['id']}")
        tn_inputs = {row["id"]: row["tts_derived_input"] for row in tn_plan["rows"]}
        cases_and_seeds = [(by_id[row["id"]], SEEDS[list(by_id).index(row["id"])]) for row in tn_plan["rows"]]
    else:
        cases_and_seeds = list(zip(cases, SEEDS))

    install_identity_normalizer()
    sys.path[:0] = [str(source), str(source / "third_party/Matcha-TTS")]
    import numpy as np
    import soundfile as sf
    import torch
    import torchaudio
    from cosyvoice.utils.file_utils import load_wav
    from g2pw import G2PWConverter
    from single_inference import CustomCosyVoice, get_bopomofo_rare

    cosyvoice = CustomCosyVoice(str(model))
    converter = G2PWConverter(model_dir=str(args.g2pw_model.resolve()), model_source=str(args.bert_tokenizer.resolve()))
    converter.num_workers = 0
    prompt_speech_16k = load_wav(str(prompt_audio), 16000)
    prompt_model_text = get_bopomofo_rare(cosyvoice.frontend.text_normalize_new(PROMPT_TEXT, split=False), converter)
    tokenizer, allowed_special = cosyvoice.frontend.tokenizer, cosyvoice.frontend.allowed_special
    planned = []
    for case, seed in cases_and_seeds:
        spoken_text = tn_inputs[case["id"]] if tn_plan else case.get("spoken_text", case["text"])
        # Identity TN prevents a second linguistic pass; the upstream frontend
        # still applies its established spacing and punctuation cleanup.
        normalized = cosyvoice.frontend.text_normalize_new(spoken_text, split=False)
        model_text = get_bopomofo_rare(normalized, converter)
        planned.append({
            "id": case["id"], "category": case["category"], "original_text": case["text"],
            "spoken_text": spoken_text, "normalized_text": normalized, "model_text": model_text,
            "text_token_ids": tokenizer.encode(model_text, allowed_special=allowed_special),
            "seed": seed, "file": f"{case['id']}.wav",
        })

    output.mkdir(parents=True)
    manifest = {
        "baseline_head": BASELINE_HEAD, "source_revision": SOURCE_REVISION,
        "model_repo": "MediaTek-Research/BreezyVoice",
        "model_revision": "e33b502e0ac21c16b0ee0d00df66ac3fa737393d",
        "model_files_sha256": model_hashes,
        "prompt_audio_sha256": PROMPT_SHA256, "prompt_text": PROMPT_TEXT,
        "prompt_model_text": prompt_model_text,
        "prompt_text_token_ids": tokenizer.encode(prompt_model_text, allowed_special=allowed_special),
        "fixture_sha256": sha256(args.fixtures), "seed_schedule": [seed for _, seed in cases_and_seeds],
        "speed": "upstream default; no speed parameter or post-processing",
        "normalization": "official TN plus reviewed A2 adapter; identity TN in upstream frontend, with its spacing and punctuation cleanup" if tn_plan else "existing identity fallback; explicit spoken text only for Arabic numerals",
        "tn_plan_sha256": sha256(args.tn_plan) if tn_plan else None,
        "bopomofo": "upstream get_bopomofo_rare default; no blanket annotation",
        "pcm_definition": "soundfile decoded float32, always_2d, C-order bytes",
        "python_executable": sys.executable, "torch_version": torch.__version__,
        "numpy_version": np.__version__, "soundfile_version": sf.__version__,
        "planned_cases": planned, "runs": [],
    }
    write_json(output / "manifest.json", manifest)  # Freeze inputs and seeds before synthesis.
    for case in planned:
        random.seed(case["seed"])
        np.random.seed(case["seed"])
        torch.manual_seed(case["seed"])
        speech = cosyvoice.inference_zero_shot_no_normalize(
            case["model_text"], prompt_model_text, prompt_speech_16k,
        )["tts_speech"]
        wav = output / case["file"]
        torchaudio.save(str(wav), speech, 22050)
        pcm, rate = sf.read(str(wav), dtype="float32", always_2d=True)
        info = sf.info(str(wav))
        if rate != 22050 or pcm.shape[1] != 1 or len(pcm) == 0:
            raise RuntimeError(f"invalid WAV output: {wav}")
        manifest["runs"].append({
            "id": case["id"], "file": case["file"], "seed": case["seed"],
            "wav_sha256": sha256(wav),
            "pcm_sha256": hashlib.sha256(pcm.tobytes(order="C")).hexdigest(),
            "sample_rate": rate, "channels": pcm.shape[1], "subtype": info.subtype,
            "frames": len(pcm), "duration_seconds": len(pcm) / rate,
        })
        write_json(output / "manifest.json", manifest)
        print(f"generated {len(manifest['runs'])}/{len(planned)} {case['id']} seed={case['seed']}", flush=True)


if __name__ == "__main__":
    main()
