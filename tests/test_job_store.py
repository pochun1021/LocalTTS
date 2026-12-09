"""Fake-engine checks for the internal Phase B queue (no model or HTTP jobs)."""

import io
import sqlite3
import tempfile
import threading
import time
import unittest
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from localtts.job_store import CapacityError, JobLimits, JobStore, StoreBusyError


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
                self.assertEqual(order, [b"first", b"second", b"third"])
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
