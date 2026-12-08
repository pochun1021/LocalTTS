import io
import unittest
import wave
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

from localtts.core import Audio, InputError, parse_srt, render
from localtts.breezyvoice import AutoFallback, BreezyVoice, select_device
from localtts.text import normalize
from localtts.web import LazyEngine, RESULT_TTL_SECONDS, Workflow


def srt(rows):
    return ("\n\n".join(f"{i}\n{start} --> {end}\n{text}"
                      for i, start, end, text in rows) + "\n").encode()


class FakeEngine:
    def __init__(self, frames=100, fail=""):
        self.frames = frames
        self.fail = fail
        self.calls = []

    def synthesize(self, text):
        self.calls.append(text)
        if text == self.fail:
            raise RuntimeError("fake inference failure")
        return Audio(b"\x64\x00" * self.frames, 1000)


class SrtTests(unittest.TestCase):
    def test_bom_multiline_and_milliseconds(self):
        cues = parse_srt(b"\xef\xbb\xbf" + srt([
            (1, "00:00:00,125", "00:00:01,125", "第一行\n第二行"),
            (2, "00:00:01,125", "00:00:02,000", "下一段")]))
        self.assertEqual((cues[0].start_ms, cues[0].end_ms, cues[0].text),
                         (125, 1125, "第一行\n第二行"))
        self.assertEqual(parse_srt(srt([(42, "00:00:00,000", "00:00:01,000", "文字")]))[0].number, 1)

    def test_reject_bad_inputs_before_inference(self):
        good = srt([(1, "00:00:01,000", "00:00:02,000", "一")])
        bad = [b"", b"\xff", b"nonsense", good.replace(b"\xe4\xb8\x80", b" "),
               good.replace(b"00:00:02,000", b"00:00:01,000"),
               good.replace(b"00:00:01,000", b"00:99:01,000")]
        for item in bad:
            with self.subTest(item=item), self.assertRaises(InputError):
                parse_srt(item)
        first = (1, "00:00:02,000", "00:00:03,000", "一")
        for second in [(2, "00:00:01,000", "00:00:01,500", "二"),
                       (2, "00:00:02,500", "00:00:04,000", "二")]:
            with self.assertRaises(InputError):
                parse_srt(srt([first, second]))


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.cues = parse_srt(srt([(1, "00:00:01,000", "00:00:02,000", "一"),
                                  (2, "00:00:03,000", "00:00:04,000", "二")]))

    def test_timeline_and_silence(self):
        wav, report = render(self.cues, FakeEngine(500), rate=1000)
        self.assertIsNotNone(wav)
        with wave.open(io.BytesIO(wav)) as reader:
            self.assertEqual((reader.getframerate(), reader.getnframes()), (1000, 4000))
            pcm = reader.readframes(4000)
        for start, end, nonzero in [(0, 1000, False), (1000, 1500, True),
                                     (1500, 3000, False), (3000, 3500, True),
                                     (3500, 4000, False)]:
            self.assertEqual(any(pcm[start * 2:end * 2]), nonzero)
        self.assertEqual([x["placed_start_frame"] for x in report["segments"]], [1000, 3000])
        self.assertAlmostEqual(report["leading_silence_ms"], 1000)
        self.assertAlmostEqual(report["trailing_silence_ms"], 500)

    def test_stereo_input_is_converted_to_mono(self):
        class Stereo:
            def synthesize(self, text):
                return Audio(b"\x64\x00\x64\x00" * 100, 1000, channels=2)
        wav, report = render(self.cues, Stereo(), rate=1000)
        self.assertEqual(report["overflow_count"], 0)
        with wave.open(io.BytesIO(wav)) as reader:
            self.assertEqual(reader.getnchannels(), 1)

    def test_model_leading_silence_is_trimmed_with_preroll(self):
        class Delayed:
            def synthesize(self, text):
                return Audio(b"\x00\x00" * 800 + b"\x64\x00" * 100, 1000)

        wav, report = render(self.cues, Delayed(), rate=1000)
        self.assertIsNotNone(wav)
        self.assertEqual(report["segments"][0]["trimmed_leading_ms"], 750)
        self.assertEqual(report["segments"][0]["onset_deviation_ms"], 50)

    def test_overflow_and_error_never_publish_partial_wav(self):
        engine = FakeEngine(1100, "二")
        wav, report = render(self.cues, engine, rate=1000)
        self.assertIsNone(wav)
        self.assertEqual(engine.calls, ["一", "二"])
        self.assertEqual(report["overflow_count"], 1)
        self.assertAlmostEqual(report["overflows"][0]["excess_ms"], 100)
        self.assertEqual(report["errors"][0]["number"], 2)

    def test_multiple_overflows(self):
        wav, report = render(self.cues, FakeEngine(1200), rate=1000)
        self.assertIsNone(wav)
        self.assertEqual([x["number"] for x in report["overflows"]], [1, 2])

    def test_backend_replacement_and_later_inference_failure(self):
        first = FakeEngine(500)
        second = FakeEngine(500)
        original, _ = render(self.cues, first, rate=1000)
        replacement, _ = render(self.cues, second, rate=1000)
        self.assertEqual(original, replacement)
        self.assertEqual(first.calls, second.calls)
        failed, report = render(self.cues, FakeEngine(500, "二"), rate=1000)
        self.assertIsNone(failed)
        self.assertEqual(report["errors"][0]["number"], 2)


class TextTests(unittest.TestCase):
    def test_protection_and_numbers(self):
        self.assertEqual(normalize("請用 GPT-4，價格 250 元，Wi-Fi 與 USB-C。"),
                         ("請用 GPT-4，價格 兩百五十 元，Wi-Fi 與 USB-C。", ["GPT-4", "Wi-Fi", "USB-C"]))
        self.assertEqual(normalize("GPT-40 與 3.5"), ("GPT-40 與 三點五", []))
        self.assertEqual(normalize("票價1,280元，2026年12月7日。"),
                         ("票價一千兩百八十元，二零二六年十二月七日。", []))

    def test_marker_loss_is_error(self):
        with self.assertRaises(ValueError):
            normalize("Wi-Fi", external=lambda _: "")


class WorkflowTests(unittest.TestCase):
    def test_rejects_large_input_and_long_timeline(self):
        flow = Workflow(FakeEngine())
        with self.assertRaises(InputError):
            flow.start(b"x" * (1024 * 1024 + 1))
        with self.assertRaises(InputError):
            flow.start(srt([(1, "00:00:00,000", "00:11:00,000", "太長")]))

    def test_progress_updates_during_work(self):
        entered = [threading.Event(), threading.Event()]
        release = [threading.Event(), threading.Event()]

        class Slow:
            def __init__(self):
                self.index = 0

            def synthesize(self, text):
                index = self.index
                self.index += 1
                entered[index].set()
                if not release[index].wait(2):
                    raise RuntimeError("test timed out")
                return Audio(b"\x64\x00" * 100, 1000)

        flow = Workflow(Slow())
        flow.start(srt([(1, "00:00:00,000", "00:00:01,000", "一"),
                        (2, "00:00:01,000", "00:00:02,000", "二")]))
        self.assertTrue(entered[0].wait(1))
        self.assertEqual((flow.snapshot()["processed"], flow.snapshot()["total"]), (0, 2))
        release[0].set()
        self.assertTrue(entered[1].wait(1))
        self.assertEqual(flow.snapshot()["processed"], 1)
        release[1].set()
        for _ in range(100):
            if flow.snapshot()["state"] == "done":
                break
            time.sleep(0.01)
        self.assertEqual((flow.snapshot()["processed"], flow.snapshot()["state"]), (2, "done"))

    def test_result_expires(self):
        flow = Workflow(FakeEngine())
        flow.wav = b"wav"
        flow.job["state"] = "done"
        flow.finished = time.monotonic() - RESULT_TTL_SECONDS - 1
        self.assertEqual(flow.snapshot()["state"], "idle")
        self.assertIsNone(flow.wav)

    def test_model_load_error_is_reported_in_job(self):
        def missing():
            raise FileNotFoundError("模型資產缺失")

        flow = Workflow(LazyEngine(missing))
        flow.start(srt([(1, "00:00:00,000", "00:00:01,000", "一")]))
        for _ in range(100):
            if flow.snapshot()["state"] == "failed":
                break
            time.sleep(0.01)
        self.assertEqual(flow.snapshot()["state"], "failed")
        self.assertIn("模型資產缺失", flow.snapshot()["errors"][0]["reason"])
        self.assertIsNone(flow.wav)


class DeviceTests(unittest.TestCase):
    def test_device_selection(self):
        class Torch:
            class cuda:
                available = False

                @classmethod
                def is_available(cls):
                    return cls.available

            class backends:
                class mps:
                    @staticmethod
                    def is_available():
                        return True

        self.assertEqual(select_device(Torch, "auto")[0], "cpu")
        self.assertIn("MPS", select_device(Torch, "auto")[1])
        self.assertEqual(select_device(Torch, "cpu"), ("cpu", "explicit cpu selection"))
        with self.assertRaisesRegex(RuntimeError, "CUDA 不可用"):
            select_device(Torch, "cuda:0")
        Torch.cuda.available = True
        self.assertEqual(select_device(Torch, "auto")[0], "cuda:0")
        self.assertEqual(select_device(Torch, "cuda:0")[0], "cuda:0")

    def test_missing_model_assets_fail_before_inference(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(FileNotFoundError, "模型資產缺失"):
                BreezyVoice(Path(directory), "cpu")

    def test_cuda_unsupported_operator_falls_back_with_evidence(self):
        class Backend:
            class torch:
                class cuda:
                    @staticmethod
                    def empty_cache():
                        pass

            def __init__(self, device):
                self.device = device
                self.components = {"llm": device, "flow": device, "hift": device}
                self.events = [{"event": "selected", "actual": device}]

            def synthesize(self, text):
                if self.device == "cuda:0":
                    raise RuntimeError("operator not implemented for CUDA")
                return Audio(b"\x01\x00" * 100, 1000)

        with patch("localtts.breezyvoice.BreezyVoice",
                   side_effect=lambda assets, device: Backend("cuda:0" if device == "auto" else device)):
            engine = AutoFallback(None)
            self.assertEqual(engine.synthesize("文字").sample_rate, 1000)
            self.assertEqual(engine.device, "cpu")
            fallback = next(event for event in engine.events if event["event"] == "fallback")
            self.assertIn("not implemented", fallback["original_traceback"])

    def test_other_cuda_errors_do_not_fall_back(self):
        class Backend:
            device = "cuda:0"
            components = {}
            events = []

            def synthesize(self, text):
                raise RuntimeError("out of memory")

        with patch("localtts.breezyvoice.BreezyVoice", return_value=Backend()):
            engine = AutoFallback(None)
            with self.assertRaisesRegex(RuntimeError, "out of memory"):
                engine.synthesize("文字")
            self.assertEqual(engine.device, "cuda:0")


if __name__ == "__main__":
    unittest.main()
