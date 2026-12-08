"""Generate a small BreezyVoice accent listening set; no performance tests."""

import argparse
import hashlib
import json
import sys
import types
from pathlib import Path


CASE_IDS = (
    "tw_daily",
    "tw_terms",
    "poly_bank",
    "poly_weight",
    "srt_short",
    "srt_tight",
)
PROMPT_TEXT = (
    "在密碼學中，加密是將明文資訊改變為難以讀取的密文內容，使之不可讀的方法。"
    "只有擁有解密方法的對象，經由解密過程，才能將密文還原為正常可讀的內容。"
)


def install_identity_normalizer():
    # Upstream falls back to WeTextProcessing when Linux-only ttsfrd is absent.
    # WeTextProcessing needs Pynini/OpenFst, unavailable on this macOS host.
    # These six cases contain no digits; keep their original text for the
    # acoustic accent check and make this deviation explicit in the report.
    class IdentityNormalizer:
        def __init__(self, *args, **kwargs):
            pass

        def normalize(self, text):
            return text

    for name in ("tn", "tn.chinese", "tn.chinese.normalizer", "tn.english", "tn.english.normalizer"):
        sys.modules[name] = types.ModuleType(name)
    sys.modules["tn.chinese.normalizer"].Normalizer = IdentityNormalizer
    sys.modules["tn.english.normalizer"].Normalizer = IdentityNormalizer


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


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
    for path in (source / "single_inference.py", model / "cosyvoice.yaml", prompt_audio,
                 args.g2pw_model / "version", args.bert_tokenizer / "vocab.txt"):
        if not path.is_file():
            parser.error(f"missing asset: {path}")
    if output.exists() and any(output.iterdir()):
        parser.error(f"output directory is not empty: {output}")

    cases = {case["id"]: case for case in json.loads(args.fixtures.read_text(encoding="utf-8"))}
    selected = [cases[case_id] for case_id in CASE_IDS]
    if any(char.isdigit() for case in selected for char in case["text"]):
        parser.error("selected cases must not contain digits with identity normalization")

    install_identity_normalizer()
    sys.path[:0] = [str(source), str(source / "third_party/Matcha-TTS")]
    from g2pw import G2PWConverter
    from single_inference import CustomCosyVoice, single_inference
    import soundfile as sf

    model_instance = CustomCosyVoice(str(model))
    converter = G2PWConverter(
        model_dir=str(args.g2pw_model.resolve()),
        model_source=str(args.bert_tokenizer.resolve()),
    )
    # g2pw 0.1.2 treats constructor num_workers=0 as false and restores its
    # default of 2. Set the instance after initialization to avoid macOS
    # DataLoader child processes in this one-off listening run.
    converter.num_workers = 0
    output.mkdir(parents=True, exist_ok=True)
    records = []
    for case in selected:
        wav = output / f"{case['id']}.wav"
        single_inference(str(prompt_audio), case["text"], str(wav), model_instance, converter, PROMPT_TEXT)
        info = sf.info(str(wav))
        if info.samplerate != 22050 or info.channels != 1 or info.frames == 0:
            raise RuntimeError(f"unexpected WAV format: {wav}: {info}")
        records.append({"id": case["id"], "category": case["category"], "text": case["text"],
                        "file": wav.name, "sample_rate": info.samplerate, "channels": info.channels,
                        "frames": info.frames, "sha256": sha256(wav)})
    manifest = {
        "model_repo": "MediaTek-Research/BreezyVoice",
        "model_revision": "e33b502e0ac21c16b0ee0d00df66ac3fa737393d",
        "source_revision": "d592c9d3e8927a0f53f68616387060dcd32a05ea",
        "speed": "upstream default; no speed parameter or post-processing",
        "text_normalization": "identity fallback for macOS; no digit-containing cases",
        "prompt_audio": str(prompt_audio), "prompt_audio_sha256": sha256(prompt_audio),
        "prompt_text": PROMPT_TEXT, "fixture": str(args.fixtures), "cases": records,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {len(records)} WAV files in {output}")


if __name__ == "__main__":
    main()
