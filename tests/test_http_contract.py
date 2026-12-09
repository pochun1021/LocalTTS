"""Regression baseline for the existing loopback Web workflow."""

import json
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from localtts.core import Audio
from localtts.web import Workflow, make_handler


SRT = b"1\n00:00:00,000 --> 00:00:01,000\nhello\n"


class FakeEngine:
    def synthesize(self, text):
        return Audio(b"\x64\x00" * 100, 22050)


class ExistingHttpContractTests(unittest.TestCase):
    def test_local_ui_job_status_and_wav(self):
        workflow = Workflow(FakeEngine())
        handler = make_handler(workflow)
        handler.log_message = lambda self, *args: None
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with urlopen(base + "/", timeout=2) as response:
                page = response.read().decode("utf-8")
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertIn(workflow.token, page)
            for path in ("/app.js", "/style.css"):
                with urlopen(base + path, timeout=2) as response:
                    self.assertEqual(response.status, 200)
                    self.assertTrue(response.read())

            with self.assertRaises(HTTPError) as denied:
                urlopen(Request(base + "/jobs", data=SRT, method="POST",
                                headers={"Content-Type": "application/octet-stream"}), timeout=2)
            self.assertEqual(denied.exception.code, 403)

            with self.assertRaises(HTTPError) as wrong_host:
                urlopen(Request(base + "/", headers={"Host": "example.test"}), timeout=2)
            self.assertEqual(wrong_host.exception.code, 403)

            request = Request(base + "/jobs", data=SRT, method="POST", headers={
                "Content-Type": "application/octet-stream", "X-LocalTTS-Token": workflow.token,
            })
            with urlopen(request, timeout=2) as response:
                self.assertEqual(response.status, 202)
                self.assertEqual(json.load(response), {"state": "running"})

            for _ in range(100):
                with urlopen(base + "/status", timeout=2) as response:
                    state = json.load(response)
                if state["state"] in ("done", "failed"):
                    break
                time.sleep(0.01)
            self.assertEqual(state["state"], "done")
            with urlopen(base + "/download", timeout=2) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["Content-Type"], "audio/wav")
                self.assertTrue(response.read().startswith(b"RIFF"))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
