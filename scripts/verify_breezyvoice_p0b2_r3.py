"""Repeat selected R2 BreezyVoice runs and compare decoded PCM with the original WAVs."""

import argparse
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path

from generate_breezyvoice_p0b2 import PROMPT_TEXT, install_identity_normalizer, sha256
from generate_breezyvoice_p0b2_r2 import (
    EXPECTED_TEXT, MODEL_FILES, PROMPT_SHA256, SOURCE_REVISION,
)

BASELINE_HEAD = "a9c79e1ce57b67e245fc86531019064b2d06e873"
SEEDS = (1986, 1988)
REPEATS = (1, 2)


def pcm_info(path, sf, np):
    pcm, rate = sf.read(str(path), dtype="float32", always_2d=True)
    return {
        "sha256": hashlib.sha256(pcm.tobytes(order="C")).hexdigest(),
        "sample_rate": rate,
        "frames": len(pcm),
        "channels": pcm.shape[1],
        "duration_seconds": len(pcm) / rate,
    }, pcm


def wav_byte_differences(old_path, new_path):
    old_bytes, new_bytes = old_path.read_bytes(), new_path.read_bytes()
    offsets = [i for i, (a, b) in enumerate(zip(old_bytes, new_bytes)) if a != b]
    return {
        "r2_size_bytes": len(old_bytes), "r3_size_bytes": len(new_bytes),
        "different_byte_offsets": offsets,
        "peak_timestamp_only": (
            len(old_bytes) == len(new_bytes)
            and old_bytes[48:52] == new_bytes[48:52] == b"PEAK"
            and bool(offsets) and set(offsets) <= set(range(60, 64))
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--g2pw-model", type=Path, required=True)
    parser.add_argument("--bert-tokenizer", type=Path, required=True)
    parser.add_argument("--fixtures", type=Path, default=Path("tests/fixtures/tts_zh_tw_cases.json"))
    parser.add_argument("--r2", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    source, model, r2, output = (p.resolve() for p in (args.source, args.model, args.r2, args.output))
    if output.exists() and any(output.iterdir()):
        parser.error(f"output directory is not empty: {output}")
    if args.report.exists():
        parser.error(f"report already exists: {args.report}")
    if subprocess.run(["git", "merge-base", "--is-ancestor", BASELINE_HEAD, "HEAD"], check=False).returncode != 0:
        parser.error("approved R3 baseline is not an ancestor of HEAD")
    if subprocess.run([
        "git", "diff", "--quiet", BASELINE_HEAD, "--",
        "scripts/generate_breezyvoice_p0b2.py", "scripts/generate_breezyvoice_p0b2_r2.py",
        str(args.fixtures),
    ], check=False).returncode != 0:
        parser.error("R2 generation code or fixture differs from the approved baseline")
    if subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip() != SOURCE_REVISION:
        parser.error("BreezyVoice source revision changed")

    manifest = json.loads((r2 / "run_manifest.json").read_text(encoding="utf-8"))
    prompt_audio = source / "data/example.wav"
    if sha256(prompt_audio) != PROMPT_SHA256 or manifest["prompt_audio_sha256"] != PROMPT_SHA256:
        parser.error("reference audio changed")
    if manifest["prompt_text"] != PROMPT_TEXT or manifest["source_revision"] != SOURCE_REVISION:
        parser.error("R2 source or prompt changed")
    if sha256(args.fixtures) != manifest["fixture_sha256"]:
        parser.error("fixture changed")
    for name in MODEL_FILES:
        if sha256(model / name) != manifest["model_files_sha256"][name]:
            parser.error(f"model asset changed: {name}")
    for path in (args.g2pw_model / "version", args.bert_tokenizer / "vocab.txt"):
        if not path.is_file():
            parser.error(f"missing preprocessing asset: {path}")
    fixtures = {item["id"]: item for item in json.loads(args.fixtures.read_text(encoding="utf-8"))}
    for case_id, expected in EXPECTED_TEXT.items():
        if fixtures[case_id]["text"] != expected:
            parser.error(f"fixture text changed: {case_id}")
    baseline = {(run["case_id"], run["group"], run["seed"]): run for run in manifest["runs"]}
    if len(baseline) != 12 or any((case, group, seed) not in baseline for case in EXPECTED_TEXT for group in "AB" for seed in SEEDS):
        parser.error("R2 run matrix is incomplete")
    for run in baseline.values():
        if sha256(r2 / run["raw_file"]) != run["sha256"]:
            parser.error(f"R2 WAV changed: {run['raw_file']}")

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
    if prompt_model_text != manifest["prompt_model_text"] or tokenizer.encode(prompt_model_text, allowed_special=allowed_special) != manifest["prompt_text_token_ids"]:
        raise RuntimeError("prompt model input differs from R2")
    for case_id in EXPECTED_TEXT:
        normalized = cosyvoice.frontend.text_normalize_new(fixtures[case_id]["text"], split=False)
        if normalized != manifest["case_inputs"][case_id]["normalized_text"]:
            raise RuntimeError(f"normalization changed: {case_id}")
        for group in "AB":
            prior = manifest["case_inputs"][case_id][group]
            model_text = get_bopomofo_rare(prior["pre_g2pw_text"], converter)
            if model_text != prior["model_text"] or tokenizer.encode(model_text, allowed_special=allowed_special) != prior["text_token_ids"]:
                raise RuntimeError(f"model input differs from R2: {case_id} {group}")

    output.mkdir(parents=True, exist_ok=True)
    results = []
    for case_id in EXPECTED_TEXT:
        for seed in SEEDS:
            for group in "AB":
                old = baseline[(case_id, group, seed)]
                old_path = r2 / old["raw_file"]
                old_pcm_info, old_pcm = pcm_info(old_path, sf, np)
                for repeat in REPEATS:
                    random.seed(seed)
                    np.random.seed(seed)
                    torch.manual_seed(seed)
                    speech = cosyvoice.inference_zero_shot_no_normalize(
                        manifest["case_inputs"][case_id][group]["model_text"],
                        prompt_model_text, prompt_speech_16k,
                    )["tts_speech"]
                    new_path = output / f"{case_id}_{group}_seed{seed}_repeat{repeat}.wav"
                    torchaudio.save(str(new_path), speech, 22050)
                    new_pcm_info, new_pcm = pcm_info(new_path, sf, np)
                    if new_pcm_info["sample_rate"] != 22050 or new_pcm_info["channels"] != 1 or not new_pcm_info["frames"]:
                        raise RuntimeError(f"invalid output: {new_path}")
                    overlap = min(len(old_pcm), len(new_pcm))
                    delta = old_pcm[:overlap].astype("float64") - new_pcm[:overlap].astype("float64")
                    results.append({
                        "case_id": case_id, "group": group, "seed": seed, "repeat": repeat,
                        "r2_file": str(old_path.relative_to(r2)), "r3_file": str(new_path.relative_to(output)),
                        "r2_wav_sha256": old["sha256"], "r3_wav_sha256": sha256(new_path),
                        "wav_byte_comparison": wav_byte_differences(old_path, new_path),
                        "r2_pcm": old_pcm_info, "r3_pcm": new_pcm_info,
                        "pcm_match": old_pcm_info["sha256"] == new_pcm_info["sha256"],
                        "frame_difference": new_pcm_info["frames"] - old_pcm_info["frames"],
                        "duration_difference_seconds": new_pcm_info["duration_seconds"] - old_pcm_info["duration_seconds"],
                        "overlap_frames": overlap,
                        "overlap_max_abs_difference": float(np.max(np.abs(delta))) if overlap else None,
                        "overlap_rms_difference": float(np.sqrt(np.mean(np.square(delta)))) if overlap else None,
                    })
                    print(f"compared {case_id} {group} seed={seed} repeat={repeat} pcm_match={results[-1]['pcm_match']}", flush=True)

    report = {
        "baseline_head": BASELINE_HEAD, "r2_manifest": str((r2 / "run_manifest.json").relative_to(Path.cwd())),
        "r2_manifest_sha256": sha256(r2 / "run_manifest.json"),
        "source_revision": SOURCE_REVISION, "model_files_sha256": manifest["model_files_sha256"],
        "prompt_audio_sha256": PROMPT_SHA256, "fixture_sha256": manifest["fixture_sha256"],
        "python_executable": sys.executable, "torch_version": torch.__version__,
        "numpy_version": np.__version__, "soundfile_version": sf.__version__,
        "seeds": list(SEEDS), "repeats_per_configuration": len(REPEATS),
        "pcm_definition": "soundfile decoded float32, always_2d, C-order bytes (mono, 22050 Hz)",
        "results": results,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
