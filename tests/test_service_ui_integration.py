"""Legacy UI and v1 API share one worker without sharing a result slot."""

import json
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from localtts.api_keys import add_client
from localtts.job_store import JobLimits, JobStore, UI_OWNER
from tests.test_service_api_jobs import call


ROOT = Path(__file__).resolve().parents[1]
SRT = b"1\n00:00:00,000 --> 00:00:01,000\nhello\n"


class SharedUiWorkerTests(unittest.TestCase):
    def test_unseen_queued_ui_job_is_not_resumed_after_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            limits = JobLimits(2, 1024, 1024 * 1024, 60, 60, 3600, 3600)
            first = JobStore(root, limits, lambda *_: b"")
            first.start(worker=False)
            try:
                job_id = first.submit(UI_OWNER, "srt", SRT)
            finally:
                first.close()
            resumed = JobStore(root, limits, lambda *_: b"")
            resumed.start(worker=False)
            try:
                self.assertEqual(resumed.get(UI_OWNER, job_id)["state"], "cancelled")
            finally:
                resumed.close()

    def test_ui_api_capacity_and_result_isolation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            key_file = root / "keys.json"
            key = add_client(key_file, "caller")
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            process = subprocess.Popen(
                [sys.executable, "-m", "tests.service_api_fixture_server", "--port", str(port),
                 "--data-dir", str(root / "data"), "--keys-file", str(key_file),
                 "--max-active", "2"], cwd=ROOT, stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE, text=True)
            base = f"http://127.0.0.1:{port}"
            try:
                for _ in range(100):
                    if process.poll() is not None:
                        self.fail(f"server exited: {process.stderr.read()}")
                    try:
                        with urlopen(base + "/", timeout=0.2) as response:
                            self.assertEqual(response.headers["Cache-Control"], "no-store")
                            page = response.read().decode()
                        break
                    except URLError:
                        time.sleep(0.05)
                else:
                    self.fail("server did not start")
                token = re.search(r'<meta name="localtts-token" content="([^"]+)"', page).group(1)
                for path, mime in (("/app.js", "text/javascript"), ("/style.css", "text/css")):
                    status, headers, body = call(base, path)
                    self.assertEqual(status, 200)
                    self.assertEqual(headers.get("Content-Type", headers.get("content-type")), mime)
                    self.assertEqual(headers.get("X-Content-Type-Options", headers.get("x-content-type-options")), "nosniff")
                    self.assertTrue(body)
                with urlopen(base + "/favicon.ico") as response:
                    self.assertEqual(response.status, 204)
                with urlopen(base + "/status") as response:
                    self.assertEqual(response.headers["Content-Type"], "application/json; charset=utf-8")
                bad_host = Request(base + "/", headers={"Host": "example.test"})
                with self.assertRaises(HTTPError) as denied_host:
                    urlopen(bad_host)
                self.assertEqual(denied_host.exception.code, 403)
                self.assertEqual(call(base, "/download")[0], 404)
                with urlopen(base + "/status") as response:
                    self.assertEqual(json.load(response)["state"], "idle")
                status, _, body = call(base, "/v1/jobs/text", key, b'{"text":"BLOCK"}', "POST", "application/json")
                self.assertEqual(status, 202)
                api_id = json.loads(body)["id"]
                for _ in range(100):
                    if json.loads(call(base, f"/v1/jobs/{api_id}", key)[2])["state"] == "running":
                        break
                    time.sleep(0.005)
                status, _, body = call(base, "/jobs", data=SRT, method="POST", content_type="application/octet-stream")
                self.assertEqual(status, 403)
                invalid = Request(base + "/jobs", data=b"bad", method="POST", headers={
                    "Content-Type": "application/octet-stream", "X-LocalTTS-Token": token})
                with self.assertRaises(HTTPError) as bad_srt:
                    urlopen(invalid)
                self.assertEqual(bad_srt.exception.code, 400)
                request = Request(base + "/jobs", data=SRT, method="POST", headers={
                    "Content-Type": "application/octet-stream", "X-LocalTTS-Token": token})
                with urlopen(request) as response:
                    self.assertEqual(response.status, 202)
                    self.assertEqual(json.load(response), {"state": "running"})
                with self.assertRaises(HTTPError) as duplicate:
                    urlopen(request)
                self.assertEqual(duplicate.exception.code, 409)
                self.assertEqual(call(base, "/v1/jobs/text", key, b'{"text":"third"}', "POST", "application/json")[0], 429)
                self.assertEqual(call(base, "/download")[0], 404)
                with urlopen(base + "/status") as response:
                    self.assertEqual(json.load(response)["state"], "running")
                for _ in range(200):
                    with urlopen(base + "/status") as response:
                        ui = json.load(response)
                    if ui["state"] == "done":
                        break
                    time.sleep(0.02)
                self.assertEqual(ui["state"], "done")
                self.assertEqual((ui["processed"], ui["total"]), (1, 1))
                with urlopen(base + "/download") as response:
                    ui_wav = response.read()
                self.assertTrue(ui_wav.startswith(b"RIFF"))
                self.assertNotEqual(ui_wav, call(base, f"/v1/jobs/{api_id}/audio", key)[2])
                self.assertEqual(call(base, f"/v1/jobs/{api_id}", "0" * 64)[0], 401)
            finally:
                process.terminate()
                try:
                    process.communicate(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate(timeout=3)
