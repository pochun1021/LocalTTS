"""Single-slot legacy Web workflow backed by the shared Service API worker."""

from __future__ import annotations

import json
import secrets
import threading

from .core import InputError, parse_srt
from .job_store import CapacityError, JobStore, UI_OWNER
from .web import MAX_INPUT_BYTES, MAX_TIMELINE_MS


class StoreWorkflow:
    def __init__(self, store: JobStore):
        self.store = store
        self.token = secrets.token_urlsafe(32)
        self._owner = UI_OWNER
        self._lock = threading.Lock()
        self._job_id: str | None = None
        self._total = 0

    def start(self, data: bytes) -> None:
        if len(data) > MAX_INPUT_BYTES:
            raise InputError("SRT 超過 1 MiB 上限")
        cues = parse_srt(data)
        if cues[-1].end_ms > MAX_TIMELINE_MS:
            raise InputError("字幕時間軸超過 10 分鐘上限")
        with self._lock:
            if self._job_id:
                row = self.store.get(self._owner, self._job_id)
                if row and row["state"] in {"queued", "running", "cancel_requested"}:
                    raise RuntimeError("已有生成工作正在執行")
            try:
                job_id = self.store.submit(self._owner, "srt", data,
                                           requested_device=getattr(self.store.engine, "device", "auto"))
            except CapacityError as exc:
                raise RuntimeError("已有生成工作正在執行") from exc
            self._job_id = job_id
            self._total = len(cues)

    def snapshot(self) -> dict:
        with self._lock:
            if self._job_id is None:
                return {"state": "idle", "processed": 0, "total": 0, "overflow_count": 0}
            row = self.store.get(self._owner, self._job_id)
            if row is None or row["state"] == "expired":
                self._job_id = None
                return {"state": "idle", "processed": 0, "total": 0, "overflow_count": 0}
            report = json.loads(row["report_json"]) if row["report_json"] else {}
            device = json.loads(row["device_json"]) if row["device_json"] else {}
            state = row["state"]
            result = {"state": "running" if state in {"queued", "running", "cancel_requested"} else state,
                      "processed": report.get("processed", round(row["progress"] * self._total)),
                      "total": self._total,
                      "overflow_count": report.get("overflow_count", 0)}
            if state in {"done", "failed", "cancelled"}:
                result.update(report)
                result["device"] = device.get("actual_device", "not_loaded")
                result["components"] = device.get("components", {})
                result["device_events"] = device.get("device_events", [])
                if state == "failed" and not report.get("errors"):
                    result["errors"] = [{"reason": row["error"] or "engine_error"}]
            return result

    def download(self) -> bytes | None:
        with self._lock:
            if self._job_id is None:
                return None
            return self.store.audio(self._owner, self._job_id)
