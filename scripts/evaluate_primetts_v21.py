"""PrimeTTS v2.1 CPU feasibility probe; saves untouched float32 model output WAVs."""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import resource
import socket
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "models" / "primetts-v2.1"
MODEL = ASSETS / "PrimeTTS" / "v21_mbistft_16k" / "primetts_v21_3voice.onnx"
CASES = ROOT / "tests" / "fixtures" / "tts_zh_tw_cases.json"
SRT = ROOT / "tests" / "fixtures" / "tts_zh_tw.srt"
EXPECTED_MODEL_SHA256 = "0cf64ad010a9b92201222533900ece31562a0181e7a8e435e5de83b3d72b4bdf"
SAMPLE_RATE = 16000
SPEEDS = (0.8, 1.0, 1.25, 1.5)
SPEED_CASES = {"srt_tight", "mixed_brand"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def peak_rss_bytes() -> int:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(peak if sys.platform == "darwin" else peak * 1024)


def leading_trailing_silence(wav, np):
    """Heuristic based on 10 ms RMS frames; not an acceptance threshold."""
    if not len(wav):
        return None, None, None
    peak = float(np.max(np.abs(wav)))
    threshold = max(0.001, peak * 0.02)
    frame = 160
    rms = [
        float(np.sqrt(np.mean(np.square(wav[i:i + frame], dtype=np.float64))))
        for i in range(0, len(wav), frame)
    ]
    active = [i for i, value in enumerate(rms) if value > threshold]
    if not active:
        return len(wav) / SAMPLE_RATE, len(wav) / SAMPLE_RATE, threshold
    leading = active[0] * frame / SAMPLE_RATE
    trailing = max(0, len(wav) - (active[-1] + 1) * frame) / SAMPLE_RATE
    return leading, trailing, threshold


def deny_network(attempts: list[str]) -> None:
    def blocked_connect(self, address):
        attempts.append(str(address))
        raise OSError(f"Offline probe blocked network connection to {address}")

    def blocked_connect_ex(self, address):
        return blocked_connect(self, address)

    def blocked_create_connection(address, *args, **kwargs):
        attempts.append(str(address))
        raise OSError(f"Offline probe blocked network connection to {address}")

    socket.socket.connect = blocked_connect
    socket.socket.connect_ex = blocked_connect_ex
    socket.create_connection = blocked_create_connection


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="New output directory under ignored outputs/")
    parser.add_argument("--offline", action="store_true", help="Deny outbound socket connections during inference")
    parser.add_argument("--smoke", action="store_true", help="Only short Chinese and mixed-language cases")
    parser.add_argument("--g2pw-workers", type=int, default=2, choices=(0, 2),
                        help="g2pW DataLoader workers: upstream default 2, or single-process 0")
    parser.add_argument("--speaker-id", type=int, default=0, choices=(0, 1, 2),
                        help="PrimeTTS v2.1 speaker: 0 Xinran, 1 Anchen, 2 Bowen")
    args = parser.parse_args()
    output = args.output.resolve()
    if ROOT / "outputs" not in output.parents:
        parser.error("--output must be beneath repository outputs/")
    if not MODEL.is_file() or not (ASSETS / "G2PWModel" / "version").is_file():
        parser.error("Assets missing; run scripts/prepare_primetts_v21.py first")
    if sha256(MODEL) != EXPECTED_MODEL_SHA256:
        parser.error("PrimeTTS model SHA256 mismatch")
    output.mkdir(parents=True, exist_ok=False)
    attempts: list[str] = []
    os.environ["HF_HOME"] = str(ASSETS / "hf")
    os.environ["NLTK_DATA"] = str(ASSETS / "nltk_data")
    if args.offline:
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        deny_network(attempts)
    # g2pw's default model_dir is relative to cwd, not the source file.
    os.chdir(ASSETS)
    sys.path.insert(0, str(ASSETS / "PrimeTTS" / "scripts"))
    import numpy as np
    import onnxruntime as ort
    import soundfile as sf
    import frontend_bopomofo as frontend

    manifest = json.loads((ASSETS / "asset_manifest.json").read_text(encoding="utf-8"))
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    if args.smoke:
        cases = [item for item in cases if item["id"] in {"tw_daily", "mixed_brand"}]
    settings = ort.SessionOptions()
    settings.intra_op_num_threads = 4
    settings.inter_op_num_threads = 1
    settings.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    model_start = time.perf_counter()
    session = ort.InferenceSession(str(MODEL), sess_options=settings, providers=["CPUExecutionProvider"])
    load_seconds = time.perf_counter() - model_start
    if session.get_providers() != ["CPUExecutionProvider"]:
        raise RuntimeError(f"Unexpected execution provider: {session.get_providers()}")
    frontend_start = time.perf_counter()
    frontend._lazy()
    frontend._g2pw.num_workers = args.g2pw_workers
    frontend.text_to_ids("你好。")
    frontend_init_seconds = time.perf_counter() - frontend_start
    results = []
    for item in cases:
        speeds = (1.0,) if args.smoke or item["id"] not in SPEED_CASES else SPEEDS
        for speed in speeds:
            record = {
                "id": item["id"], "category": item["category"], "text": item["text"],
                "subtitle_seconds": item["subtitle_seconds"], "speed_parameter": speed,
                "length_scale_input": 1.0 / speed, "speaker_id": args.speaker_id,
            }
            try:
                front_start = time.perf_counter()
                phones = frontend.text_to_ids(item["text"])
                frontend_seconds = time.perf_counter() - front_start
                blank = lambda values: np.array(
                    [[0] + [part for value in values for part in (value, 0)]], dtype=np.int64
                )
                feeds = {
                    "x": blank(phones["phone_ids"]),
                    "tone": blank(phones["tone_ids"]),
                    "lang": blank(phones["lang_ids"]),
                    "x_lengths": np.array([2 * len(phones["phone_ids"]) + 1], dtype=np.int64),
                    "sid": np.array([args.speaker_id], dtype=np.int64),
                    "noise_scale": np.array([0.667], dtype=np.float32),
                    "length_scale": np.array([1.0 / speed], dtype=np.float32),
                }
                infer_start = time.perf_counter()
                wav = np.asarray(session.run(None, feeds)[0], dtype=np.float32).reshape(-1)
                inference_seconds = time.perf_counter() - infer_start
                if not len(wav) or not np.isfinite(wav).all():
                    raise ValueError("Empty or non-finite model output")
                filename = f"{item['id']}_speed-{speed:g}.wav"
                sf.write(output / filename, wav, SAMPLE_RATE, subtype="FLOAT")
                audio_seconds = len(wav) / SAMPLE_RATE
                leading, trailing, threshold = leading_trailing_silence(wav, np)
                generation_seconds = frontend_seconds + inference_seconds
                record.update({
                    "status": "ok", "phones": phones["phones"],
                    "frontend_seconds": frontend_seconds, "inference_seconds": inference_seconds,
                    "generation_seconds": generation_seconds,
                    "rtf": generation_seconds / audio_seconds,
                    "audio_seconds": audio_seconds, "sample_rate": SAMPLE_RATE,
                    "leading_silence_seconds": leading, "trailing_silence_seconds": trailing,
                    "silence_rms_threshold": threshold,
                    "peak_amplitude": float(np.max(np.abs(wav))),
                    "rms_amplitude": float(np.sqrt(np.mean(np.square(wav, dtype=np.float64)))),
                    "fits_subtitle_by_raw_duration": audio_seconds <= item["subtitle_seconds"],
                    "peak_rss_bytes_so_far": peak_rss_bytes(),
                    "wav": filename, "wav_sha256": sha256(output / filename),
                })
            except Exception as exc:
                record.update({"status": "error", "error": repr(exc), "traceback": traceback.format_exc()})
            results.append(record)
            print(f"{record['id']} speed={speed:g}: {record['status']}", flush=True)

    payload = {
        "model": "Luigi/PrimeTTS v2.1", "provider": session.get_providers(),
        "asset_manifest": manifest, "offline_socket_guard": args.offline,
        "g2pw_workers": args.g2pw_workers,
        "speaker_id": args.speaker_id,
        "outbound_connection_attempts": attempts,
        "environment": {
            "platform": platform.platform(), "machine": platform.machine(),
            "python": platform.python_version(),
            "package_versions": {
                name: importlib.metadata.version(name)
                for name in ("onnxruntime", "numpy", "soundfile", "g2pw", "g2p-en",
                             "cn2an", "torch", "transformers", "huggingface-hub", "nltk")
            },
        },
        "method": {
            "model_load_seconds": "InferenceSession creation, before frontend initialization",
            "generation_seconds": "frontend text_to_ids + ONNX session.run; excludes WAV write",
            "rtf": "generation_seconds / raw model audio_seconds",
            "peak_rss_bytes": "resource.getrusage process high-water mark; includes imports and all prior cases",
            "silence": "10 ms RMS frames; active if RMS > max(0.001, 2% of peak absolute amplitude)",
            "wav": "unmodified ONNX float samples, 16 kHz mono, IEEE float32 WAV",
            "offline": "HF/Transformers offline flags plus outbound socket guard, not OS-level network isolation",
        },
        "model_load_seconds": load_seconds,
        "frontend_init_seconds": frontend_init_seconds,
        "peak_rss_bytes": peak_rss_bytes(),
        "case_file_sha256": sha256(CASES), "srt_file_sha256": sha256(SRT),
        "script_sha256": sha256(Path(__file__)),
        "results": results,
    }
    (output / "metrics.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"metrics: {output / 'metrics.json'}")
    return 0 if all(item["status"] == "ok" for item in results) and not attempts else 1


if __name__ == "__main__":
    raise SystemExit(main())
