"""Existing local inference engine wired to the persistent API worker."""

from __future__ import annotations

import io
import wave
from pathlib import Path

from .core import _mono_16k, parse_srt, render
from .job_store import JobFailure, JobStore


def _wav(pcm: bytes) -> bytes:
    if not pcm or not any(pcm):
        raise JobFailure("empty_audio")
    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(22050)
        stream.writeframes(pcm)
    return output.getvalue()


class ServiceEngine:
    def __init__(self, assets: Path, device: str = "auto"):
        self.assets = assets
        self.device = device
        self.store: JobStore | None = None
        self._engine = None

    def __call__(self, kind: str, data: bytes, checkpoint) -> bytes:
        if self.store is None:
            raise RuntimeError("service engine has no JobStore")
        job_id = self.store.current_job_id()
        if not checkpoint():
            raise JobFailure("job_stopped")
        try:
            if self._engine is None:
                from .breezyvoice import AutoFallback, BreezyVoice
                self._engine = AutoFallback(self.assets) if self.device == "auto" else BreezyVoice(self.assets, self.device)
            self._record(job_id)
            if kind == "text":
                text = data.decode("utf-8")
                audio = self._engine.synthesize(text)
                if not checkpoint():
                    raise JobFailure("job_stopped")
                return _wav(_mono_16k(audio, 22050))
            if kind == "srt":
                cues = parse_srt(data)

                def progress(done: int, total: int, _overflows: int) -> None:
                    self.store.update_progress(job_id, done, total)
                    self.store.update_report(job_id, {"processed": done, "total": total,
                                                      "overflow_count": _overflows})
                    self._record(job_id)
                    if not checkpoint():
                        raise JobFailure("job_stopped")

                wav, report = render(cues, self._engine, progress=progress)
                self.store.update_report(job_id, report)
                if wav is None:
                    raise JobFailure("srt_render_failed")
                return wav
            raise JobFailure("invalid_kind")
        finally:
            self._record(job_id)

    def _record(self, job_id: str) -> None:
        if self._engine is None or self.store is None:
            return
        self.store.update_device(job_id, {
            "requested_device": self.device,
            "actual_device": self._engine.device,
            "components": self._engine.components,
            "device_events": self._engine.events,
        })
