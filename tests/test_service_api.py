"""Phase A contract checks through an independent loopback HTTP client."""

import json
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]


class ServiceApiHttpTests(unittest.TestCase):
    def test_health_openapi_docs_and_unsupported_version(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        process = subprocess.Popen(
            [sys.executable, "-m", "localtts.service_api", "--port", str(port)],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
        )
        base = f"http://127.0.0.1:{port}"
        try:
            for _ in range(100):
                if process.poll() is not None:
                    self.fail(f"API exited early: {process.stderr.read()}")
                try:
                    with urlopen(base + "/v1/health", timeout=0.2) as response:
                        self.assertEqual(response.status, 200)
                        self.assertEqual(json.load(response), {"status": "ok", "api_version": "v1"})
                    break
                except URLError:
                    time.sleep(0.05)
            else:
                self.fail("API did not start within 5 seconds")

            with urlopen(base + "/openapi.json", timeout=2) as response:
                schema = json.load(response)
            self.assertEqual(set(schema["paths"]), {"/v1/health"})
            with urlopen(base + "/docs", timeout=2) as response:
                html = response.read().decode("utf-8")
            self.assertIn("/swagger-ui/swagger-ui-bundle.js", html)
            self.assertIn("/swagger-ui/swagger-ui.css", html)
            self.assertNotIn("cdn.jsdelivr.net", html)
            for path in ("/swagger-ui/swagger-ui-bundle.js", "/swagger-ui/swagger-ui.css",
                         "/swagger-ui/favicon-32x32.png"):
                with urlopen(base + path, timeout=2) as response:
                    self.assertEqual(response.status, 200)
                    self.assertTrue(response.read())
            with self.assertRaises(HTTPError) as hidden_asset:
                urlopen(base + "/swagger-ui/README.md", timeout=2)
            self.assertEqual(hidden_asset.exception.code, 404)

            with self.assertRaises(HTTPError) as unsupported:
                urlopen(base + "/v2/jobs", timeout=2)
            self.assertEqual(unsupported.exception.code, 404)
            self.assertEqual(json.load(unsupported.exception)["error"]["code"],
                             "unsupported_api_version")
        finally:
            process.terminate()
            try:
                process.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate(timeout=3)
