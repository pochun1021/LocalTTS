"""Exercise text and SRT jobs over loopback HTTP with the existing model assets."""

import argparse
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import traceback
import wave
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from localtts.api_keys import add_client


def call(base, path, key, data=None, content_type=None):
    headers = {"Authorization": "Bearer " + key}
    if content_type:
        headers["Content-Type"] = content_type
    request = Request(base + path, data=data, headers=headers,
                      method="POST" if data is not None else "GET")
    try:
        with urlopen(request, timeout=30) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()


def complete(base, key, path, data, content_type, timeout, wav_path):
    status, body = call(base, path, key, data, content_type)
    if status != 202:
        raise RuntimeError(f"submission returned {status}: {body[:200]!r}")
    job_id = json.loads(body)["id"]
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status, body = call(base, f"/v1/jobs/{job_id}", key)
        if status != 200:
            raise RuntimeError(f"status returned {status}: {body[:200]!r}")
        job = json.loads(body)
        if job["state"] in {"done", "failed", "cancelled"}:
            break
        time.sleep(1)
    else:
        raise TimeoutError(f"job {job_id} did not finish")
    if job["state"] != "done":
        raise RuntimeError(f"job {job_id} ended {job['state']}: {job['error']}")
    status, wav = call(base, f"/v1/jobs/{job_id}/audio", key)
    if status != 200:
        raise RuntimeError(f"audio returned {status}: {wav[:200]!r}")
    with wave.open(BytesIO(wav), "rb") as stream:
        format_info = {"channels": stream.getnchannels(), "sample_width": stream.getsampwidth(),
                       "sample_rate": stream.getframerate(), "frames": stream.getnframes()}
    if format_info["channels"] != 1 or format_info["sample_width"] != 2 or format_info["sample_rate"] != 22050 or not format_info["frames"]:
        raise RuntimeError("unexpected WAV format")
    wav_path.write_bytes(wav)
    return {"job_id": job_id, "state": job["state"], "actual_device": job["actual_device"],
            "components": job["components"], "device_events": job["device_events"],
            "report": job["report"], "wav": {**format_info, "path": str(wav_path),
                                              "sha256": hashlib.sha256(wav).hexdigest()}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--device", choices=("auto", "cuda:0", "cpu"), default="cpu")
    args = parser.parse_args()
    wav_paths = {kind: args.output.with_name(f"{args.output.stem}-{kind}.wav")
                 for kind in ("text", "srt")}
    if args.output.exists() or any(path.exists() for path in wav_paths.values()):
        parser.error("refusing to overwrite evidence")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    evidence = {"status": "RUNNING", "kind": "real_model_loopback_http",
                "platform": sys.platform, "python": sys.version,
                "requested_device": args.device, "results": {}}
    with tempfile.TemporaryDirectory(prefix="localtts-api-real-") as tmp:
        tmp = Path(tmp)
        key_file = tmp / "keys.json"
        key = add_client(key_file, "local_acceptance")
        limits = {"max_active": 2, "max_input_bytes": 1048576, "max_disk_bytes": 268435456,
                  "queue_seconds": 900, "run_seconds": args.timeout, "retain_seconds": 3600,
                  "tombstone_seconds": 3600}
        limits_file = tmp / "limits.json"
        limits_file.write_text(json.dumps(limits), encoding="utf-8")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
        with (tmp / "server.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen([sys.executable, "-m", "localtts.service_api", "--port", str(port),
                                        "--data-dir", str(tmp / "jobs"), "--keys-file", str(key_file),
                                        "--limits-json", str(limits_file), "--device", args.device,
                                        "--experimental-candidate"], cwd=ROOT, env=env,
                                       stdout=log, stderr=subprocess.STDOUT)
            try:
                base = f"http://127.0.0.1:{port}"
                for _ in range(100):
                    if process.poll() is not None:
                        raise RuntimeError("API exited during startup")
                    try:
                        with urlopen(base + "/v1/health", timeout=0.2) as response:
                            if response.status == 200:
                                break
                    except URLError:
                        time.sleep(0.1)
                else:
                    raise TimeoutError("API startup timed out")
                cases = json.loads((ROOT / "tests/fixtures/breezyvoice_p0b2_r4.json").read_text())
                text = next(case["text"] for case in cases if case["id"] == "tw_terms")
                evidence["results"]["text"] = complete(base, key, "/v1/jobs/text",
                    json.dumps({"text": text}, ensure_ascii=False).encode(), "application/json",
                    args.timeout, wav_paths["text"])
                srt = (ROOT / "tests/fixtures/tts_zh_tw_mvp.srt").read_bytes()
                evidence["results"]["srt"] = complete(base, key, "/v1/jobs/srt", srt,
                                                        "application/x-subrip", args.timeout,
                                                        wav_paths["srt"])
                evidence["status"] = "PASS"
            except BaseException:
                evidence["status"] = "FAIL"
                evidence["traceback"] = traceback.format_exc()
                evidence["server_log_tail"] = (tmp / "server.log").read_text(encoding="utf-8")[-4000:]
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
    args.output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{evidence['status']}: {args.output}")
    if evidence["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
