"""Persistent local job queue shared by the Web UI and Service API."""

from __future__ import annotations

import hashlib
import io
import json
import logging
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
UI_OWNER = "@local_ui"
LOG = logging.getLogger(__name__)


class CapacityError(Exception):
    """A configured test capacity was reached."""


class StoreBusyError(Exception):
    """Another process owns the data directory."""


class IntegrityError(Exception):
    """Persisted input or audio no longer matches its committed digest."""


class JobFailure(Exception):
    """A bounded, public error code from the inference adapter."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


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


def _valid_wav(source: Path | bytes) -> bool:
    try:
        with wave.open(io.BytesIO(source) if isinstance(source, bytes) else str(source), "rb") as wav:
            frames = wav.getnframes()
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 22050) or frames <= 0:
                return False
            read = 0
            while read < frames * 2:
                chunk = wav.readframes(min(8192, (frames * 2 - read) // 2))
                if not chunk:
                    break
                read += len(chunk)
            return read == frames * 2
    except (OSError, EOFError, wave.Error):
        return False


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
        self._maintenance_thread: threading.Thread | None = None
        self._db: sqlite3.Connection | None = None
        self._lock = None
        self._diagnostic: dict | None = None
        self._error_count = 0
        self._worker_enabled = False
        self._worker_context = threading.local()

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
                input_bytes INTEGER NOT NULL, wav_bytes INTEGER NOT NULL DEFAULT 0,
                input_sha256 TEXT, wav_sha256 TEXT, device_json TEXT, report_json TEXT)""")
            columns = {row["name"] for row in self._db.execute("PRAGMA table_info(jobs)")}
            for column in ("input_sha256", "wav_sha256", "device_json", "report_json"):
                if column not in columns:
                    self._db.execute(f"ALTER TABLE jobs ADD COLUMN {column} TEXT")
            self._recover()
            self._stop.clear()
            self._worker_enabled = worker
            if worker:
                self._thread = threading.Thread(target=self._work, name="localtts-job-worker", daemon=True)
                self._maintenance_thread = threading.Thread(target=self._maintain, name="localtts-job-maintenance", daemon=True)
                self._thread.start()
                self._maintenance_thread.start()
        except BaseException:
            self.close()
            if self._lock is None:
                lock.close()
            raise

    def close(self) -> None:
        self._stop.set()
        self._wake.set()
        for attr in ("_thread", "_maintenance_thread"):
            thread = getattr(self, attr)
            if thread is not None:
                thread.join(timeout=10)
                if thread.is_alive():
                    raise RuntimeError("job threads must stop before releasing data directory lock")
                setattr(self, attr, None)
        if self._db is not None:
            self._db.close()
            self._db = None
        if self._lock is not None:
            _unlock_file(self._lock)
            self._lock.close()
            self._lock = None
        self._worker_enabled = False

    def health(self) -> dict:
        with self._guard:
            worker_alive = self._thread.is_alive() if self._thread else False
            maintenance_alive = self._maintenance_thread.is_alive() if self._maintenance_thread else False
            status = "stopped" if self._db is None else "paused" if not self._worker_enabled else "ok" if worker_alive and maintenance_alive and self._error_count == 0 else "degraded"
            return {"status": status, "worker_alive": worker_alive,
                    "maintenance_alive": maintenance_alive, "error_count": self._error_count,
                    "last_error": dict(self._diagnostic) if self._diagnostic else None}

    def _record_error(self, component: str, exc: Exception) -> None:
        with self._guard:
            self._error_count += 1
            self._diagnostic = {"component": component, "type": type(exc).__name__, "at": self.clock()}
        LOG.error("job %s failure (%s)", component, type(exc).__name__)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *_):
        self.close()

    def _input(self, job_id: str) -> Path:
        return self.directory / (job_id + ".input")

    def _wav(self, job_id: str) -> Path:
        return self.directory / (job_id + ".wav")

    def submit(self, owner: str, kind: str, data: bytes, *, requested_device: str | None = None) -> str:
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
                device = json.dumps({"requested_device": requested_device, "actual_device": None,
                                     "components": {}, "device_events": []})
                db.execute("INSERT INTO jobs(id,owner,kind,state,created,updated,input_bytes,input_sha256,device_json) VALUES(?,?,?,'queued',?,?,?,?,?)", (job_id, owner, kind, now, now, len(data), _digest(data), device))
            except BaseException:
                path.unlink(missing_ok=True)
                raise
            self._wake.set()
            return job_id

    def get(self, owner: str, job_id: str) -> dict | None:
        with self._guard:
            row = self._required_db().execute("SELECT * FROM jobs WHERE id=? AND owner=?", (job_id, owner)).fetchone()
            return dict(row) if row else None

    def update_progress(self, job_id: str, processed: int, total: int) -> None:
        with self._guard:
            self._required_db().execute(
                "UPDATE jobs SET progress=?,updated=? WHERE id=? AND state IN ('running','cancel_requested')",
                (processed / total, self.clock(), job_id),
            )

    def update_device(self, job_id: str, detail: dict) -> None:
        with self._guard:
            self._required_db().execute(
                "UPDATE jobs SET device_json=?,updated=? WHERE id=?",
                (json.dumps(detail, ensure_ascii=False), self.clock(), job_id),
            )

    def current_job_id(self) -> str:
        """Identify the job to an adapter running on the sole worker thread."""
        return self._worker_context.job_id

    def update_report(self, job_id: str, report: dict) -> None:
        with self._guard:
            self._required_db().execute(
                "UPDATE jobs SET report_json=?,updated=? WHERE id=?",
                (json.dumps(report, ensure_ascii=False), self.clock(), job_id),
            )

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
            if not row or row["state"] != "done":
                return None
            try:
                data = self._wav(job_id).read_bytes()
                if len(data) != row["wav_bytes"] or _digest(data) != row["wav_sha256"] or not _valid_wav(data):
                    raise IntegrityError("invalid WAV")
            except (OSError, IntegrityError) as exc:
                self._record_error("audio_integrity", exc)
                now = self.clock()
                self._required_db().execute("UPDATE jobs SET state='failed',error='invalid_wav',updated=?,terminal=?,wav_bytes=0,wav_sha256=NULL WHERE id=? AND state='done'", (now, now, job_id))
                self._wav(job_id).unlink(missing_ok=True)
                return None
            return data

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
                db.execute("UPDATE jobs SET state='expired',updated=?,expired=?,input_bytes=0,wav_bytes=0,input_sha256=NULL,wav_sha256=NULL WHERE id=?", (now, now, row["id"]))
            db.execute("DELETE FROM jobs WHERE state='expired' AND expired + ? <= ?", (self.limits.tombstone_seconds, now))

    def _required_db(self) -> sqlite3.Connection:
        if self._db is None:
            raise RuntimeError("store is not started")
        return self._db

    def _recover(self) -> None:
        db = self._required_db()
        now = self.clock()
        db.execute("UPDATE jobs SET state='failed',error='interrupted',updated=?,terminal=? WHERE state IN ('running','cancel_requested')", (now, now))
        db.execute("UPDATE jobs SET state='cancelled',updated=?,terminal=? WHERE owner=? AND state='queued'",
                   (now, now, UI_OWNER))
        rows = db.execute("SELECT id,state,input_bytes,input_sha256,wav_bytes,wav_sha256 FROM jobs").fetchall()
        for row in rows:
            wav_path = self._wav(row["id"])
            if row["state"] == "done" and not self._file_matches(wav_path, row["wav_bytes"], row["wav_sha256"], wav=True):
                self._record_error("recovery_wav_integrity", IntegrityError("invalid WAV"))
                db.execute("UPDATE jobs SET state='failed',error='invalid_wav',updated=?,terminal=?,wav_bytes=0 WHERE id=?", (now, now, row["id"]))
                wav_path.unlink(missing_ok=True)
            elif row["state"] != "done":
                wav_path.unlink(missing_ok=True)
            if row["state"] == "queued" and not self._file_matches(self._input(row["id"]), row["input_bytes"], row["input_sha256"]):
                self._record_error("recovery_input_integrity", IntegrityError("invalid input"))
                db.execute("UPDATE jobs SET state='failed',error='invalid_input',updated=?,terminal=? WHERE id=?", (now, now, row["id"]))
        live = {row["id"] for row in db.execute("SELECT id FROM jobs WHERE state != 'expired'")}
        for path in self.directory.iterdir():
            if path.suffix == ".tmp" or (path.suffix in {".input", ".wav"} and path.stem not in live):
                path.unlink(missing_ok=True)
        self.cleanup()

    @staticmethod
    def _file_matches(path: Path, size: int, digest: str | None, *, wav: bool = False) -> bool:
        try:
            return digest is not None and path.stat().st_size == size and _file_digest(path) == digest and (not wav or _valid_wav(path))
        except OSError:
            return False

    def _maintain(self) -> None:
        while not self._stop.is_set():
            failed = False
            for component, action in (("queue_deadline", self._expire_queued), ("cleanup", self.cleanup)):
                try:
                    action()
                except Exception as exc:
                    failed = True
                    self._record_error(component, exc)
            self._stop.wait(0.5 if failed else 0.05)

    def _expire_queued(self) -> None:
        with self._guard:
            now = self.clock()
            self._required_db().execute(
                "UPDATE jobs SET state='failed',error='queue_timeout',updated=?,terminal=? WHERE state='queued' AND created + ? <= ?",
                (now, now, self.limits.queue_seconds, now),
            )

    def _work(self) -> None:
        while not self._stop.is_set():
            try:
                self._work_one()
            except Exception as exc:
                self._record_error("worker", exc)
                self._stop.wait(0.5)

    def _work_one(self) -> None:
        with self._guard:
            db = self._required_db()
            row = db.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY seq LIMIT 1").fetchone()
            if row is not None:
                now = self.clock()
                if now - row["created"] >= self.limits.queue_seconds:
                    db.execute("UPDATE jobs SET state='failed',error='queue_timeout',updated=?,terminal=? WHERE id=? AND state='queued'", (now, now, row["id"]))
                    return
                db.execute("UPDATE jobs SET state='running',started=?,updated=? WHERE id=? AND state='queued'", (now, now, row["id"]))
        if row is None:
            self._wake.wait(0.05)
            self._wake.clear()
            return
        job_id = row["id"]
        self._worker_context.job_id = job_id

        def checkpoint() -> bool:
            with self._guard:
                current = self._required_db().execute("SELECT state,started FROM jobs WHERE id=?", (job_id,)).fetchone()
                return current["state"] == "running" and self.clock() - current["started"] < self.limits.run_seconds

        try:
            data = self._input(job_id).read_bytes()
            if len(data) != row["input_bytes"] or _digest(data) != row["input_sha256"]:
                raise IntegrityError("invalid input")
            result = self.engine(row["kind"], data, checkpoint)
            if not isinstance(result, bytes) or not _valid_wav(result):
                raise ValueError("engine must return complete WAV bytes")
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
                    db.execute("UPDATE jobs SET state='done',progress=1,wav_bytes=?,wav_sha256=?,updated=?,terminal=? WHERE id=? AND state='running'", (len(result), _digest(result), now, now, job_id))
        except Exception as exc:
            if isinstance(exc, (OSError, sqlite3.Error)):
                self._record_error("worker_storage", exc)
            elif isinstance(exc, IntegrityError):
                self._record_error("worker_input_integrity", exc)
            with self._guard:
                now = self.clock()
                current = db.execute("SELECT state,started FROM jobs WHERE id=?", (job_id,)).fetchone()
                state = "cancelled" if current["state"] == "cancel_requested" else "failed"
                error = None if state == "cancelled" else ("execution_timeout" if now - current["started"] >= self.limits.run_seconds else "output_capacity" if isinstance(exc, CapacityError) else "invalid_input" if isinstance(exc, IntegrityError) else "storage_error" if isinstance(exc, (OSError, sqlite3.Error)) else exc.code if isinstance(exc, JobFailure) else "engine_error")
                db.execute("UPDATE jobs SET state=?,error=?,updated=?,terminal=? WHERE id=? AND state IN ('running','cancel_requested')", (state, error, now, now, job_id))
                self._wav(job_id).unlink(missing_ok=True)
        finally:
            del self._worker_context.job_id
