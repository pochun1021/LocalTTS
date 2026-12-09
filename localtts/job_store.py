"""Internal persistent job queue. HTTP and model adapters belong to later phases."""

from __future__ import annotations

import os
import sqlite3
import threading
import time
import uuid
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


TERMINAL = frozenset({"done", "failed", "cancelled"})


class CapacityError(Exception):
    """A configured test capacity was reached."""


class StoreBusyError(Exception):
    """Another process owns the data directory."""


@dataclass(frozen=True)
class JobLimits:
    # Explicit values are required: production capacity needs separate approval.
    max_active: int
    max_input_bytes: int
    max_disk_bytes: int
    queue_seconds: float
    run_seconds: float
    retain_seconds: float
    tombstone_seconds: float

    def __post_init__(self) -> None:
        if any(value <= 0 for value in vars(self).values()):
            raise ValueError("all job limits must be positive")


def _lock_file(file) -> None:
    if os.name == "nt":
        import msvcrt

        file.seek(0)
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise StoreBusyError("data directory is already in use") from exc
    else:
        import fcntl

        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise StoreBusyError("data directory is already in use") from exc


def _unlock_file(file) -> None:
    if os.name == "nt":
        import msvcrt

        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(file, fcntl.LOCK_UN)


def _atomic_write(path: Path, data: bytes) -> None:
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temp.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        # Directory sync is available on POSIX; Windows replace remains atomic.
        if os.name != "nt":
            fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    finally:
        temp.unlink(missing_ok=True)


def _valid_wav(path: Path) -> bool:
    try:
        with wave.open(str(path), "rb") as wav:
            frames = wav.getnframes()
            return (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, 22050) and frames > 0 and len(wav.readframes(frames)) == frames * 2
    except (OSError, EOFError, wave.Error):
        return False


class JobStore:
    """Single-process worker and SQLite state; engine(kind, input, checkpoint) returns WAV."""

    def __init__(self, directory: Path, limits: JobLimits, engine: Callable[[str, bytes, Callable[[], bool]], bytes], *, clock: Callable[[], float] = time.time):
        self.directory = Path(directory)
        self.limits = limits
        self.engine = engine
        self.clock = clock
        self._guard = threading.RLock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._db: sqlite3.Connection | None = None
        self._lock = None

    def start(self, *, worker: bool = True) -> None:
        if self._db is not None:
            raise RuntimeError("store is already started")
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.directory.chmod(0o700)
        lock = (self.directory / ".lock").open("a+b")
        try:
            if lock.tell() == 0:
                lock.write(b"0")
                lock.flush()
            _lock_file(lock)
            self._lock = lock
            self._db = sqlite3.connect(self.directory / "jobs.sqlite3", check_same_thread=False, isolation_level=None)
            self._db.row_factory = sqlite3.Row
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA synchronous=FULL")
            self._db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL,
                owner TEXT NOT NULL, kind TEXT NOT NULL, state TEXT NOT NULL,
                created REAL NOT NULL, updated REAL NOT NULL, started REAL,
                terminal REAL, expired REAL, error TEXT, progress REAL NOT NULL DEFAULT 0,
                input_bytes INTEGER NOT NULL, wav_bytes INTEGER NOT NULL DEFAULT 0)""")
            self._recover()
            self._stop.clear()
            if worker:
                self._thread = threading.Thread(target=self._work, name="localtts-job-worker", daemon=True)
                self._thread.start()
        except BaseException:
            self.close()
            if self._lock is None:
                lock.close()
            raise

    def close(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=10)
            if self._thread.is_alive():
                raise RuntimeError("worker must stop before releasing data directory lock")
            self._thread = None
        if self._db is not None:
            self._db.close()
            self._db = None
        if self._lock is not None:
            _unlock_file(self._lock)
            self._lock.close()
            self._lock = None

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *_):
        self.close()

    def _input(self, job_id: str) -> Path:
        return self.directory / (job_id + ".input")

    def _wav(self, job_id: str) -> Path:
        return self.directory / (job_id + ".wav")

    def submit(self, owner: str, kind: str, data: bytes) -> str:
        if not owner or not kind or not isinstance(data, bytes) or not data:
            raise ValueError("owner, kind and nonempty bytes are required")
        if len(data) > self.limits.max_input_bytes:
            raise CapacityError("input_limit")
        with self._guard:
            db = self._required_db()
            active = db.execute("SELECT COUNT(*) FROM jobs WHERE state IN ('queued','running','cancel_requested')").fetchone()[0]
            used = db.execute("SELECT COALESCE(SUM(input_bytes+wav_bytes),0) FROM jobs WHERE state != 'expired'").fetchone()[0]
            if active >= self.limits.max_active or used + len(data) > self.limits.max_disk_bytes:
                raise CapacityError("capacity_full")
            job_id = uuid.uuid4().hex
            path = self._input(job_id)
            _atomic_write(path, data)
            now = self.clock()
            try:
                db.execute("INSERT INTO jobs(id,owner,kind,state,created,updated,input_bytes) VALUES(?,?,?,'queued',?,?,?)", (job_id, owner, kind, now, now, len(data)))
            except BaseException:
                path.unlink(missing_ok=True)
                raise
            self._wake.set()
            return job_id

    def get(self, owner: str, job_id: str) -> dict | None:
        with self._guard:
            row = self._required_db().execute("SELECT * FROM jobs WHERE id=? AND owner=?", (job_id, owner)).fetchone()
            return dict(row) if row else None

    def lookup(self, owner: str, job_id: str) -> tuple[int, dict | None]:
        """Return the Phase C adapter's intended 200/410/404 lookup result."""
        row = self.get(owner, job_id)
        if row is None:
            return 404, None
        if row["state"] == "expired":
            return 410, None
        return 200, row

    def audio(self, owner: str, job_id: str) -> bytes | None:
        with self._guard:
            row = self.get(owner, job_id)
            return self._wav(job_id).read_bytes() if row and row["state"] == "done" else None

    def cancel(self, owner: str, job_id: str) -> int:
        """Return proposed HTTP status: 202, 200, 409 or 404 (Phase C adapter)."""
        with self._guard:
            row = self.get(owner, job_id)
            if row is None:
                return 404
            state = row["state"]
            if state == "cancelled":
                return 200
            if state in TERMINAL or state == "expired":
                return 409
            if state == "cancel_requested":
                return 202
            now = self.clock()
            next_state = "cancelled" if state == "queued" else "cancel_requested"
            self._required_db().execute("UPDATE jobs SET state=?,updated=?,terminal=? WHERE id=? AND state=?", (next_state, now, now if next_state == "cancelled" else None, job_id, state))
            self._wake.set()
            return 200 if next_state == "cancelled" else 202

    def cleanup(self) -> None:
        with self._guard:
            db = self._required_db()
            now = self.clock()
            for row in db.execute("SELECT * FROM jobs WHERE state IN ('done','failed','cancelled') AND terminal + ? <= ?", (self.limits.retain_seconds, now)).fetchall():
                self._input(row["id"]).unlink(missing_ok=True)
                self._wav(row["id"]).unlink(missing_ok=True)
                db.execute("UPDATE jobs SET state='expired',updated=?,expired=?,input_bytes=0,wav_bytes=0 WHERE id=?", (now, now, row["id"]))
            db.execute("DELETE FROM jobs WHERE state='expired' AND expired + ? <= ?", (self.limits.tombstone_seconds, now))

    def _required_db(self) -> sqlite3.Connection:
        if self._db is None:
            raise RuntimeError("store is not started")
        return self._db

    def _recover(self) -> None:
        db = self._required_db()
        now = self.clock()
        db.execute("UPDATE jobs SET state='failed',error='interrupted',updated=?,terminal=? WHERE state IN ('running','cancel_requested')", (now, now))
        rows = db.execute("SELECT id,state,wav_bytes FROM jobs").fetchall()
        for row in rows:
            wav_path = self._wav(row["id"])
            if row["state"] == "done" and (not _valid_wav(wav_path) or wav_path.stat().st_size != row["wav_bytes"]):
                db.execute("UPDATE jobs SET state='failed',error='invalid_wav',updated=?,terminal=?,wav_bytes=0 WHERE id=?", (now, now, row["id"]))
                wav_path.unlink(missing_ok=True)
            elif row["state"] != "done":
                wav_path.unlink(missing_ok=True)
            if row["state"] == "queued" and not self._input(row["id"]).is_file():
                db.execute("UPDATE jobs SET state='failed',error='missing_input',updated=?,terminal=? WHERE id=?", (now, now, row["id"]))
        live = {row["id"] for row in db.execute("SELECT id FROM jobs WHERE state != 'expired'")}
        for path in self.directory.iterdir():
            if path.suffix == ".tmp" or (path.suffix in {".input", ".wav"} and path.stem not in live):
                path.unlink(missing_ok=True)
        self.cleanup()

    def _work(self) -> None:
        while not self._stop.is_set():
            self.cleanup()
            with self._guard:
                db = self._required_db()
                row = db.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY seq LIMIT 1").fetchone()
                if row is not None:
                    now = self.clock()
                    if now - row["created"] >= self.limits.queue_seconds:
                        db.execute("UPDATE jobs SET state='failed',error='queue_timeout',updated=?,terminal=? WHERE id=?", (now, now, row["id"]))
                        continue
                    db.execute("UPDATE jobs SET state='running',started=?,updated=? WHERE id=? AND state='queued'", (now, now, row["id"]))
            if row is None:
                self._wake.wait(0.05)
                self._wake.clear()
                continue
            job_id = row["id"]

            def checkpoint() -> bool:
                with self._guard:
                    current = self._required_db().execute("SELECT state,started FROM jobs WHERE id=?", (job_id,)).fetchone()
                    return current["state"] == "running" and self.clock() - current["started"] < self.limits.run_seconds

            try:
                result = self.engine(row["kind"], self._input(job_id).read_bytes(), checkpoint)
                if not isinstance(result, bytes):
                    raise ValueError("engine must return WAV bytes")
                with self._guard:
                    current = db.execute("SELECT state,started FROM jobs WHERE id=?", (job_id,)).fetchone()
                    now = self.clock()
                    if current["state"] == "cancel_requested":
                        db.execute("UPDATE jobs SET state='cancelled',updated=?,terminal=? WHERE id=?", (now, now, job_id))
                    elif now - current["started"] >= self.limits.run_seconds:
                        db.execute("UPDATE jobs SET state='failed',error='execution_timeout',updated=?,terminal=? WHERE id=?", (now, now, job_id))
                    elif current["state"] == "running":
                        used = db.execute("SELECT COALESCE(SUM(input_bytes+wav_bytes),0) FROM jobs WHERE state != 'expired'").fetchone()[0]
                        if used + len(result) > self.limits.max_disk_bytes:
                            raise CapacityError("output_capacity")
                        _atomic_write(self._wav(job_id), result)
                        if not _valid_wav(self._wav(job_id)):
                            self._wav(job_id).unlink(missing_ok=True)
                            raise ValueError("invalid WAV")
                        db.execute("UPDATE jobs SET state='done',progress=1,wav_bytes=?,updated=?,terminal=? WHERE id=? AND state='running'", (len(result), now, now, job_id))
            except Exception as exc:
                with self._guard:
                    now = self.clock()
                    current = db.execute("SELECT state,started FROM jobs WHERE id=?", (job_id,)).fetchone()
                    state = "cancelled" if current["state"] == "cancel_requested" else "failed"
                    error = None if state == "cancelled" else ("execution_timeout" if now - current["started"] >= self.limits.run_seconds else "output_capacity" if isinstance(exc, CapacityError) else "engine_error")
                    db.execute("UPDATE jobs SET state=?,error=?,updated=?,terminal=? WHERE id=? AND state IN ('running','cancel_requested')", (state, error, now, now, job_id))
                    self._wav(job_id).unlink(missing_ok=True)
