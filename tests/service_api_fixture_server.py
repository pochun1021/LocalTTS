"""Independent process used only by HTTP contract tests."""

import argparse
import io
import time
import wave
from pathlib import Path

import uvicorn

from localtts.api_keys import ApiKeys
from localtts.core import Audio, parse_srt, render
from localtts.job_store import JobLimits, JobStore
from localtts.service_api import create_app


def short_audio():
    return Audio((b"\x00\x20" * 2205), 22050)


def wav_bytes():
    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(22050)
        stream.writeframes(short_audio().pcm)
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--keys-file", type=Path, required=True)
    parser.add_argument("--max-active", type=int, default=4)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--remote", action="store_true")
    parser.add_argument("--certfile")
    parser.add_argument("--keyfile")
    args = parser.parse_args()
    store = None

    def fake(kind, data, checkpoint):
        job_id = store.current_job_id()
        store.update_device(job_id, {"requested_device": "auto", "actual_device": "cpu",
                                     "components": {"test": "cpu"}, "device_events": []})
        assert checkpoint()
        if data == b"BLOCK":
            time.sleep(0.3)
        if kind == "srt":
            cues = parse_srt(data)
            wav, report = render(cues, type("Engine", (), {"synthesize": lambda self, text: short_audio()})(),
                                 progress=lambda done, total, _: store.update_progress(job_id, done, total))
            store.update_report(job_id, report)
            if wav is None:
                raise RuntimeError("fixture SRT does not fit")
            return wav
        return wav_bytes()

    limits = JobLimits(max_active=args.max_active, max_input_bytes=1024 * 1024, max_disk_bytes=16 * 1024 * 1024,
                       queue_seconds=60, run_seconds=60, retain_seconds=3600, tombstone_seconds=3600)
    store = JobStore(args.data_dir, limits, fake)
    uvicorn.run(create_app(store, ApiKeys.load(args.keys_file), enable_ui=True, remote=args.remote),
                host=args.host, port=args.port, proxy_headers=False, log_level="error",
                ssl_certfile=args.certfile, ssl_keyfile=args.keyfile)


if __name__ == "__main__":
    main()
