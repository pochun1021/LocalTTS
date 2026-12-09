"""Small, dependency-free checks for the A3 TTS input boundary."""

import sys
import unittest
from pathlib import Path


scripts_path = str(Path(__file__).resolve().parents[1] / "scripts")
sys.path.insert(0, scripts_path)
try:
    from prepare_breezyvoice_p0b3_a3 import prepare  # noqa: E402
    from verify_breezyvoice_p0b3_a2 import adapt  # noqa: E402
finally:
    sys.path.remove(scripts_path)


class FakeNormalizer:
    def normalize(self, text):
        return text.replace("1,280", "一千两百八十").replace("Wi-Fi", "Wi减Fi")


class A3TextBoundaryTests(unittest.TestCase):
    def test_original_subtitle_stays_separate_from_tts_input(self):
        cases = [{"id": case_id, "category": "test", "text": "Wi-Fi 1,280"}
                 for case_id in ("tw_terms", "daily_weather", "daily_reply", "mixed_brand", "numbers_date", "numbers_price")]
        rows = prepare(cases, FakeNormalizer())
        self.assertTrue(all(row["original_subtitle"] == "Wi-Fi 1,280" for row in rows))
        self.assertTrue(all(row["tts_derived_input"] == "Wi-Fi 一千兩百八十" for row in rows))
        self.assertTrue(all(case["text"] == "Wi-Fi 1,280" for case in cases))

    def test_protected_marker_must_survive_exactly_once(self):
        class DropsMarker:
            def normalize(self, text):
                return text.replace("\ue000", "")

        with self.assertRaisesRegex(RuntimeError, "marker lost or duplicated"):
            adapt("Wi-Fi", DropsMarker())


if __name__ == "__main__":
    unittest.main()
