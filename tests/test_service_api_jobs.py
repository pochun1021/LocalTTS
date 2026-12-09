"""Job API contract through a separate loopback HTTP client and server process."""

import json
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import wave
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from localtts.api_keys import add_client


ROOT = Path(__file__).resolve().parents[1]


def call(base, path, key=None, data=None, method="GET", content_type=None):
    headers = {}
    if key:
        headers["Authorization"] = "Bearer " + key
    if content_type:
        headers["Content-Type"] = content_type
    request = Request(base + path, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=3) as response:
            return response.status, dict(response.headers), response.read()
    except HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


class JobApiHttpTests(unittest.TestCase):
    def test_authenticated_text_and_srt_roundtrip(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            key_file = root / "keys.json"
            alice = add_client(key_file, "alice")
            bob = add_client(key_file, "bob")
            self.assertNotIn(alice, key_file.read_text())
            self.assertNotIn(bob, key_file.read_text())
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            process = subprocess.Popen(
                [sys.executable, "-m", "tests.service_api_fixture_server", "--port", str(port),
                 "--data-dir", str(root / "data"), "--keys-file", str(key_file)],
                cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
            )
            base = f"http://127.0.0.1:{port}"
            try:
                for _ in range(100):
                    if process.poll() is not None:
                        self.fail(f"fixture server exited: {process.stderr.read()}")
                    try:
                        if call(base, "/v1/health")[0] == 200:
                            break
                    except URLError:
                        time.sleep(0.05)
                else:
                    self.fail("fixture server did not start")
                status, _, body = call(base, "/openapi.json")
                self.assertEqual(status, 200)
                schema = json.loads(body)
                self.assertIn("/v1/jobs/text", schema["paths"])
                self.assertIn("HTTPBearer", schema["components"]["securitySchemes"])
                text_data = json.dumps({"text": "台灣華語"}).encode()
                self.assertEqual(call(base, "/v1/jobs/text", data=text_data, method="POST",
                                      content_type="application/json")[0], 401)
                self.assertEqual(call(base, "/v1/jobs/text", alice, b'{"text":""}', "POST", "application/json")[0], 422)
                self.assertEqual(call(base, "/v1/jobs/text", alice, b"x" * (1024 * 1024 + 1),
                                      "POST", "application/json")[0], 413)
                self.assertEqual(call(base, "/v1/jobs/srt", alice, b"bad srt", "POST", "application/x-subrip")[0], 422)
                self.assertEqual(call(base, "/v1/jobs/srt", alice,
                                      b"1\n00:00:00,000 --> 00:11:00,000\nlong\n", "POST",
                                      "application/x-subrip")[0], 422)
                status, headers, body = call(base, "/v1/jobs/text", alice, text_data, "POST", "application/json")
                self.assertEqual(status, 202)
                job_id = json.loads(body)["id"]
                self.assertEqual(headers.get("Location", headers.get("location")), f"/v1/jobs/{job_id}")
                self.assertEqual(call(base, f"/v1/jobs/{job_id}", bob)[0], 404)
                self.assertEqual(call(base, f"/v1/jobs/{job_id}/audio", bob)[0], 404)
                for _ in range(100):
                    status, _, body = call(base, f"/v1/jobs/{job_id}", alice)
                    if json.loads(body)["state"] == "done":
                        break
                    time.sleep(0.02)
                self.assertEqual(json.loads(body)["actual_device"], "cpu")
                status, _, wav = call(base, f"/v1/jobs/{job_id}/audio", alice)
                self.assertEqual(status, 200)
                with wave.open(BytesIO(wav), "rb") as stream:
                    self.assertEqual((stream.getnchannels(), stream.getsampwidth(), stream.getframerate()), (1, 2, 22050))
                    self.assertGreater(stream.getnframes(), 0)
                srt = (ROOT / "tests/fixtures/tts_zh_tw_mvp.srt").read_bytes()
                status, _, body = call(base, "/v1/jobs/srt", alice, srt, "POST", "application/x-subrip")
                self.assertEqual(status, 202)
                srt_id = json.loads(body)["id"]
                for _ in range(100):
                    status, _, body = call(base, f"/v1/jobs/{srt_id}", alice)
                    if json.loads(body)["state"] in {"done", "failed"}:
                        break
                    time.sleep(0.02)
                self.assertEqual(json.loads(body)["state"], "done")
                self.assertEqual(json.loads(body)["report"]["processed"], 4)
                self.assertEqual(call(base, f"/v1/jobs/{srt_id}/audio", alice)[0], 200)
                self.assertEqual(call(base, f"/v1/jobs/{srt_id}/cancel", bob, b"", "POST")[0], 404)
                self.assertEqual(call(base, f"/v1/jobs/{srt_id}/cancel", alice, b"", "POST")[0], 409)
                status, _, body = call(base, "/v1/jobs/text", alice, b'{"text":"BLOCK"}', "POST", "application/json")
                self.assertEqual(status, 202)
                blocker_id = json.loads(body)["id"]
                for _ in range(100):
                    _, _, body = call(base, f"/v1/jobs/{blocker_id}", alice)
                    if json.loads(body)["state"] == "running":
                        break
                    time.sleep(0.005)
                self.assertEqual(json.loads(body)["state"], "running")
                status, _, body = call(base, "/v1/jobs/text", alice, text_data, "POST", "application/json")
                queued_id = json.loads(body)["id"]
                self.assertEqual(status, 202)
                self.assertEqual(call(base, f"/v1/jobs/{queued_id}/cancel", alice, b"", "POST")[0], 200)
                self.assertEqual(call(base, f"/v1/jobs/{queued_id}/audio", alice)[0], 409)
            finally:
                process.terminate()
                try:
                    process.communicate(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate(timeout=3)
            restarted = subprocess.Popen(
                [sys.executable, "-m", "tests.service_api_fixture_server", "--port", str(port),
                 "--data-dir", str(root / "data"), "--keys-file", str(key_file)],
                cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
            )
            try:
                for _ in range(100):
                    if restarted.poll() is not None:
                        self.fail(f"restart failed: {restarted.stderr.read()}")
                    try:
                        if call(base, "/v1/health")[0] == 200:
                            break
                    except URLError:
                        time.sleep(0.05)
                else:
                    self.fail("restart timed out")
                self.assertEqual(json.loads(call(base, f"/v1/jobs/{job_id}", alice)[2])["state"], "done")
                self.assertEqual(call(base, f"/v1/jobs/{job_id}/audio", alice)[0], 200)
                self.assertEqual(json.loads(call(base, f"/v1/jobs/{queued_id}", alice)[2])["state"], "cancelled")
            finally:
                restarted.terminate()
                try:
                    restarted.communicate(timeout=3)
                except subprocess.TimeoutExpired:
                    restarted.kill()
                    restarted.communicate(timeout=3)
