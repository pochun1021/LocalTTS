"""Fake-engine checks for the internal Phase B queue (no model or HTTP jobs)."""

import io
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from localtts.job_store import CapacityError, JobLimits, JobStore, StoreBusyError


ROOT = Path(__file__).resolve().parents[1]


def wav_bytes(marker=b"\0\0"):
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(22050)
        wav.writeframes(marker)
    return out.getvalue()


def limits(**changes):
    values = dict(max_active=4, max_input_bytes=100, max_disk_bytes=1000,
                  queue_seconds=20, run_seconds=20, retain_seconds=20,
                  tombstone_seconds=20)
    values.update(changes)
    return JobLimits(**values)


def until(predicate, seconds=3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("condition did not become true")


class B1Tests(unittest.TestCase):
    def test_fifo_capacity_isolation_single_worker_and_atomic_completion(self):
        entered = threading.Event()
        release = threading.Event()
        order = []
        simultaneous = 0
        peak = 0
        guard = threading.Lock()

        def fake(kind, data, checkpoint):
            nonlocal simultaneous, peak
            with guard:
                simultaneous += 1
                peak = max(peak, simultaneous)
                order.append(data)
            if data == b"first":
                entered.set()
                self.assertTrue(release.wait(3))
            with guard:
                simultaneous -= 1
            return wav_bytes(data[:2])

        with tempfile.TemporaryDirectory() as root:
            store = JobStore(Path(root), limits(max_active=3), fake)
            store.start()
            try:
                first = store.submit("alice", "text", b"first")
                self.assertTrue(entered.wait(3))
                with ThreadPoolExecutor(max_workers=2) as pool:
                    second, third = list(pool.map(lambda x: store.submit(*x),
                                                  [("bob", "srt", b"second"), ("alice", "text", b"third")]))
                self.assertEqual(len({first, second, third}), 3)
                with self.assertRaises(CapacityError):
                    store.submit("alice", "text", b"fourth")
                self.assertIsNone(store.get("bob", first))
                self.assertIsNone(store.audio("bob", first))
                self.assertIsNone(store.audio("alice", first))
                self.assertFalse((Path(root) / (first + ".wav")).exists())
                release.set()
                until(lambda: all(store.get(o, j)["state"] == "done" for o, j in
                                  [("alice", first), ("bob", second), ("alice", third)]))
                queued_order = sorted((store.get(owner, job)["seq"], data) for owner, job, data in
                                      [("bob", second, b"second"), ("alice", third, b"third")])
                self.assertEqual(order, [b"first"] + [data for _, data in queued_order])
                self.assertEqual(peak, 1)
                self.assertEqual(store.audio("bob", second), wav_bytes(b"se"))
                self.assertNotEqual(store.audio("alice", first), store.audio("bob", second))
            finally:
                release.set()
                store.close()


class B2Tests(unittest.TestCase):
    def test_cancel_codes_race_no_partial_wav_and_disconnected_submitter(self):
        entered = threading.Event()
        release = threading.Event()

        def fake(kind, data, checkpoint):
            entered.set()
            self.assertTrue(release.wait(3))
            return wav_bytes(b"ab")

        with tempfile.TemporaryDirectory() as root:
            store = JobStore(Path(root), limits(), fake)
            store.start()
            try:
                running = store.submit("alice", "text", b"run")
                self.assertTrue(entered.wait(3))
                queued = store.submit("alice", "text", b"queue")
                self.assertEqual(store.cancel("bob", running), 404)
                self.assertEqual(store.cancel("alice", queued), 200)
                self.assertEqual(store.cancel("alice", queued), 200)
                self.assertEqual(store.cancel("alice", running), 202)
                self.assertEqual(store.cancel("alice", running), 202)
                release.set()
                until(lambda: store.get("alice", running)["state"] == "cancelled")
                self.assertIsNone(store.audio("alice", running))
                self.assertFalse((Path(root) / (running + ".wav")).exists())
                # A caller can disappear after submit; the persisted job remains.
                done = store.submit("bob", "text", b"disconnect")
                until(lambda: store.get("bob", done)["state"] == "done")
                self.assertEqual(store.cancel("bob", done), 409)
            finally:
                release.set()
                store.close()

    def test_deadlines_and_tombstone(self):
        now = [100.0]
        entered = threading.Event()
        release = threading.Event()

        def fake(kind, data, checkpoint):
            if data == b"run":
                entered.set()
                self.assertTrue(release.wait(3))
            return wav_bytes()

        with tempfile.TemporaryDirectory() as root:
            store = JobStore(Path(root), limits(queue_seconds=5, run_seconds=7,
                                                retain_seconds=10, tombstone_seconds=4),
                             fake, clock=lambda: now[0])
            store.start()
            try:
                running = store.submit("a", "text", b"run")
                self.assertTrue(entered.wait(3))
                waiting = store.submit("a", "text", b"wait")
                now[0] += 8
                until(lambda: store.get("a", waiting)["state"] == "failed")
                self.assertFalse(release.is_set())
                release.set()
                until(lambda: store.get("a", running)["state"] == "failed")
                until(lambda: store.get("a", waiting)["state"] == "failed")
                self.assertEqual(store.get("a", running)["error"], "execution_timeout")
                self.assertEqual(store.get("a", waiting)["error"], "queue_timeout")
                self.assertIsNone(store.audio("a", running))
                self.assertEqual(store.cancel("a", waiting), 409)
                now[0] += 11
                store.cleanup()
                self.assertEqual(store.lookup("a", running), (410, None))
                self.assertFalse((Path(root) / (running + ".input")).exists())
                now[0] += 5
                store.cleanup()
                self.assertEqual(store.lookup("a", running), (404, None))
            finally:
                release.set()
                store.close()

class B1CapacityTests(unittest.TestCase):
    def test_disk_input_and_instance_limits(self):
        with tempfile.TemporaryDirectory() as root:
            store = JobStore(Path(root), limits(max_active=2, max_input_bytes=5, max_disk_bytes=7), lambda *_: wav_bytes())
            store.start(worker=False)
            try:
                store.submit("a", "text", b"12345")
                with self.assertRaises(CapacityError):
                    store.submit("a", "text", b"123")
                with self.assertRaises(CapacityError):
                    store.submit("a", "text", b"123456")
                other = JobStore(Path(root), limits(), lambda *_: wav_bytes())
                with self.assertRaises(StoreBusyError):
                    other.start(worker=False)
            finally:
                store.close()

    def test_output_capacity_never_publishes_wav(self):
        with tempfile.TemporaryDirectory() as root:
            store = JobStore(Path(root), limits(max_disk_bytes=40), lambda *_: wav_bytes())
            store.start()
            try:
                job = store.submit("a", "text", b"x")
                until(lambda: store.get("a", job)["state"] == "failed")
                self.assertEqual(store.get("a", job)["error"], "output_capacity")
                self.assertIsNone(store.audio("a", job))
                self.assertFalse((Path(root) / (job + ".wav")).exists())
            finally:
                store.close()


class B3Tests(unittest.TestCase):
    def test_restart_recovers_queue_and_checks_outputs(self):
        order = []

        def fake(kind, data, checkpoint):
            order.append(data)
            return wav_bytes(data[:2])

        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            first = JobStore(directory, limits(), fake)
            first.start(worker=False)
            try:
                queued_a = first.submit("a", "text", b"first")
                running = first.submit("a", "text", b"running")
                cancelling = first.submit("b", "srt", b"cancel")
                queued_b = first.submit("b", "srt", b"last")
                # Reproduce the durable SQLite snapshot of a killed worker.
                db = sqlite3.connect(directory / "jobs.sqlite3")
                db.execute("UPDATE jobs SET state='running',started=1 WHERE id=?", (running,))
                db.execute("UPDATE jobs SET state='cancel_requested',started=1 WHERE id=?", (cancelling,))
                db.commit()
                db.close()
                (directory / (running + ".wav.tmp")).write_bytes(b"partial")
                (directory / (running + ".wav")).write_bytes(b"unpublished")
                (directory / "orphan.wav").write_bytes(wav_bytes())
            finally:
                first.close()

            second = JobStore(directory, limits(), fake)
            second.start()
            try:
                until(lambda: second.get("a", queued_a)["state"] == "done")
                until(lambda: second.get("b", queued_b)["state"] == "done")
                self.assertEqual(order, [b"first", b"last"])
                self.assertEqual(second.get("a", running)["error"], "interrupted")
                self.assertEqual(second.get("b", cancelling)["error"], "interrupted")
                self.assertIsNone(second.audio("a", running))
                self.assertFalse((directory / (running + ".wav.tmp")).exists())
                self.assertFalse((directory / (running + ".wav")).exists())
                self.assertFalse((directory / "orphan.wav").exists())
                self.assertEqual(second.audio("a", queued_a), wav_bytes(b"fi"))
            finally:
                second.close()

            # A complete done result survives; a corrupt one is demoted on restart.
            (directory / (queued_b + ".wav")).write_bytes(b"broken")
            third = JobStore(directory, limits(), fake)
            third.start(worker=False)
            try:
                self.assertEqual(third.get("a", queued_a)["state"], "done")
                self.assertEqual(third.audio("a", queued_a), wav_bytes(b"fi"))
                self.assertEqual(third.get("b", queued_b)["state"], "failed")
                self.assertEqual(third.get("b", queued_b)["error"], "invalid_wav")
                self.assertIsNone(third.audio("b", queued_b))
            finally:
                third.close()


class BR1Tests(unittest.TestCase):
    def test_real_child_interruption_and_multiprocess_lock(self):
        child_code = """\
import sys, time
from pathlib import Path
from localtts.job_store import JobLimits, JobStore
root = Path(sys.argv[1])
limits = JobLimits(4, 100, 1000, 20, 20, 20, 20)
def fake(kind, data, checkpoint):
    (root / '.entered').write_text('running')
    time.sleep(60)
    return b''
store = JobStore(root, limits, fake)
store.start()
while True:
    time.sleep(1)
"""
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            initial = JobStore(directory, limits(), lambda *_: wav_bytes())
            initial.start(worker=False)
            try:
                interrupted = initial.submit("a", "text", b"hold")
                queued = initial.submit("b", "srt", b"resume")
            finally:
                initial.close()

            child = subprocess.Popen([sys.executable, "-c", child_code, str(directory)],
                                     cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            try:
                until(lambda: (directory / ".entered").exists(), seconds=5)
                self.assertIsNone(child.poll())
                contender = JobStore(directory, limits(), lambda *_: wav_bytes())
                with self.assertRaises(StoreBusyError):
                    contender.start(worker=False)
            finally:
                if child.poll() is None:
                    child.kill()
                _, stderr = child.communicate(timeout=5)
            self.assertEqual(stderr, "")

            resumed = JobStore(directory, limits(), lambda *_: wav_bytes())
            resumed.start()
            try:
                until(lambda: resumed.get("b", queued)["state"] == "done")
                self.assertEqual(resumed.get("a", interrupted)["error"], "interrupted")
                self.assertIsNone(resumed.audio("a", interrupted))
            finally:
                resumed.close()

    def test_maintenance_cleans_and_times_out_queue_during_blocked_inference(self):
        now = [100.0]
        entered = threading.Event()
        release = threading.Event()

        def fake(kind, data, checkpoint):
            if data == b"hold":
                entered.set()
                self.assertTrue(release.wait(3))
            return wav_bytes()

        with tempfile.TemporaryDirectory() as root:
            store = JobStore(Path(root), limits(queue_seconds=4, retain_seconds=2), fake, clock=lambda: now[0])
            store.start()
            try:
                done = store.submit("a", "text", b"done")
                until(lambda: store.get("a", done)["state"] == "done")
                hold = store.submit("a", "text", b"hold")
                self.assertTrue(entered.wait(3))
                waiting = store.submit("a", "text", b"wait")
                now[0] += 5
                until(lambda: store.lookup("a", done)[0] == 410)
                until(lambda: store.get("a", waiting)["error"] == "queue_timeout")
                self.assertEqual(store.get("a", hold)["state"], "running")
                self.assertFalse(release.is_set())
                self.assertTrue(store.health()["maintenance_alive"])
            finally:
                release.set()
                store.close()

    def test_cleanup_failure_is_diagnostic_and_maintenance_survives(self):
        with tempfile.TemporaryDirectory() as root:
            store = JobStore(Path(root), limits(), lambda *_: wav_bytes())
            store.start()
            original = store.cleanup
            calls = [0]

            def flaky():
                calls[0] += 1
                if calls[0] == 1:
                    raise OSError("injected cleanup failure")
                return original()

            try:
                with self.assertLogs("localtts.job_store", level="ERROR"), patch.object(store, "cleanup", side_effect=flaky):
                    until(lambda: store.health()["error_count"] >= 1)
                health = store.health()
                self.assertEqual(health["status"], "degraded")
                self.assertEqual(health["last_error"]["component"], "cleanup")
                self.assertEqual(health["last_error"]["type"], "OSError")
                self.assertTrue(health["maintenance_alive"])
                job = store.submit("a", "text", b"after")
                until(lambda: store.get("a", job)["state"] == "done")
            finally:
                store.close()

    def test_file_deletion_failure_retries_without_losing_job(self):
        now = [100.0]
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            store = JobStore(directory, limits(retain_seconds=2), lambda *_: wav_bytes(), clock=lambda: now[0])
            store.start()
            try:
                job = store.submit("a", "text", b"retain")
                until(lambda: store.get("a", job)["state"] == "done")
                original_unlink = Path.unlink
                failures = [0]
                target = directory / (job + ".input")

                def flaky_unlink(path, *args, **kwargs):
                    if path == target and failures[0] == 0:
                        failures[0] += 1
                        raise OSError("injected file deletion failure")
                    return original_unlink(path, *args, **kwargs)

                with self.assertLogs("localtts.job_store", level="ERROR"), patch.object(Path, "unlink", flaky_unlink):
                    now[0] += 3
                    until(lambda: store.health()["error_count"] >= 1)
                    self.assertEqual(store.get("a", job)["state"], "done")
                    self.assertTrue(store.health()["maintenance_alive"])
                until(lambda: store.lookup("a", job)[0] == 410)
                self.assertEqual(failures, [1])
            finally:
                store.close()

    def test_worker_storage_failure_is_diagnostic_and_next_job_runs(self):
        entered = threading.Event()
        release = threading.Event()

        def fake(kind, data, checkpoint):
            if data == b"hold":
                entered.set()
                self.assertTrue(release.wait(3))
            return wav_bytes()

        with tempfile.TemporaryDirectory() as root:
            store = JobStore(Path(root), limits(), fake)
            store.start()
            try:
                store.submit("a", "text", b"hold")
                self.assertTrue(entered.wait(3))
                broken = store.submit("a", "text", b"broken")
                original = store._input

                def failing_input(job_id):
                    if job_id == broken:
                        raise OSError("injected input failure")
                    return original(job_id)

                with self.assertLogs("localtts.job_store", level="ERROR"), patch.object(store, "_input", side_effect=failing_input):
                    release.set()
                    until(lambda: store.get("a", broken)["state"] == "failed")
                self.assertEqual(store.get("a", broken)["error"], "storage_error")
                self.assertEqual(store.health()["status"], "degraded")
                self.assertTrue(store.health()["worker_alive"])
                later = store.submit("a", "text", b"later")
                until(lambda: store.get("a", later)["state"] == "done")
            finally:
                release.set()
                store.close()

    def test_audio_and_recovery_reject_same_size_corruption(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            store = JobStore(directory, limits(), lambda *_: wav_bytes(b"aa"))
            store.start()
            try:
                downloaded = store.submit("a", "text", b"download")
                until(lambda: store.get("a", downloaded)["state"] == "done")
                (directory / (downloaded + ".wav")).write_bytes(wav_bytes(b"bb"))
                with self.assertLogs("localtts.job_store", level="ERROR"):
                    self.assertIsNone(store.audio("a", downloaded))
                self.assertEqual(store.get("a", downloaded)["error"], "invalid_wav")
                corrupt_on_restart = store.submit("a", "text", b"restart")
                until(lambda: store.get("a", corrupt_on_restart)["state"] == "done")
            finally:
                store.close()

            (directory / (corrupt_on_restart + ".wav")).write_bytes(wav_bytes(b"bb"))
            waiting = JobStore(directory, limits(), lambda *_: wav_bytes())
            waiting.start(worker=False)
            try:
                self.assertEqual(waiting.get("a", corrupt_on_restart)["error"], "invalid_wav")
                self.assertIsNone(waiting.audio("a", corrupt_on_restart))
                corrupt_input = waiting.submit("a", "text", b"original")
                (directory / (corrupt_input + ".input")).write_bytes(b"changed!")
                valid_input = waiting.submit("a", "text", b"good")
            finally:
                waiting.close()

            calls = []
            restored = JobStore(directory, limits(), lambda kind, data, check: calls.append(data) or wav_bytes())
            restored.start()
            try:
                until(lambda: restored.get("a", valid_input)["state"] == "done")
                self.assertEqual(restored.get("a", corrupt_input)["error"], "invalid_input")
                self.assertEqual(calls, [b"good"])
            finally:
                restored.close()
