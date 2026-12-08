"""Generate paired, blinded BreezyVoice polyphone A/B listening samples."""

import argparse
import json
import random
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

from generate_breezyvoice_p0b2 import PROMPT_TEXT, install_identity_normalizer, sha256


MODEL_REVISION = "e33b502e0ac21c16b0ee0d00df66ac3fa737393d"
SOURCE_REVISION = "d592c9d3e8927a0f53f68616387060dcd32a05ea"
PROMPT_SHA256 = "ccc4fd149dfa0c6126f178f496193b6c8fee56f3e49af0e67950440a91164624"
SEEDS = (1986, 1987, 1988)
EXPECTED_TEXT = {
    "poly_bank": "我明天要去銀行辦事，順道走過行人穿越道。",
    "poly_weight": "這個問題很重要，請重新確認資料。",
}
ANNOTATIONS = {
    "poly_bank": (("銀行", "銀行[:ㄏㄤ2]"), ("行人", "行[:ㄒㄧㄥ2]人")),
    "poly_weight": (("重要", "重[:ㄓㄨㄥ4]要"), ("重新", "重[:ㄔㄨㄥ2]新")),
}
MODEL_FILES = (
    "campplus.onnx", "cosyvoice.yaml", "flow.pt", "hift.pt", "llm.pt",
    "speech_tokenizer_v1.onnx", "spk2info.pt",
)


def annotate(normalized_text, case_id):
    text = normalized_text
    for before, after in ANNOTATIONS[case_id]:
        if text.count(before) != 1:
            raise ValueError(f"expected one {before!r} in {case_id}: {text!r}")
        text = text.replace(before, after, 1)
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--g2pw-model", type=Path, required=True)
    parser.add_argument("--bert-tokenizer", type=Path, required=True)
    parser.add_argument("--fixtures", type=Path, default=Path("tests/fixtures/tts_zh_tw_cases.json"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    source = args.source.resolve()
    model = args.model.resolve()
    output = args.output.resolve()
    prompt_audio = source / "data/example.wav"
    if output.exists() and any(output.iterdir()):
        parser.error(f"output directory is not empty: {output}")
    revision = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if revision != SOURCE_REVISION:
        parser.error(f"unexpected BreezyVoice source revision: {revision}")
    if not prompt_audio.is_file() or sha256(prompt_audio) != PROMPT_SHA256:
        parser.error("reference audio does not match the P0-B2 baseline")
    for filename in MODEL_FILES:
        if not (model / filename).is_file():
            parser.error(f"missing model asset: {model / filename}")
    for path in (args.g2pw_model / "version", args.bert_tokenizer / "vocab.txt"):
        if not path.is_file():
            parser.error(f"missing preprocessing asset: {path}")

    fixtures = {case["id"]: case for case in json.loads(args.fixtures.read_text(encoding="utf-8"))}
    for case_id, expected in EXPECTED_TEXT.items():
        if fixtures[case_id]["text"] != expected:
            parser.error(f"fixture text changed for {case_id}")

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
    converter = G2PWConverter(
        model_dir=str(args.g2pw_model.resolve()),
        model_source=str(args.bert_tokenizer.resolve()),
    )
    converter.num_workers = 0  # g2pw 0.1.2 treats constructor num_workers=0 as false.
    prompt_speech_16k = load_wav(str(prompt_audio), 16000)
    prompt_normalized = cosyvoice.frontend.text_normalize_new(PROMPT_TEXT, split=False)
    prompt_model_text = get_bopomofo_rare(prompt_normalized, converter)
    tokenizer = cosyvoice.frontend.tokenizer
    allowed_special = cosyvoice.frontend.allowed_special

    case_inputs = {}
    for case_id in EXPECTED_TEXT:
        original = fixtures[case_id]["text"]
        normalized = cosyvoice.frontend.text_normalize_new(original, split=False)
        if normalized != original:
            raise RuntimeError(f"baseline normalization changed for {case_id}")
        annotated = annotate(normalized, case_id)
        a_model_text = get_bopomofo_rare(normalized, converter)
        b_model_text = get_bopomofo_rare(annotated, converter)
        if a_model_text != original or b_model_text != annotated:
            raise RuntimeError(f"unexpected final model text for {case_id}")
        case_inputs[case_id] = {
            "original_text": original,
            "normalized_text": normalized,
            "A": {"pre_g2pw_text": normalized, "model_text": a_model_text,
                  "text_token_ids": tokenizer.encode(a_model_text, allowed_special=allowed_special)},
            "B": {"pre_g2pw_text": annotated, "model_text": b_model_text,
                  "text_token_ids": tokenizer.encode(b_model_text, allowed_special=allowed_special)},
        }

    raw_dir = output / "raw"
    blind_dir = output / "blind"
    raw_dir.mkdir(parents=True)
    blind_dir.mkdir()
    runs = []
    for case_id in EXPECTED_TEXT:
        for repetition, seed in enumerate(SEEDS, start=1):
            for group in ("A", "B"):
                # Reuse the same seed for each paired A/B trial, with three
                # fixed seeds to expose sampling variation within each group.
                random.seed(seed)
                np.random.seed(seed)
                torch.manual_seed(seed)
                model_text = case_inputs[case_id][group]["model_text"]
                speech = cosyvoice.inference_zero_shot_no_normalize(
                    model_text, prompt_model_text, prompt_speech_16k
                )["tts_speech"]
                wav = raw_dir / f"{case_id}_{group}_r{repetition}.wav"
                torchaudio.save(str(wav), speech, 22050)
                info = sf.info(str(wav))
                if info.samplerate != 22050 or info.channels != 1 or info.frames == 0:
                    raise RuntimeError(f"invalid WAV output: {wav}: {info}")
                runs.append({
                    "case_id": case_id, "group": group, "repetition": repetition, "seed": seed,
                    "raw_file": str(wav.relative_to(output)), "sha256": sha256(wav),
                    "sample_rate": info.samplerate, "channels": info.channels,
                    "subtype": info.subtype, "frames": info.frames,
                })
                print(f"generated {case_id} {group} r{repetition} seed={seed}", flush=True)

    # Blind filenames and list order disclose neither group nor repetition.
    blind_entries = []
    answer_key = []
    for run in runs:
        blind_name = f"clip-{uuid.uuid4().hex[:12]}.wav"
        shutil.copyfile(output / run["raw_file"], blind_dir / blind_name)
        blind_entries.append({
            "file": blind_name, "case_id": run["case_id"],
            "text": case_inputs[run["case_id"]]["original_text"], "sha256": run["sha256"],
        })
        answer_key.append({"file": blind_name, **run})
    random.SystemRandom().shuffle(blind_entries)
    (blind_dir / "manifest.json").write_text(
        json.dumps({"purpose": "P0-B2-R2 blind listening", "clips": blind_entries}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (output / "answer_key.json").write_text(
        json.dumps({"hold_until_blind_ratings_complete": True, "clips": answer_key}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    full_manifest = {
        "baseline_head": "a234d681aa213e264b2b4bd1c99cffebc4b895a4",
        "model_repo": "MediaTek-Research/BreezyVoice", "model_revision": MODEL_REVISION,
        "model_files_sha256": {name: sha256(model / name) for name in MODEL_FILES},
        "source_revision": SOURCE_REVISION, "fixture_sha256": sha256(args.fixtures),
        "prompt_audio": str(prompt_audio), "prompt_audio_sha256": PROMPT_SHA256,
        "prompt_text": PROMPT_TEXT, "prompt_model_text": prompt_model_text,
        "prompt_text_token_ids": tokenizer.encode(prompt_model_text, allowed_special=allowed_special),
        "seed_schedule": list(SEEDS), "speed": "upstream default; no speed parameter or post-processing",
        "normalization": "same identity fallback as P0-B2; B marks inserted after normalization",
        "case_inputs": case_inputs, "runs": runs,
    }
    (output / "run_manifest.json").write_text(
        json.dumps(full_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"completed {len(runs)} runs; blind clips: {blind_dir}", flush=True)


if __name__ == "__main__":
    main()
