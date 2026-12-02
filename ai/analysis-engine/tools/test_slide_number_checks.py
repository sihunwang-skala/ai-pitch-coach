"""[J1] 실제 장, 숫자 근거와 발화 시각이 확인됐을 때만 차이를 기록한다."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analysis import pipeline, slide_check
from analysis.crosscheck import check_numbers

SLIDES = """[슬라이드 5]
반복 문의의 절반, 하루 300통 감소
[슬라이드 6]
반복 문의 744통의 절반, 하루 370통 감소
[슬라이드 7]
반복 문의의 절반, 하루 400통 감소
"""
PROPOSAL = "하루 전화 상담 건수 | 1,200건 | 약 830건 (하루 370통 감소)"
PROJECT = {"slides_text": SLIDES, "proposal_text": PROPOSAL}
SAID = "반복 문의의 절반만 AI가 맡아도 하루 삼백 통의 통화가 줄어듭니다."
MARKS = [{"n": 2, "page": 6, "t": 160, "source": "video", "end": 182},
         {"n": 3, "page": None, "t": 182, "source": "video"},
         {"n": 4, "page": 6, "t": 196, "source": "video"}]


def utterance(text, start):
    words = [{"word": w, "start": round(start + i * 0.2, 2),
              "end": round(start + i * 0.2 + 0.17, 2), "prob": 0.95}
             for i, w in enumerate(text.split())]
    return {"text": text, "start": start, "end": words[-1]["end"]}, words


def compare(text=SAID, start=169.0, marks=MARKS, project=PROJECT):
    sentence, words = utterance(text, start)
    return slide_check.check(project, [sentence], words, marks, 210)


class SlideNumberChecksTest(unittest.TestCase):
    def test_uses_page_and_numeric_word_time(self):
        result = compare()
        self.assertEqual(result["compared"], 1)
        row, = result["findings"]
        self.assertEqual((row["slide"], row["t"]), (6, 170.2))
        self.assertEqual([row[k]["value"] for k in ("speech", "slide_ref", "proposal_ref")], [300, 370, 370])
        self.assertEqual(row["speech"]["frag"], "삼백 통")
        self.assertEqual(row["proposal_ref"]["line"], 1)
        self.assertIn("하루 370통 감소", row["slide_ref"]["quote"])

    def test_equal_values_are_compared_without_a_finding(self):
        self.assertEqual(compare(SAID.replace("삼백 통", "370통")), {"compared": 1, "findings": []})

    def test_revisit_checks_the_same_deck_page(self):
        row, = compare(start=199)["findings"]
        self.assertEqual((row["slide"], row["t"]), (6, 200.2))

    def test_unconfirmed_time_page_or_slide_gap_is_skipped(self):
        for start in (158, 181.4, 183, 195):
            with self.subTest(start=start):
                self.assertEqual(compare(start=start), {"compared": 0, "findings": []})
        self.assertIsNone(compare(marks=[]))
        self.assertIsNone(compare(marks=[{"n": 6, "t": 160, "estimated": True}]))
        marks = [{"n": 6, "t": 155, "source": "video", "page": 6, "end": 166},
                 {"n": 6, "t": 185}]
        self.assertEqual(compare(marks=marks), {"compared": 0, "findings": []})

    def test_inflow_is_not_compared_with_reduction(self):
        result = compare("반복 문의가 포함된 하루 1200통의 전화가 들어옵니다.")
        self.assertEqual(result, {"compared": 0, "findings": []})

    def test_same_number_in_a_different_topic_is_not_used(self):
        result = compare("상담 장애가 하루 300건 줄었습니다.")
        self.assertEqual(result, {"compared": 0, "findings": []})

    def test_disagreement_between_references_is_not_a_speech_finding(self):
        project = {**PROJECT, "proposal_text": PROPOSAL.replace("370통", "380통")}
        self.assertEqual(compare(project=project), {"compared": 0, "findings": []})

    def test_ambiguous_items_do_not_use_the_nearest_value(self):
        project = {**PROJECT, "slides_text": PROJECT["slides_text"].replace(
            "반복 문의 744통의 절반, 하루 370통 감소",
            "반복 문의의 절반, 하루 370통 감소\n반복 문의의 절반, 하루 400통 감소")}
        self.assertEqual(compare(project=project), {"compared": 0, "findings": []})

    def test_corrected_value_and_low_confidence_word_are_held(self):
        correction = "반복 문의의 절반만 맡아도 하루 삼백 통, 아니 370통의 통화가 줄어듭니다."
        self.assertEqual(compare(correction)["findings"], [])
        sentence, words = utterance(SAID, 168.8)
        next(w for w in words if w["word"] == "삼백")["prob"] = 0.4
        result = slide_check.check(PROJECT, [sentence], words, MARKS, 210)
        self.assertEqual(result, {"compared": 0, "findings": []})

    def test_pipeline_opt_in_preserves_the_default_report(self):
        _, words = utterance(SAID, 1)
        timeline = {"slides": [{"n": 6, "t": 0}]}
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "sample.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "sine=frequency=220:duration=5", str(wav)], check=True)
            with patch.dict("os.environ", {"SLIDE_NUMBER_CHECK": "0"}):
                before = pipeline.analyze(wav, timeline, "J1", use_llm=False, words=words, reuse_words=True, project=PROJECT)
            with patch.dict("os.environ", {"SLIDE_NUMBER_CHECK": "1"}):
                after = pipeline.analyze(wav, timeline, "J1", use_llm=False, words=words, reuse_words=True, project=PROJECT)
        self.assertNotIn("slide_number_checks", before)
        self.assertEqual(after["slide_number_checks"]["findings"][0]["slide"], 6)
        for field in ("total", "items", "crosscheck", "qa_materials"):
            self.assertEqual(before[field], after[field])
        self.assertEqual(after["crosscheck"], check_numbers(after["transcript"], PROPOSAL, words=words))


if __name__ == "__main__":
    unittest.main(verbosity=2)
