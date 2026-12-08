"""Benchmark the fixed 16-case R4 pipeline in separate TN and TTS Pythons.

Run `tn` with the A1 Conda Python, then `tts` with the existing BreezyVoice
Python. Both commands refuse to overwrite results. Times are monotonic wall
times in milliseconds; macOS ru_maxrss is reported in bytes.
"""

import argparse
import hashlib
import importlib.metadata
import json
import platform
import random
import re
import resource
import subprocess
import sys
import time
from pathlib import Path


START_NS = time.perf_counter_ns()
BASELINE_HEAD = "56be0a20f1e9c24645626fba7f12fbb2eac4590b"
FIXTURE = Path("tests/fixtures/breezyvoice_p0b2_r4.json")
FIXTURE_SHA256 = "eb2258f295a41a5fbefbf56b36918675d78338aa40671e1f5750b0d814ca943b"
SEEDS = tuple(range(1986, 2002))
RATE = 22050


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ms(start):
    return (time.perf_counter_ns() - start) / 1_000_000


def resources():
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return {"peak_rss_bytes": usage.ru_maxrss, "user_cpu_seconds": usage.ru_utime,
            "system_cpu_seconds": usage.ru_stime}


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def common():
    if subprocess.run(["git", "merge-base", "--is-ancestor", BASELINE_HEAD, "HEAD"], check=False).returncode:
        raise RuntimeError("B1 baseline is not an ancestor of HEAD")
    if digest(FIXTURE) != FIXTURE_SHA256:
        raise RuntimeError("R4 fixture changed")
    cases = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if len(cases) != 16 or len({item["id"] for item in cases}) != 16:
        raise RuntimeError("expected the fixed 16 R4 cases")
    return cases


def tn(args):
    if args.output.exists():
        raise FileExistsError(args.output)
    cases = common()
    from verify_breezyvoice_p0b3_a2 import adapt

    versions = {name: importlib.metadata.version(name) for name in ("WeTextProcessing", "pynini", "Cython")}
    if versions != {"WeTextProcessing": "1.0.3", "pynini": "2.1.5", "Cython": "0.29.37"}:
        raise RuntimeError(f"TN environment changed: {versions}")
    start = time.perf_counter_ns()
    from tn.chinese.normalizer import Normalizer
    import_ms = ms(start)
    start = time.perf_counter_ns()
    options = {"remove_erhua": False, "full_to_half": False, "traditional_to_simple": False}
    normalizer = Normalizer(cache_dir=str(args.cache_dir), **options)
    normalizer_init_ms = ms(start)
    rows = []
    for case, seed in zip(cases, SEEDS):
        start = time.perf_counter_ns()
        derived, terms = adapt(case["text"], normalizer)
        tn_ms = ms(start)
        rows.append({"id": case["id"], "category": case["category"],
                     "original_subtitle": case["text"], "tts_derived_input": derived,
                     "protected_terms": terms, "seed": seed, "tn_ms": tn_ms,
                     "rss_high_water_bytes": resources()["peak_rss_bytes"]})
    result = {"baseline_head": BASELINE_HEAD, "fixture_sha256": FIXTURE_SHA256,
              "python": sys.executable, "python_version": platform.python_version(),
              "versions": versions, "options": options, "cache_dir": str(args.cache_dir),
              "timings_ms": {"module_import": import_ms, "normalizer_init": normalizer_init_ms,
                             "process_until_output": ms(START_NS)},
              "resources": resources(), "rows": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    save(args.output, result)
    print(f"TN: {len(rows)} cases, init={normalizer_init_ms:.3f} ms, peak={result['resources']['peak_rss_bytes']} B", flush=True)


def tts(args):
    if args.output.exists():
        raise FileExistsError(args.output)
    cases = common()
    plan = json.loads(args.tn_plan.read_text(encoding="utf-8"))
    if plan["baseline_head"] != BASELINE_HEAD or plan["fixture_sha256"] != FIXTURE_SHA256:
        raise RuntimeError("TN plan baseline or fixture mismatch")
    if len(plan["rows"]) != 16 or any((a["id"], a["text"], seed) !=
                                       (b["id"], b["original_subtitle"], b["seed"])
                                       for a, b, seed in zip(cases, plan["rows"], SEEDS)):
        raise RuntimeError("TN plan cases changed")
    from generate_breezyvoice_p0b2 import PROMPT_TEXT, install_identity_normalizer
    from generate_breezyvoice_p0b2_r2 import MODEL_FILES, PROMPT_SHA256, SOURCE_REVISION

    source, model = args.source.resolve(), args.model.resolve()
    if subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip() != SOURCE_REVISION:
        raise RuntimeError("BreezyVoice source revision changed")
    prompt_audio = source / "data/example.wav"
    if digest(prompt_audio) != PROMPT_SHA256:
        raise RuntimeError("reference voice changed")
    prior = json.loads(Path("docs/evaluations/breezyvoice-p0b2-r3-results.json").read_text(encoding="utf-8"))
    model_hashes = {name: digest(model / name) for name in MODEL_FILES}
    if model_hashes != prior["model_files_sha256"]:
        raise RuntimeError("model files changed")
    install_identity_normalizer()
    sys.path[:0] = [str(source), str(source / "third_party/Matcha-TTS")]
    start = time.perf_counter_ns()
    import numpy as np
    import soundfile as sf
    import torch
    import torchaudio
    from cosyvoice.utils.file_utils import load_wav
    from g2pw import G2PWConverter
    from single_inference import CustomCosyVoice, get_bopomofo_rare
    model_import_ms = ms(start)
    start = time.perf_counter_ns()
    cosyvoice = CustomCosyVoice(str(model))
    model_load_ms = ms(start)
    start = time.perf_counter_ns()
    converter = G2PWConverter(model_dir=str(args.g2pw_model.resolve()), model_source=str(args.bert_tokenizer.resolve()))
    converter.num_workers = 0
    converter_init_ms = ms(start)
    start = time.perf_counter_ns()
    prompt_speech_16k = load_wav(str(prompt_audio), 16000)
    prompt_model_text = get_bopomofo_rare(cosyvoice.frontend.text_normalize_new(PROMPT_TEXT, split=False), converter)
    prompt_prep_ms = ms(start)
    setup_ms = ms(START_NS)
    args.output.mkdir(parents=True)
    manifest = {"baseline_head": BASELINE_HEAD, "fixture_sha256": FIXTURE_SHA256,
                "tn_plan_sha256": digest(args.tn_plan), "source_revision": SOURCE_REVISION,
                "model_files_sha256": model_hashes, "prompt_audio_sha256": PROMPT_SHA256,
                "prompt_text": PROMPT_TEXT, "prompt_model_text": prompt_model_text,
                "speed": "upstream default; no speed parameter or post-processing",
                "python": sys.executable, "python_version": platform.python_version(),
                "versions": {"torch": torch.__version__, "numpy": np.__version__, "soundfile": sf.__version__},
                "setup_timings_ms": {"imports": model_import_ms, "model_load": model_load_ms,
                                     "g2pw_converter_init": converter_init_ms, "reference_prompt_prep": prompt_prep_ms,
                                     "process_until_first_inference": setup_ms},
                "rows": [], "resources": None, "process_until_output_ms": None}
    save(args.output / "manifest.json", manifest)
    tokenizer, allowed_special = cosyvoice.frontend.tokenizer, cosyvoice.frontend.allowed_special
    for index, row in enumerate(plan["rows"]):
        start = time.perf_counter_ns()
        normalized = cosyvoice.frontend.text_normalize_new(row["tts_derived_input"], split=False)
        frontend_ms = ms(start)
        start = time.perf_counter_ns()
        model_text = get_bopomofo_rare(normalized, converter)
        g2pw_ms = ms(start)
        random.seed(row["seed"])
        np.random.seed(row["seed"])
        torch.manual_seed(row["seed"])
        start = time.perf_counter_ns()
        speech = cosyvoice.inference_zero_shot_no_normalize(model_text, prompt_model_text, prompt_speech_16k)["tts_speech"]
        inference_ms = ms(start)
        wav = args.output / f"{row['id']}.wav"
        start = time.perf_counter_ns()
        torchaudio.save(str(wav), speech, RATE)
        wav_write_ms = ms(start)
        start = time.perf_counter_ns()
        pcm, rate = sf.read(str(wav), dtype="float32", always_2d=True)
        info = sf.info(str(wav))
        verify_ms = ms(start)
        if rate != RATE or pcm.shape[1] != 1 or info.subtype != "FLOAT" or not len(pcm):
            raise RuntimeError(f"unexpected WAV format: {wav}")
        audio_seconds = len(pcm) / rate
        measured_ms = frontend_ms + g2pw_ms + inference_ms + wav_write_ms
        entry = {"id": row["id"], "category": row["category"], "seed": row["seed"],
                 "original_subtitle": row["original_subtitle"], "tts_derived_input": row["tts_derived_input"],
                 "normalized_text": normalized, "model_text": model_text,
                 "text_token_ids": tokenizer.encode(model_text, allowed_special=allowed_special),
                 "timings_ms": {"tn": row["tn_ms"], "frontend_cleanup": frontend_ms,
                                "g2pw": g2pw_ms, "tts_inference": inference_ms,
                                "wav_write": wav_write_ms, "wav_read_verify": verify_ms,
                                "warm_pipeline": row["tn_ms"] + measured_ms},
                 "audio_seconds": audio_seconds, "rtf_inference": inference_ms / 1000 / audio_seconds,
                 "rtf_warm_pipeline": (row["tn_ms"] + measured_ms) / 1000 / audio_seconds,
                 "sample_rate": rate, "channels": pcm.shape[1], "subtype": info.subtype,
                 "frames": len(pcm), "wav_sha256": digest(wav),
                 "pcm_sha256": hashlib.sha256(pcm.tobytes(order="C")).hexdigest(),
                 "rss_high_water_bytes": resources()["peak_rss_bytes"], "file": wav.name,
                 "phase": "cold_first_audio" if index == 0 else "warm_inference"}
        manifest["rows"].append(entry)
        manifest["resources"] = resources()
        manifest["process_until_output_ms"] = ms(START_NS)
        save(args.output / "manifest.json", manifest)
        print(f"B1 {index + 1}/16 {row['id']}: inference={inference_ms:.1f} ms, RTF={entry['rtf_inference']:.3f}", flush=True)


def summarize(args):
    if args.output.exists():
        raise FileExistsError(args.output)
    tn_data = json.loads(args.tn_plan.read_text(encoding="utf-8"))
    model_data = json.loads(args.manifest.read_text(encoding="utf-8"))
    tn_rows, rows = tn_data["rows"], model_data["rows"]
    if len(tn_rows) != 16 or len(rows) != 16:
        raise RuntimeError("benchmark must contain exactly 16 completed cases")
    if [x["id"] for x in tn_rows] != [x["id"] for x in rows]:
        raise RuntimeError("TN and model case order differs")
    if model_data["tn_plan_sha256"] != digest(args.tn_plan):
        raise RuntimeError("TN plan digest mismatch")

    def time_log(path):
        log = path.read_text(encoding="utf-8")
        wall = re.search(r"\b([0-9.]+) real\b", log)
        rss = re.search(r"\b(\d+)\s+maximum resident set size\b", log)
        if not wall or not rss:
            raise RuntimeError(f"incomplete /usr/bin/time -l log: {path}")
        return {"wall_seconds": float(wall.group(1)), "peak_rss_bytes": int(rss.group(1))}

    tn_process = time_log(args.tn_log)
    model_process = time_log(args.model_log)
    total_audio = sum(x["audio_seconds"] for x in rows)
    warm_audio = sum(x["audio_seconds"] for x in rows[1:])
    sums = {key: sum(x["timings_ms"][key] for x in rows) for key in
            ("tn", "frontend_cleanup", "g2pw", "tts_inference", "wav_write", "wav_read_verify", "warm_pipeline")}
    first = rows[0]
    first_audio_ms = (tn_process["wall_seconds"] * 1000 +
                      model_data["setup_timings_ms"]["process_until_first_inference"] +
                      sum(first["timings_ms"][key] for key in
                          ("frontend_cleanup", "g2pw", "tts_inference", "wav_write")))
    result = {"baseline_head": BASELINE_HEAD, "case_count": 16,
              "cold_start_definition": "TN process wall plus model process setup and first frontend/g2pW/TTS/WAV; excludes first WAV verification and manifest write",
              "warm_definition": "same loaded model and g2pW converter; cases 2-16",
              "memory_definition": "maximum of sequential TN and model child-process peak RSS; controller shell excluded",
              "tn_process": tn_process, "model_process": model_process,
              "full_workflow_wall_seconds": tn_process["wall_seconds"] + model_process["wall_seconds"],
              "full_workflow_peak_rss_bytes": max(tn_process["peak_rss_bytes"], model_process["peak_rss_bytes"]),
              "total_audio_seconds": total_audio, "warm_audio_seconds": warm_audio,
              "stage_sums_ms": sums, "model_setup_ms": model_data["setup_timings_ms"],
              "cold_first_audio_ms": first_audio_ms,
              "rtf_cold_first_audio": first_audio_ms / 1000 / first["audio_seconds"],
              "rtf_inference_all": sums["tts_inference"] / 1000 / total_audio,
              "rtf_warm_inference_15": sum(x["timings_ms"]["tts_inference"] for x in rows[1:]) / 1000 / warm_audio,
              "rtf_warm_pipeline_15": sum(x["timings_ms"]["warm_pipeline"] for x in rows[1:]) / 1000 / warm_audio,
              "rtf_full_workflow_wall": (tn_process["wall_seconds"] + model_process["wall_seconds"]) / total_audio}
    save(args.output, result)
    print(f"B1 summary: {len(rows)} cases, full-workflow RTF={result['rtf_full_workflow_wall']:.3f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="phase", required=True)
    p_tn = sub.add_parser("tn")
    p_tn.add_argument("--cache-dir", type=Path, default=Path("models/breezyvoice-p0b3-a1/fst-cache-a2/zh-preserve"))
    p_tn.add_argument("--output", type=Path, required=True)
    p_tts = sub.add_parser("tts")
    for name in ("source", "model", "g2pw-model", "bert-tokenizer", "tn-plan", "output"):
        p_tts.add_argument(f"--{name}", type=Path, required=True)
    p_summary = sub.add_parser("summarize")
    for name in ("tn-plan", "manifest", "tn-log", "model-log", "output"):
        p_summary.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    {"tn": tn, "tts": tts, "summarize": summarize}[args.phase](args)


if __name__ == "__main__":
    main()
