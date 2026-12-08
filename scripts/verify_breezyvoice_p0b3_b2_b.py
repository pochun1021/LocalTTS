"""Single-case CPU/MPS compatibility probe for the fixed P0-B3 B1 pipeline.

Run with PYTORCH_ENABLE_MPS_FALLBACK=0 for native MPS evidence. Results are
written on failure as well as success. This experiment does not edit upstream.
"""

import argparse
import hashlib
import json
import os
import platform
import random
import resource
import subprocess
import sys
import time
import traceback
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/breezyvoice_p0b2_r4.json"
PLAN = ROOT / "docs/evaluations/breezyvoice-p0b3-b1-tn-confirm.json"
BASELINE = "b9a1a64cef11529495206c0152941107afc81903"
CASE_ID = "tw_terms"
RATE = 22050


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=("cpu", "mps"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--diagnostic-fallback", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip() != BASELINE:
        raise RuntimeError("baseline HEAD changed")
    expected_fallback = "1" if args.diagnostic_fallback else "0"
    if os.environ.get("PYTORCH_ENABLE_MPS_FALLBACK") != expected_fallback:
        raise RuntimeError(f"set PYTORCH_ENABLE_MPS_FALLBACK={expected_fallback}")
    if args.diagnostic_fallback and args.device != "mps":
        raise RuntimeError("fallback diagnosis requires MPS")

    source = ROOT / "models/breezyvoice-p0b2/source"
    model = ROOT / "models/breezyvoice-p0b2/checkpoint"
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    case = next(row for row in fixture if row["id"] == CASE_ID)
    row = next(row for row in plan["rows"] if row["id"] == CASE_ID)
    if len(fixture) != 16 or len(plan["rows"]) != 16 or (case["text"], row["seed"]) != (row["original_subtitle"], 1986):
        raise RuntimeError("fixture or TN plan changed")
    from generate_breezyvoice_p0b2 import PROMPT_TEXT, install_identity_normalizer
    from generate_breezyvoice_p0b2_r2 import MODEL_FILES, PROMPT_SHA256, SOURCE_REVISION
    if subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip() != SOURCE_REVISION:
        raise RuntimeError("upstream source revision changed")
    prompt_audio = source / "data/example.wav"
    model_hashes = {name: digest(model / name) for name in MODEL_FILES}
    prior = json.loads((ROOT / "docs/evaluations/breezyvoice-p0b3-b1-audio/manifest.json").read_text())
    if model_hashes != prior["model_files_sha256"] or digest(prompt_audio) != PROMPT_SHA256:
        raise RuntimeError("model or reference voice changed")
    if digest(FIXTURE) != plan["fixture_sha256"] or plan["baseline_head"] != prior["baseline_head"]:
        raise RuntimeError("fixture or TN baseline changed")

    install_identity_normalizer()
    sys.path[:0] = [str(source), str(source / "third_party/Matcha-TTS")]
    import numpy as np
    import soundfile as sf
    import torch
    import torchaudio
    from cosyvoice.utils.file_utils import load_wav
    from g2pw import G2PWConverter
    import single_inference

    if torch.__version__ != "2.3.1":
        raise RuntimeError(f"unexpected PyTorch {torch.__version__}")
    if args.device == "mps" and not torch.backends.mps.is_available():
        raise RuntimeError("MPS unavailable in this process")
    device = torch.device(args.device)
    evidence = {
        "baseline_head": BASELINE, "case": case, "tn_row": row,
        "fixture_sha256": digest(FIXTURE), "tn_plan_sha256": digest(PLAN),
        "source_revision": SOURCE_REVISION, "source_file_sha256": digest(source / "single_inference.py"),
        "model_files_sha256": model_hashes, "prompt_audio_sha256": PROMPT_SHA256,
        "torch": torch.__version__, "python": sys.executable, "platform": platform.platform(),
        "requested_device": args.device, "mps_fallback": os.environ.get("PYTORCH_ENABLE_MPS_FALLBACK"),
        "stages": [], "transfers": [
            {"boundary": "frontend_to_model", "from": "cpu", "to": args.device,
             "mechanism": "CosyVoiceModel.inference input .to(self.device)"},
            {"boundary": "model_load", "from": "checkpoint", "to": args.device,
             "mechanism": "torch.load(map_location=device), then module.to(device)"},
        ], "status": "RUNNING",
    }

    def sync():
        if device.type == "mps":
            torch.mps.synchronize()

    def memory():
        result = {"peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
        if device.type == "mps":
            result.update(mps_allocated_bytes=torch.mps.current_allocated_memory(),
                          mps_driver_bytes=torch.mps.driver_allocated_memory())
        return result

    def tensors(value, prefix=""):
        if isinstance(value, torch.Tensor):
            return [{"name": prefix, "device": str(value.device), "dtype": str(value.dtype), "shape": list(value.shape)}]
        if isinstance(value, dict):
            return [item for key, child in value.items() for item in tensors(child, f"{prefix}.{key}")]
        if isinstance(value, (tuple, list)):
            return [item for i, child in enumerate(value) for item in tensors(child, f"{prefix}[{i}]")]
        return []

    def stage(name, fn, inputs=None):
        sync()
        before = memory()
        start = time.perf_counter_ns()
        entry = {"name": name, "inputs": tensors(inputs), "memory_before": before}
        try:
            result = fn()
            sync()
            entry.update(status="PASS", elapsed_ms=(time.perf_counter_ns() - start) / 1e6,
                         memory_after=memory(), outputs=tensors(result))
            return result
        except Exception:
            entry.update(status="FAIL", elapsed_ms=(time.perf_counter_ns() - start) / 1e6,
                         memory_after=memory(), traceback=traceback.format_exc())
            raise
        finally:
            evidence["stages"].append(entry)

    class SelectedDeviceModel(single_inference.CosyVoiceModel):
        def __init__(self, llm, flow, hift):
            self.device = device
            self.llm, self.flow, self.hift = llm, flow, hift

        def load(self, llm_model, flow_model, hift_model):
            for name, path in (("llm", llm_model), ("flow", flow_model), ("hift", hift_model)):
                module = getattr(self, name)
                def load_one():
                    module.load_state_dict(torch.load(path, map_location=device))
                    module.to(device).eval()
                    return next(module.parameters())
                stage(f"load_{name}", load_one)

    single_inference.CosyVoiceModel = SelectedDeviceModel
    try:
        cosyvoice = stage("construct_and_load", lambda: single_inference.CustomCosyVoice(str(model)))
        converter = stage("g2pw_init", lambda: G2PWConverter(
            model_dir=str(ROOT / "models/breezyvoice-p0b2/G2PWModel"),
            model_source=str(ROOT / "models/breezyvoice-p0b2/bert-base-chinese")))
        converter.num_workers = 0
        prompt_speech_16k = stage("prompt_wav", lambda: load_wav(str(prompt_audio), 16000))
        prompt_model_text = stage("prompt_text", lambda: single_inference.get_bopomofo_rare(
            cosyvoice.frontend.text_normalize_new(PROMPT_TEXT, split=False), converter))
        model_text = stage("text_frontend", lambda: single_inference.get_bopomofo_rare(
            cosyvoice.frontend.text_normalize_new(row["tts_derived_input"], split=False), converter))
        evidence.update(prompt_text=PROMPT_TEXT, prompt_model_text=prompt_model_text, model_text=model_text)
        for name in ("llm", "flow", "hift"):
            module = getattr(cosyvoice.model, name)
            original = module.inference
            def wrap(*a, _name=name, _fn=original, **kw):
                return stage(_name, lambda: _fn(*a, **kw), {"args": a, "kwargs": kw})
            module.inference = wrap
        random.seed(row["seed"])
        np.random.seed(row["seed"])
        torch.manual_seed(row["seed"])
        speech = stage("inference_total", lambda: cosyvoice.inference_zero_shot_no_normalize(
            model_text, prompt_model_text, prompt_speech_16k)["tts_speech"])
        evidence["transfers"].append({"boundary": "hift_to_wav", "from": args.device,
                                      "to": str(speech.device), "mechanism": "CosyVoiceModel.inference output .cpu()"})
        wav = args.output.with_suffix(".wav")
        if wav.exists():
            raise FileExistsError(wav)
        stage("wav_write", lambda: torchaudio.save(str(wav), speech, RATE), speech)
        data, sample_rate = sf.read(wav, always_2d=True)
        evidence["wav"] = {"path": str(wav), "sha256": digest(wav), "sample_rate": sample_rate,
                           "frames": len(data), "channels": data.shape[1], "duration_seconds": len(data) / sample_rate,
                           "finite": bool(np.isfinite(data).all()), "peak_abs": float(np.max(np.abs(data))),
                           "format": sf.info(wav).format, "subtype": sf.info(wav).subtype}
        valid_wav = (sample_rate == RATE and len(data) > 0 and
                                           evidence["wav"]["finite"] and evidence["wav"]["peak_abs"] > 0 and
                                           evidence["wav"]["format"] == "WAV")
        evidence["status"] = ("FALLBACK_DIAGNOSTIC" if args.diagnostic_fallback else "PASS") if valid_wav else "FAIL"
    except Exception:
        evidence["status"] = "FAIL"
        evidence["traceback"] = traceback.format_exc()
    finally:
        args.output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": evidence["status"], "output": str(args.output),
                      "stages": [(s["name"], s["status"]) for s in evidence["stages"]]}, ensure_ascii=False))
    if evidence["status"] not in ("PASS", "FALLBACK_DIAGNOSTIC"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
