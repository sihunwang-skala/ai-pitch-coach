"""[J1] 실제 장, 숫자 근거와 발화 시각이 확인됐을 때만 차이를 기록한다."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from unicodedata import normalize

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
SCREEN_TEXT = "반복 문의 744통의 절반, 하루 370통 감소"


def screen_at(t, text=SCREEN_TEXT, confidence=0.98):
    return {"t": t, "lines": [{"text": text, "confidence": confidence}]}


MARKS = [{"n": 2, "page": 6, "t": 160, "source": "video", "end": 182, "screen_ocr": screen_at(161)},
         {"n": 3, "page": None, "t": 182, "source": "video"},
         {"n": 4, "page": 6, "t": 196, "source": "video", "screen_ocr": screen_at(197)}]


def utterance(text, start):
    words = [{"word": w, "start": round(start + i * 0.2, 2),
              "end": round(start + i * 0.2 + 0.17, 2), "prob": 0.95}
             for i, w in enumerate(text.split())]
    return {"text": text, "start": start, "end": words[-1]["end"]}, words


def compare(text=SAID, start=169.0, marks=MARKS, project=PROJECT, reread=None):
    sentence, words = utterance(text, start)
    return slide_check.check(project, [sentence], words, marks, 210, video_source=True, reread=reread)


class SlideNumberChecksTest(unittest.TestCase):
    def test_decomposed_korean_preserves_source_quotes_and_spoken_time(self):
        def nfd(text):
            return normalize("NFD", text)

        project = {"slides_text": "\n".join(s if s.startswith("[") else nfd(s) for s in SLIDES.splitlines()),
                   "proposal_text": nfd(PROPOSAL)}
        marks = [{**MARKS[0], "screen_ocr": screen_at(161, nfd(SCREEN_TEXT))}]
        # 문장과 Whisper 낱말의 유니코드 표기가 달라도 같은 낱말의 시각과 확신값을 쓴다.
        sentence, words = utterance(SAID, 169)
        spoken_source = SAID.replace("반복", nfd("반복")).replace("삼백", nfd("삼백"))
        sentence["text"] = spoken_source
        row, = slide_check.check(project, [sentence], words, marks, 210, video_source=True)["findings"]
        self.assertEqual((row["slide"], row["t"], row["speech"]["value"], row["screen_ref"]["value"]),
                         (6, 170.2, 300, 370))
        self.assertEqual((row["speech"]["quote"], row["speech"]["frag"]), (spoken_source, nfd("삼백") + " 통"))
        self.assertEqual(row["screen_ref"]["quote"], nfd(SCREEN_TEXT))
        for role in ("screen_ref", "slide_ref", "proposal_ref"):
            self.assertEqual(row[role]["frag"], nfd("370통"))
            self.assertIn(row[role]["frag"], row[role]["quote"])

    def test_uses_page_and_numeric_word_time(self):
        result = compare()
        self.assertEqual(result["compared"], 1)
        row, = result["findings"]
        self.assertEqual((row["slide"], row["t"]), (6, 170.2))
        self.assertEqual([row[k]["value"] for k in ("speech", "screen_ref", "slide_ref", "proposal_ref")], [300, 370, 370, 370])
        self.assertEqual(row["speech"]["frag"], "삼백 통")
        self.assertEqual(row["proposal_ref"]["line"], 1)
        self.assertIn("하루 370통 감소", row["slide_ref"]["quote"])
        self.assertEqual(row["screen_ref"]["quote"], SCREEN_TEXT)
        self.assertEqual(row["screen_ref"]["t"], 161)
        self.assertEqual(row["screen_ref"]["confidence"], 0.98)

    def test_pdf_word_separators_keep_the_numeric_context(self):
        lines = SLIDES.splitlines()
        pdf_text = "\n".join(row if row.startswith("[슬라이드") else row.replace(" ", "\x01") for row in lines)
        project = {**PROJECT, "slides_text": pdf_text, "proposal_text": PROPOSAL.replace(" ", "\x01")}
        self.assertEqual(compare(project=project), compare())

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
        marks = [{**MARKS[0], "t": 155, "end": 166}, MARKS[-1]]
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

    def test_screen_disagrees_with_uploaded_deck_while_speech_matches_the_screen(self):
        different_screen = screen_at(161, SCREEN_TEXT.replace("370통", "300통"))
        marks = [{**MARKS[0], "screen_ocr": different_screen}, *MARKS[1:]]
        self.assertEqual(compare(marks=marks), {"compared": 0, "findings": []})

    def test_low_confidence_or_missing_screen_evidence_is_held(self):
        for screen in (screen_at(161, confidence=0.55), screen_at(161, "370통"), None, screen_at(159)):
            with self.subTest(screen=screen):
                marks = [{**MARKS[0], "screen_ocr": screen}, *MARKS[1:]]
                self.assertEqual(compare(marks=marks), {"compared": 0, "findings": []})

    def test_revisit_cannot_borrow_reading_from_a_previous_visit(self):
        marks = [*MARKS[:2], {**MARKS[2], "screen_ocr": None}]
        self.assertEqual(compare(start=199, marks=marks), {"compared": 0, "findings": []})

    def test_unreadable_number_uses_second_frame_within_same_slide(self):
        read = screen_at(161, "반복 문의의 절반")
        marks = [{**MARKS[0], "screen_ocr": read}, *MARKS[1:]]

        def reread(times):
            self.assertEqual(times, [171.0, 176.5])
            return {171.0: screen_at(171)}

        row, = compare(marks=marks, reread=reread)["findings"]
        self.assertEqual((row["t"], row["screen_ref"]["t"]), (170.2, 171))

    def test_reread_cannot_override_a_conflicting_screen_number(self):
        wrong = screen_at(161, SCREEN_TEXT.replace("370통", "300통"))
        marks = [{**MARKS[0], "screen_ocr": wrong}, *MARKS[1:]]
        self.assertEqual(compare(marks=marks, reread=lambda _: self.fail("재확인하면 안 됨")),
                         {"compared": 0, "findings": []})

        marks = [{**MARKS[0], "screen_ocr": screen_at(161, "반복 문의")}, *MARKS[1:]]
        wrong["t"] = 176.5
        self.assertEqual(compare(marks=marks, reread=lambda _: {171.0: screen_at(171), 176.5: wrong}),
                         {"compared": 0, "findings": []})

    def test_reread_budget_is_shared_across_the_video(self):
        marks = [{"n": i + 1, "page": 6, "t": t, "screen_ocr": screen_at(t, "반복 문의")}
                 for i, t in enumerate(range(0, 100, 10))]
        snippets = [utterance(SAID, t + 1) for t in range(0, 100, 10)]

        def reread(times):
            self.assertEqual(len(times), slide_check.MAX_RECHECK_FRAMES)
            return {t: screen_at(t) for t in times}

        ret = slide_check.check(PROJECT, [s for s, _ in snippets], [w for _, raw in snippets for w in raw],
                                marks, 100, video_source=True, reread=reread)
        self.assertEqual((ret["compared"], len(ret["findings"])), (4, 4))

    def test_manual_marks_cannot_supply_own_ocr_as_video_evidence(self):
        sentence, words = utterance(SAID, 169)
        self.assertIsNone(slide_check.check(PROJECT, [sentence], words, MARKS, 210))

    def test_corrected_value_and_low_confidence_word_are_held(self):
        correction = "반복 문의의 절반만 맡아도 하루 삼백 통, 아니 370통의 통화가 줄어듭니다."
        self.assertEqual(compare(correction)["findings"], [])
        sentence, words = utterance(SAID, 168.8)
        next(w for w in words if w["word"] == "삼백")["prob"] = 0.4
        result = slide_check.check(PROJECT, [sentence], words, MARKS, 210, video_source=True)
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
                with patch.object(slide_check, "check", side_effect=IndexError):
                    failed_check = pipeline.analyze(wav, timeline, "J1", use_llm=False, words=words,
                                                    reuse_words=True, project=PROJECT)
        self.assertEqual(failed_check["status"], "DONE")
        self.assertIsNone(failed_check["slide_number_checks"])
        self.assertTrue(any("슬라이드 숫자 대조" in warning and "IndexError" in warning
                            for warning in failed_check["warnings"]))
        self.assertNotIn("slide_number_checks", before)
        row, = after["slide_number_checks"]["findings"]
        self.assertEqual(row["slide"], 6)
        self.assertIsNone(row["screen_ref"])  # 실제 장 넘김 이벤트를 사용한 경로
        for field in ("total", "items", "crosscheck", "qa_materials"):
            self.assertEqual(before[field], after[field])
        self.assertEqual(after["crosscheck"], check_numbers(after["transcript"], PROPOSAL, words=words))


if __name__ == "__main__":
    unittest.main(verbosity=2)
