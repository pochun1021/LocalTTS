"""Device evidence and public redaction for the real adapter boundary."""

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from localtts.core import Audio
from localtts.job_store import JobLimits, JobStore
from localtts.service_api import _public_job
from localtts.service_runtime import ServiceEngine


class RuntimeEvidenceTests(unittest.TestCase):
    def test_cpu_fallback_keeps_raw_diagnostic_but_redacts_http_status(self):
        class FakeFallback:
            device = "cpu"
            components = {"llm": "cpu"}
            events = [{"event": "fallback", "from": "cuda:0", "to": "cpu",
                       "reason": "private local path", "original_traceback": "/private/model"}]

            def __init__(self, assets):
                pass

            def synthesize(self, text):
                return Audio(b"\x00\x20" * 2205, 22050)

        limits = JobLimits(max_active=1, max_input_bytes=1000, max_disk_bytes=100000,
                           queue_seconds=10, run_seconds=10, retain_seconds=60, tombstone_seconds=60)
        with tempfile.TemporaryDirectory() as root, patch("localtts.breezyvoice.AutoFallback", FakeFallback):
            adapter = ServiceEngine(Path(root), "auto")
            store = JobStore(Path(root) / "jobs", limits, adapter)
            adapter.store = store
            with store:
                job_id = store.submit("alice", "text", "台灣".encode(), requested_device="auto")
                for _ in range(100):
                    row = store.get("alice", job_id)
                    if row["state"] in {"done", "failed"}:
                        break
                    time.sleep(0.01)
                self.assertEqual(row["state"], "done")
                self.assertEqual(row["progress"], 1)
                raw = json.loads(row["device_json"])
                self.assertEqual(raw["device_events"][0]["original_traceback"], "/private/model")
                public = _public_job(row)
                self.assertEqual(public["requested_device"], "auto")
                self.assertEqual(public["actual_device"], "cpu")
                self.assertEqual(public["device_events"][0]["reason"], "unsupported_cuda_operator")
                self.assertNotIn("/private/model", json.dumps(public))
