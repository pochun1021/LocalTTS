"""Validated SRT input and frame-accurate, all-or-nothing WAV rendering."""

from __future__ import annotations

import audioop
import io
import re
import struct
import wave
from dataclasses import dataclass
from typing import Callable, Protocol


STAMP = re.compile(r"^(\d{2}):(\d{2}):(\d{2}),(\d{3})$")


class InputError(ValueError):
    pass


@dataclass(frozen=True)
class Cue:
    number: int
    start_ms: int
    end_ms: int
    text: str


@dataclass(frozen=True)
class Audio:
    pcm: bytes
    sample_rate: int
    channels: int = 1
    sample_width: int = 2


class Engine(Protocol):
    def synthesize(self, text: str) -> Audio: ...


def _milliseconds(value: str, number: int) -> int:
    match = STAMP.fullmatch(value.strip())
    if not match:
        raise InputError(f"第 {number} 段時間戳格式無效：{value}")
    hour, minute, second, milli = map(int, match.groups())
    if minute > 59 or second > 59:
        raise InputError(f"第 {number} 段時間戳超出範圍")
    return ((hour * 60 + minute) * 60 + second) * 1000 + milli


def parse_srt(data: bytes) -> list[Cue]:
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InputError("僅支援 UTF-8 或 UTF-8 BOM 編碼") from exc
    if not content.strip():
        raise InputError("字幕檔為空")
    cues: list[Cue] = []
    for block in re.split(r"\n\s*\n", content.replace("\r\n", "\n").replace("\r", "\n").strip()):
        lines = block.split("\n")
        number = len(cues) + 1
        if len(lines) < 3 or not lines[0].strip().isdigit():
            raise InputError(f"第 {number} 段缺少 SRT 編號或字幕文字")
        pair = re.fullmatch(r"(.+?)\s*-->\s*(.+)", lines[1])
        if not pair:
            raise InputError(f"第 {number} 段時間戳格式無效")
        start = _milliseconds(pair[1], number)
        end = _milliseconds(pair[2], number)
        if end <= start:
            raise InputError(f"第 {number} 段結束時間必須晚於開始時間")
        if cues and start < cues[-1].start_ms:
            raise InputError(f"第 {number} 段開始時間早於前段；不會自行排序")
        if cues and start < cues[-1].end_ms:
            raise InputError(f"第 {number} 段與第 {cues[-1].number} 段重疊")
        text = "\n".join(lines[2:]).strip()
        if not text:
            raise InputError(f"第 {number} 段沒有可配音文字")
        cues.append(Cue(number, start, end, text))
    return cues


def _frame(ms: int, rate: int) -> int:
    return (ms * rate + 500) // 1000


def _mono_16k(audio: Audio, target_rate: int) -> bytes:
    if audio.sample_rate <= 0 or audio.channels not in (1, 2) or audio.sample_width not in (1, 2, 3, 4):
        raise ValueError("不支援的模型音訊格式")
    if len(audio.pcm) % (audio.channels * audio.sample_width):
        raise ValueError("模型音訊影格不完整")
    pcm = audio.pcm
    if audio.channels == 2:
        pcm = audioop.tomono(pcm, audio.sample_width, 0.5, 0.5)
    if audio.sample_width != 2:
        pcm = audioop.lin2lin(pcm, audio.sample_width, 2)
    if audio.sample_rate != target_rate:
        pcm, _ = audioop.ratecv(pcm, 2, 1, audio.sample_rate, target_rate, None)
    return pcm


def render(cues: list[Cue], engine: Engine, *, rate: int = 22050,
           progress: Callable[[int, int, int], None] | None = None) -> tuple[bytes | None, dict]:
    if not cues or rate <= 0:
        raise ValueError("需要有效字幕及取樣率")
    pieces: list[tuple[int, bytes]] = []
    overflows: list[dict] = []
    errors: list[dict] = []
    measurements: list[dict] = []
    import time
    for cue in cues:
        start, end = _frame(cue.start_ms, rate), _frame(cue.end_ms, rate)
        try:
            begun = time.perf_counter()
            audio = engine.synthesize(cue.text)
            elapsed = time.perf_counter() - begun
            pcm = _mono_16k(audio, rate)
            raw_frames = len(pcm) // 2
            if not raw_frames:
                raise ValueError("模型回傳空音訊")
            raw_onset = next((index for index, (sample,) in enumerate(struct.iter_unpack("<h", pcm))
                              if abs(sample) > 64), None)
            if raw_onset is None:
                raise ValueError("模型回傳全靜音或低於完整性門檻的音訊")
            # Preserve 50 ms before the first detected signal to avoid cutting
            # quiet consonant onsets while aligning audible speech to the cue.
            trimmed = max(0, raw_onset - _frame(50, rate))
            pcm = pcm[trimmed * 2:]
            frames = len(pcm) // 2
            measurements.append({"number": cue.number, "requested_start_ms": cue.start_ms,
                                 "placed_start_frame": start, "duration_ms": frames * 1000 / rate,
                                 "raw_duration_ms": raw_frames * 1000 / rate,
                                 "trimmed_leading_ms": trimmed * 1000 / rate,
                                 "generation_seconds": elapsed, "rtf": elapsed / (raw_frames / rate)})
            onset = raw_onset - trimmed
            last = max(index for index, (sample,) in enumerate(struct.iter_unpack("<h", pcm))
                       if abs(sample) > 64)
            measurements[-1]["detected_onset_ms"] = (start + onset) * 1000 / rate
            measurements[-1]["onset_deviation_ms"] = (start + onset) * 1000 / rate - cue.start_ms
            measurements[-1]["detected_end_ms"] = (start + last + 1) * 1000 / rate
            if frames > end - start:
                overflows.append({"number": cue.number, "available_ms": (end - start) * 1000 / rate,
                                  "actual_ms": frames * 1000 / rate,
                                  "excess_ms": (frames - (end - start)) * 1000 / rate})
            else:
                pieces.append((start, pcm))
        except Exception as exc:
            errors.append({"number": cue.number, "reason": f"{type(exc).__name__}: {exc}"})
        if progress:
            progress(cue.number, len(cues), len(overflows))
    report = {"processed": len(cues), "total": len(cues), "overflow_count": len(overflows),
              "overflows": overflows, "errors": errors, "segments": measurements,
              "sample_rate": rate, "speed_adjustment": "disabled"}
    if overflows or errors:
        return None, report
    total = _frame(cues[-1].end_ms, rate)
    result = bytearray(total * 2)
    for start, pcm in pieces:
        result[start * 2:start * 2 + len(pcm)] = pcm
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(result)
    report["wav_frames"] = total
    report["wav_duration_ms"] = total * 1000 / rate
    first = next((item["detected_onset_ms"] for item in measurements
                  if item["detected_onset_ms"] is not None), None)
    last_end_ms = max((item["detected_end_ms"] for item in measurements), default=0)
    report["leading_silence_ms"] = first
    report["trailing_silence_ms"] = total * 1000 / rate - last_end_ms
    return output.getvalue(), report
