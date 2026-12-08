"""Run local Web UI or collect Windows smoke/benchmark/SRT evidence."""

import argparse
import hashlib
import json
import os
import platform
import sys
import time
import traceback
import wave
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def memory_bytes():
    if sys.platform == "win32":
        from verify_breezyvoice_p0b3_b2_d import windows_memory
        return windows_memory()["peak_working_set_bytes"]
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def wav_record(path, data):
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(data.sample_rate)
        output.writeframes(data.pcm)
    with wave.open(str(path), "rb") as check:
        frames, rate = check.getnframes(), check.getframerate()
    if not frames or rate != 22050 or not any(data.pcm):
        raise RuntimeError("WAV 音訊完整性檢查失敗")
    return {"path": str(path), "frames": frames, "sample_rate": rate,
            "duration_seconds": frames / rate, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("serve", "smoke", "benchmark", "srt"))
    parser.add_argument("--assets", type=Path, default=ROOT / "models/breezyvoice-p0b2")
    parser.add_argument("--device", choices=("auto", "cuda:0", "cpu"), default="auto")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--input", type=Path, default=ROOT / "tests/fixtures/tts_zh_tw_mvp.srt")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--experimental-candidate", action="store_true",
                        help="explicitly use the unapproved BreezyVoice candidate in the Web UI")
    args = parser.parse_args()
    if args.mode == "serve" and not args.experimental_candidate:
        parser.error("目前沒有經人工核准的台灣華語預設聲音；技術驗證請明確指定 --experimental-candidate")
    if args.mode != "serve" and args.output is None:
        parser.error("smoke、benchmark、srt 需要 --output JSON 路徑")
    if args.output and (args.output.exists() or args.output.with_suffix(".wav").exists()):
        parser.error("拒絕覆寫現有結果")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
    evidence = {"status": "RUNNING", "mode": args.mode, "requested_device": args.device,
                "platform": platform.platform(), "python": sys.version, "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "rows": []}
    try:
        from localtts.breezyvoice import AutoFallback, BreezyVoice
        from localtts.core import parse_srt, render
        if args.mode == "serve":
            from localtts.web import LazyEngine, serve
            factory = lambda: (AutoFallback(args.assets) if args.device == "auto"
                               else BreezyVoice(args.assets, args.device))
            serve(LazyEngine(factory), args.port)
            return
        started = time.perf_counter()
        engine = AutoFallback(args.assets) if args.device == "auto" else BreezyVoice(args.assets, args.device)
        evidence["load_seconds"] = time.perf_counter() - started
        evidence["actual_device"] = engine.device
        evidence["components"] = engine.components
        import torch
        evidence["torch"] = torch.__version__
        evidence["torch_cuda_build"] = torch.version.cuda
        if torch.cuda.is_available():
            import subprocess
            try:
                driver = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total",
                                         "--format=csv,noheader,nounits"], capture_output=True, text=True, check=False)
                driver_info = {"returncode": driver.returncode, "stdout": driver.stdout, "stderr": driver.stderr}
            except FileNotFoundError:
                driver_info = {"error": "nvidia-smi not found"}
            evidence["cuda_hardware"] = {"device_name": torch.cuda.get_device_name(0),
                                         "compute_capability": torch.cuda.get_device_capability(0),
                                         "torch_arch_list": torch.cuda.get_arch_list(),
                                         "nvidia_smi": driver_info}
        if args.mode == "smoke":
            cases = json.loads((ROOT / "tests/fixtures/breezyvoice_p0b2_r4.json").read_text(encoding="utf-8"))
            selected = [row for row in cases if row["id"] == "tw_terms"]
        elif args.mode == "benchmark":
            selected = json.loads((ROOT / "tests/fixtures/breezyvoice_p0b2_r4.json").read_text(encoding="utf-8"))
            if len(selected) != 16 or len({row["id"] for row in selected}) != 16:
                raise RuntimeError("16 句 fixture 不完整")
        else:
            selected = []
        for index, case in enumerate(selected):
            started = time.perf_counter()
            import random
            import numpy as np
            import torch
            random.seed(1986 + index)
            np.random.seed(1986 + index)
            torch.manual_seed(1986 + index)
            audio = engine.synthesize(case["text"])
            seconds = time.perf_counter() - started
            wav = args.output.parent / f"{args.output.stem}-{case['id']}.wav"
            detail = wav_record(wav, audio)
            evidence["rows"].append({"id": case["id"], "text": case["text"], "generation_seconds": seconds,
                                     "rtf": seconds / detail["duration_seconds"], "wav": detail,
                                     "peak_ram_bytes": memory_bytes(),
                                     "peak_vram_bytes": (torch.cuda.max_memory_allocated()
                                                         if engine.device.startswith("cuda") else None)})
            print(f"{case['id']}: RTF {evidence['rows'][-1]['rtf']:.3f}", flush=True)
        if args.mode == "srt":
            cues = parse_srt(args.input.read_bytes())
            started = time.perf_counter()
            wav, report = render(cues, engine)
            evidence["generation_seconds"] = time.perf_counter() - started
            evidence["timeline"] = report
            evidence["input_sha256"] = hashlib.sha256(args.input.read_bytes()).hexdigest()
            evidence["peak_ram_bytes"] = memory_bytes()
            import torch
            evidence["peak_vram_bytes"] = (torch.cuda.max_memory_allocated()
                                           if engine.device.startswith("cuda") else None)
            if wav is None:
                raise RuntimeError("SRT 生成失敗；詳見 timeline.errors / overflows")
            path = args.output.with_suffix(".wav")
            path.write_bytes(wav)
            with wave.open(str(path), "rb") as check:
                evidence["wav"] = {"path": str(path), "frames": check.getnframes(),
                                   "sample_rate": check.getframerate(),
                                   "sha256": hashlib.sha256(wav).hexdigest()}
        evidence["device_events"] = engine.events
        evidence["status"] = "PASS"
    except BaseException as exc:
        evidence["status"] = "INTERRUPTED" if isinstance(exc, KeyboardInterrupt) else "FAIL"
        evidence["traceback"] = traceback.format_exc()
        if "engine" in locals():
            evidence["device_events"] = engine.events
    finally:
        if args.output:
            if "engine" in locals():
                evidence["actual_device"] = engine.device
                evidence["components"] = engine.components
                evidence["device_events"] = engine.events
            args.output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"{evidence['status']}: {args.output}", flush=True)
    if evidence["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
