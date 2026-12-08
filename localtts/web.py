"""Loopback-only single-job Web workflow."""

from __future__ import annotations

import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .core import InputError, parse_srt, render


MAX_INPUT_BYTES = 1024 * 1024
MAX_TIMELINE_MS = 10 * 60 * 1000
RESULT_TTL_SECONDS = 60 * 60
STATIC = Path(__file__).parent / "static"


class LazyEngine:
    """Load once on first job so the UI can report missing model assets."""

    def __init__(self, factory):
        self.factory = factory
        self.active = None
        self.load_error = None

    def synthesize(self, text):
        if self.active is None:
            if self.load_error is not None:
                raise self.load_error
            try:
                self.active = self.factory()
            except Exception as exc:
                self.load_error = exc
                raise
        return self.active.synthesize(text)

    @property
    def device(self):
        return self.active.device if self.active else "not_loaded"

    @property
    def components(self):
        return self.active.components if self.active else {}

    @property
    def events(self):
        return self.active.events if self.active else []


class Workflow:
    def __init__(self, engine):
        self.engine = engine
        self.lock = threading.Lock()
        self.token = secrets.token_urlsafe(32)
        self.job = {"state": "idle", "processed": 0, "total": 0, "overflow_count": 0}
        self.wav = None
        self.finished = 0.0

    def snapshot(self):
        with self.lock:
            if self.finished and time.monotonic() - self.finished > RESULT_TTL_SECONDS:
                self.wav = None
                self.job = {"state": "idle", "processed": 0, "total": 0, "overflow_count": 0}
                self.finished = 0.0
            return dict(self.job)

    def start(self, data: bytes):
        if len(data) > MAX_INPUT_BYTES:
            raise InputError("SRT 超過 1 MiB 上限")
        cues = parse_srt(data)
        if cues[-1].end_ms > MAX_TIMELINE_MS:
            raise InputError("字幕時間軸超過 10 分鐘上限")
        with self.lock:
            if self.job["state"] == "running":
                raise RuntimeError("已有生成工作正在執行")
            self.wav = None
            self.finished = 0.0
            self.job = {"state": "running", "processed": 0, "total": len(cues), "overflow_count": 0}

        def work():
            try:
                def progress(done, total, overflows):
                    with self.lock:
                        self.job.update(processed=done, total=total, overflow_count=overflows)
                wav, report = render(cues, self.engine, progress=progress)
                report["device"] = getattr(self.engine, "device", "test engine")
                report["components"] = getattr(self.engine, "components", {})
                report["device_events"] = list(getattr(self.engine, "events", []))
                with self.lock:
                    self.wav = wav
                    self.job = {"state": "done" if wav else "failed", **report}
                    self.finished = time.monotonic()
            except Exception as exc:
                with self.lock:
                    self.job = {"state": "failed", "processed": self.job["processed"],
                                "total": len(cues), "overflow_count": self.job["overflow_count"],
                                "errors": [{"reason": f"{type(exc).__name__}: {exc}"}]}
                    self.finished = time.monotonic()
        threading.Thread(target=work, daemon=True).start()


def make_handler(workflow: Workflow):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: bytes, content_type: str):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def _allowed(self):
            host = self.headers.get("Host", "")
            return host in ("127.0.0.1", f"127.0.0.1:{self.server.server_port}")

        def do_GET(self):
            if not self._allowed():
                self._send(403, b"Forbidden", "text/plain")
                return
            path = urlsplit(self.path).path
            if path == "/":
                page = (STATIC / "index.html").read_text(encoding="utf-8").replace("__TOKEN__", workflow.token)
                self._send(200, page.encode(), "text/html; charset=utf-8")
            elif path in ("/app.js", "/style.css"):
                mime = "text/javascript" if path.endswith("js") else "text/css"
                self._send(200, (STATIC / path[1:]).read_bytes(), mime)
            elif path == "/status":
                self._send(200, json.dumps(workflow.snapshot(), ensure_ascii=False).encode(), "application/json; charset=utf-8")
            elif path == "/download":
                workflow.snapshot()
                with workflow.lock:
                    wav = workflow.wav if workflow.job["state"] == "done" else None
                if wav is None:
                    self._send(404, b"No completed WAV", "text/plain")
                else:
                    self._send(200, wav, "audio/wav")
            elif path == "/favicon.ico":
                self._send(204, b"", "image/x-icon")
            else:
                self._send(404, b"Not found", "text/plain")

        def do_POST(self):
            if not self._allowed() or self.headers.get("X-LocalTTS-Token") != workflow.token:
                self._send(403, b"Forbidden", "text/plain")
                return
            if urlsplit(self.path).path != "/jobs" or self.headers.get("Content-Type") != "application/octet-stream":
                self._send(404, b"Not found", "text/plain")
                return
            try:
                length = int(self.headers.get("Content-Length", "-1"))
                if length < 0 or length > MAX_INPUT_BYTES:
                    raise InputError("SRT 為空或超過 1 MiB 上限")
                workflow.start(self.rfile.read(length))
                self._send(202, b'{"state":"running"}', "application/json")
            except (InputError, RuntimeError) as exc:
                status = 409 if isinstance(exc, RuntimeError) else 400
                self._send(status, json.dumps({"error": str(exc)}, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    return Handler


def serve(engine, port=8765):
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(Workflow(engine)))
    print(f"LocalTTS: http://127.0.0.1:{server.server_port}/", flush=True)
    server.serve_forever()
