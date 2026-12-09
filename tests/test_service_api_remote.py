"""Remote-mode TLS, documentation access and legacy UI peer boundary."""

import asyncio
import base64
import json
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from localtts.api_keys import ApiKeys, add_client
from localtts.job_store import JobLimits, JobStore
from localtts.service_api import create_app


ROOT = Path(__file__).resolve().parents[1]


class RemoteBoundaryTests(unittest.TestCase):
    def test_remote_startup_requires_opt_in_credentials_and_tls(self):
        for args, message in [(["--host", "0.0.0.0"], "--enable-remote"),
                              (["--host", "0.0.0.0", "--enable-remote"], "requires Job API credentials")]:
            result = subprocess.run([sys.executable, "-m", "localtts.service_api", "--port", "8765", *args],
                                    cwd=ROOT, capture_output=True, text=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr)

    def test_spoofed_host_does_not_expose_legacy_ui_to_remote_peer(self):
        with tempfile.TemporaryDirectory() as directory:
            limits = JobLimits(2, 1024, 1024 * 1024, 60, 60, 3600, 3600)
            store = JobStore(Path(directory), limits, lambda *_: b"")
            app = create_app(store, enable_ui=True)

            async def request(path, method="GET"):
                sent = []
                consumed = False

                async def receive():
                    nonlocal consumed
                    if not consumed:
                        consumed = True
                        return {"type": "http.request", "body": b"", "more_body": False}
                    return {"type": "http.disconnect"}

                async def send(message):
                    sent.append(message)

                scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
                         "method": method, "scheme": "http", "path": path,
                         "raw_path": path.encode(), "query_string": b"", "root_path": "",
                         "headers": [(b"host", b"127.0.0.1:8765")],
                         "client": ("203.0.113.8", 50000), "server": ("0.0.0.0", 8765)}
                await app(scope, receive, send)
                return next(message["status"] for message in sent if message["type"] == "http.response.start")

            for path in ("/", "/app.js", "/style.css", "/status", "/download"):
                self.assertEqual(asyncio.run(request(path)), 403, path)
            self.assertEqual(asyncio.run(request("/jobs", "POST")), 403)

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL is required for a temporary TLS fixture")
    def test_tls_docs_basic_auth_and_bearer_jobs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cert, private = root / "cert.pem", root / "key.pem"
            generated = subprocess.run([
                "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                "-keyout", str(private), "-out", str(cert), "-subj", "/CN=LocalTTS test",
                "-addext", "subjectAltName=IP:127.0.0.1",
            ], capture_output=True, text=True, timeout=20)
            self.assertEqual(generated.returncode, 0, generated.stderr[-500:])
            key_file = root / "keys.json"
            key = add_client(key_file, "alice")
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            process = subprocess.Popen([
                sys.executable, "-m", "tests.service_api_fixture_server", "--port", str(port),
                "--data-dir", str(root / "data"), "--keys-file", str(key_file),
                "--remote", "--certfile", str(cert), "--keyfile", str(private),
            ], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            base = f"https://127.0.0.1:{port}"
            context = ssl.create_default_context(cafile=str(cert))

            def fetch(path, authorization=None, data=None):
                headers = {"Authorization": authorization} if authorization else {}
                if data is not None:
                    headers["Content-Type"] = "application/json"
                request = Request(base + path, headers=headers, data=data,
                                  method="POST" if data is not None else "GET")
                try:
                    with urlopen(request, context=context, timeout=3) as response:
                        return response.status, dict(response.headers), response.read()
                except HTTPError as exc:
                    return exc.code, dict(exc.headers), exc.read()

            try:
                for _ in range(100):
                    if process.poll() is not None:
                        self.fail(f"server exited: {process.stderr.read()}")
                    try:
                        if fetch("/v1/health")[0] == 200:
                            break
                    except URLError:
                        time.sleep(0.05)
                else:
                    self.fail("TLS server did not start")
                self.assertEqual(fetch("/docs")[0], 401)
                self.assertEqual(fetch("/openapi.json")[0], 401)
                self.assertEqual(fetch("/swagger-ui/swagger-ui.css")[0], 401)
                bad = "Basic " + base64.b64encode(f"bob:{key}".encode()).decode()
                self.assertEqual(fetch("/docs", bad)[0], 401)
                basic = "Basic " + base64.b64encode(f"alice:{key}".encode()).decode()
                status, _, body = fetch("/docs", basic)
                self.assertEqual(status, 200)
                self.assertNotIn(key.encode(), body)
                status, _, body = fetch("/openapi.json", basic)
                self.assertEqual(status, 200)
                self.assertIn("/v1/jobs/text", json.loads(body)["paths"])
                self.assertEqual(fetch("/swagger-ui/swagger-ui.css", basic)[0], 200)
                self.assertEqual(fetch("/v1/jobs/text", data=b'{"text":"hello"}')[0], 401)
                status, _, body = fetch("/v1/jobs/text", "Bearer " + key, b'{"text":"hello"}')
                self.assertEqual(status, 202)
                job_id = json.loads(body)["id"]
                for _ in range(100):
                    status, _, body = fetch(f"/v1/jobs/{job_id}", "Bearer " + key)
                    if json.loads(body)["state"] == "done":
                        break
                    time.sleep(0.02)
                self.assertEqual(json.loads(body)["state"], "done")
                self.assertTrue(fetch(f"/v1/jobs/{job_id}/audio", "Bearer " + key)[2].startswith(b"RIFF"))
            finally:
                process.terminate()
                try:
                    _, stderr = process.communicate(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    _, stderr = process.communicate(timeout=3)
                self.assertNotIn(key, stderr)
