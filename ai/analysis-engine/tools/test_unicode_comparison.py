"""분해형 한글 장표·인용도 원래 장 번호와 발화 시각에 연결되는지 시험한다."""
import sys
import unittest
from pathlib import Path
from unicodedata import normalize

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import llm, messages, slide_video


class KoreanComparisonTest(unittest.TestCase):
    def test_decomposed_message_has_the_same_support(self):
        text = "민원 상담 처리 현황"
        self.assertEqual(messages.support(normalize("NFD", text), text), 1.0)

    def test_slide_identity_and_numeric_change(self):
        title = "민원 상담 처리 현황 및 비용"
        other = "정보 보안 대책 및 검증"
        for deck_title, ocr_title in ((normalize("NFD", title), title),
                                      (title, normalize("NFD", title))):
            deck = [{"n": 1, "text": other}, {"n": 2, "text": deck_title}]
            marks = [{"t": 0.0, "n": 1, "ocr_text": slide_video._compact_text(ocr_title)}]
            self.assertEqual(slide_video.match_pages(marks, deck)[0]["page"], 2)
        self.assertTrue(slide_video.changed_numbers(slide_video._compact_text(normalize("NFD", "상담 300통")),
                                                    slide_video._compact_text("상담 370통")))

    def test_quote_keeps_original_sentence_time(self):
        first = normalize("NFD", "제안 발표를 시작합니다")
        second = normalize("NFD", "다음으로 상담 처리 현황을")
        sentences = [{"start": 1.5, "text": first}, {"start": 17.2, "text": second},
                     {"start": 22.5, "text": "보여드리겠습니다"}]
        for quote in ("상담 처리 현황", "처리 현황을 보여드리겠습니다"):
            self.assertEqual(llm.locate(quote, sentences), 17.2)
        self.assertTrue(llm.in_text(normalize("NFD", "보여드리겠습니다"), sentences[2]["text"]))
        self.assertIsNone(llm.locate("다음으로 비용을 공개합니다", sentences))
        self.assertEqual(sentences[1]["text"], second)


if __name__ == "__main__":
    unittest.main()
