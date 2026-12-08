"""Isolated BreezyVoice adapter; never downloads assets at runtime."""

from __future__ import annotations

import os
import sys
import time
import traceback
from pathlib import Path

from .core import Audio
from .text import normalize


PROMPT_TEXT = (
    "在密碼學中，加密是將明文資訊改變為難以讀取的密文內容，使之不可讀的方法。"
    "只有擁有解密方法的對象，經由解密過程，才能將密文還原為正常可讀的內容。"
)


def select_device(torch, requested: str) -> tuple[str, str]:
    if requested == "auto":
        if torch.cuda.is_available():
            return "cuda:0", "CUDA available; GPU first"
        return ("cpu", "MPS HiFT aten::unfold_backward previously failed; Hybrid MPS deferred"
                if torch.backends.mps.is_available() else "no compatible GPU available")
    if requested not in ("cpu", "cuda:0"):
        raise ValueError("僅支援 auto、cuda:0 或 cpu；MPS 路徑尚未通過驗證")
    if requested == "cuda:0" and not torch.cuda.is_available():
        raise RuntimeError("指定 CUDA，但 CUDA 不可用；未切換 CPU")
    return requested, f"explicit {requested} selection"


class BreezyVoice:
    def __init__(self, assets: Path, device: str = "auto"):
        assets = assets.resolve()
        source = assets / "source"
        model = assets / "checkpoint"
        required = [source / "single_inference.py", source / "data/example.wav",
                    model / "cosyvoice.yaml", model / "llm.pt", model / "flow.pt",
                    model / "hift.pt", model / "campplus.onnx",
                    model / "speech_tokenizer_v1.onnx", model / "spk2info.pt",
                    assets / "G2PWModel/version", assets / "bert-base-chinese/vocab.txt"]
        missing = [str(path) for path in required if not path.is_file()]
        if missing:
            raise FileNotFoundError("模型資產缺失：" + ", ".join(missing))
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        os.environ.setdefault("HF_HOME", str(assets / "hf-cache"))
        # The upstream frontend imports TN at module import time. Model input TN
        # is performed by localtts.text; this identity shim avoids a second,
        # untracked normalization pass in the inference environment.
        from scripts.generate_breezyvoice_p0b2 import install_identity_normalizer
        install_identity_normalizer()
        sys.path[:0] = [str(source), str(source / "third_party/Matcha-TTS")]
        import torch
        from cosyvoice.utils.file_utils import load_wav
        from g2pw import G2PWConverter
        import single_inference

        device, reason = select_device(torch, device)
        selected = torch.device(device)

        class SelectedModel(single_inference.CosyVoiceModel):
            def __init__(self, llm, flow, hift):
                self.device = selected
                self.llm, self.flow, self.hift = llm, flow, hift

        single_inference.CosyVoiceModel = SelectedModel
        started = time.perf_counter()
        self.model = single_inference.CustomCosyVoice(str(model))
        self.converter = G2PWConverter(model_dir=str(assets / "G2PWModel"),
                                       model_source=str(assets / "bert-base-chinese"))
        self.converter.num_workers = 0
        self.prompt_wav = load_wav(str(source / "data/example.wav"), 16000)
        self.prompt_text = single_inference.get_bopomofo_rare(
            self.model.frontend.text_normalize_new(PROMPT_TEXT, split=False), self.converter)
        self.torch = torch
        self.single = single_inference
        self.device = device
        self.events = [{"event": "device_selected", "requested": device, "actual": device,
                        "reason": reason, "load_seconds": time.perf_counter() - started}]
        self.components = {name: str(next(getattr(self.model.model, name).parameters()).device)
                           for name in ("llm", "flow", "hift")}
        if any(value != device for value in self.components.values()):
            raise RuntimeError(f"模型元件未依選定裝置載入：{self.components}")
        self.components["g2pw"] = "cpu"
        self.components["frontend_campplus_onnx"] = self.model.frontend.campplus_session.get_providers()
        self.components["frontend_tokenizer_onnx"] = self.model.frontend.speech_tokenizer_session.get_providers()
        self.events[0]["components"] = self.components
        self.events[0]["transfers"] = ["frontend CPU -> model " + device, "model " + device + " -> WAV CPU"]

    def synthesize(self, text: str) -> Audio:
        import numpy as np
        prepared, terms = normalize(text)
        started = time.perf_counter()
        try:
            model_text = self.single.get_bopomofo_rare(
                self.model.frontend.text_normalize_new(prepared, split=False), self.converter)
            speech = self.model.inference_zero_shot_no_normalize(
                model_text, self.prompt_text, self.prompt_wav)["tts_speech"]
            if self.device.startswith("cuda"):
                self.torch.cuda.synchronize()
            values = speech.detach().cpu().numpy().reshape(-1)
            if not np.isfinite(values).all() or not len(values):
                raise RuntimeError("模型音訊為空或非有限值")
            pcm = (values.clip(-1, 1) * 32767).astype("<i2")
            self.events.append({"event": "inference", "actual": self.device,
                                "components": self.components, "input": prepared,
                                "model_text": model_text,
                                "protected_terms": terms,
                                "seconds": time.perf_counter() - started,
                                "peak_vram_bytes": (self.torch.cuda.max_memory_allocated()
                                                    if self.device.startswith("cuda") else None)})
            return Audio(pcm.tobytes(), 22050)
        except Exception as exc:
            self.events.append({"event": "inference_failed", "actual": self.device,
                                "components": self.components, "reason": repr(exc),
                                "seconds": time.perf_counter() - started,
                                "peak_vram_bytes": (self.torch.cuda.max_memory_allocated()
                                                    if self.device.startswith("cuda") else None),
                                "fallback": "none; operator failure requires explicit review"})
            raise


class AutoFallback:
    """Retry only a recognized unsupported CUDA operator with a fresh CPU model."""

    def __init__(self, assets: Path):
        self.assets = assets
        self.last_device = "not_loaded"
        try:
            self.active = BreezyVoice(assets, "auto")
            self.last_device = self.active.device
            self.events = list(self.active.events)
        except RuntimeError as exc:
            original = traceback.format_exc()
            if not _unsupported_cuda(exc):
                raise
            self.events = [{"event": "fallback", "from": "cuda:0", "to": "cpu",
                            "phase": "model_load", "reason": str(exc), "original_traceback": original,
                            "quality_impact": "not measured; native CUDA produced no complete audio"}]
            self.last_device = "cpu"
            self.active = BreezyVoice(assets, "cpu")
            self.events.extend(self.active.events)

    @property
    def device(self):
        return self.active.device if self.active else self.last_device

    @property
    def components(self):
        return self.active.components if self.active else {}

    def synthesize(self, text: str) -> Audio:
        try:
            result = self.active.synthesize(text)
            self.events = list(self.active.events) if self.device == "cuda:0" else self.events + self.active.events[-1:]
            return result
        except RuntimeError as exc:
            original = traceback.format_exc()
            self.events = list(self.active.events)
            if self.device != "cuda:0" or not _unsupported_cuda(exc):
                raise
            self.events.append({"event": "fallback", "from": "cuda:0", "to": "cpu",
                                "reason": str(exc), "original_traceback": original,
                                "previous_components": self.components,
                                "quality_impact": "not measured; native CUDA produced no complete audio"})
            import gc
            old_torch = self.active.torch
            self.last_device = "cpu"
            self.active = None
            exc.__traceback__ = None
            gc.collect()
            try:
                old_torch.cuda.empty_cache()
            except Exception as cleanup_error:
                self.events.append({"event": "cuda_cleanup_failed", "reason": repr(cleanup_error)})
            self.active = BreezyVoice(self.assets, "cpu")
            self.events.extend(self.active.events)
            try:
                return self.active.synthesize(text)
            finally:
                self.events.extend(self.active.events[-1:])


def _unsupported_cuda(exc: RuntimeError) -> bool:
    message = str(exc).lower()
    return any(fragment in message for fragment in (
        "not implemented for 'cuda'", "not implemented for cuda",
        "no kernel image is available", "not compiled with cuda",
        "unsupported cuda operator", "no kernel found"))
