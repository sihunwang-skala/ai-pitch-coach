"""영상 장 번호 매칭의 짧은 바닥글, 같은 도면, 자료 밖 화면 회귀 시험."""
import base64
import sys
import unittest
import zlib
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import slide_video


def pack(image):
    return base64.b64encode(zlib.compress(image.tobytes())).decode("ascii")


def page(number, text, image=None):
    row = {"n": number, "text": text}
    if image is not None:
        row["visual_ref"] = pack(image)
    return row


def identify(deck, text, image=None):
    mark = {"ocr_text": text}
    if image is not None:
        mark["visual_sample"] = pack(image)
    slide_video.match_pages([mark], deck)
    assert "visual_sample" not in mark
    return mark.get("page")


class PageMatchTest(unittest.TestCase):
    def setUp(self):
        self.footer = "CITY TRANSPORT OFFICE"
        self.map = np.full((80, 128), 230, np.uint8)
        self.map[10:60, 15:35] = 30
        self.map[45:60, 30:115] = 75
        self.photo = np.rot90(self.map, 2).copy()

    def test_common_footer_cannot_tie_or_identify_a_page_by_itself(self):
        deck = [page(5, "Safe footbridges and water crossings " + self.footer),
                page(9, self.footer), page(2, "Local recreation and sports " + self.footer)]
        self.assertEqual(identify(deck, "Footbridges and water crossings"), 5)
        self.assertIsNone(identify(deck, self.footer))
        self.assertIsNone(identify(deck, "unrelated product catalog"))

    def test_layout_recognizes_a_footer_only_revisited_page(self):
        deck = [page(5, "Safe footbridges " + self.footer, self.map),
                page(9, self.footer, self.photo)]
        # 투사 노출 때문에 흑백이 흐려지고 가장자리에 고정 스크린 여백이 생긴다.
        faded = np.full_like(self.photo, 180)
        inset = ndimage.zoom(self.photo, (72 / 80, 116 / 128), order=1)
        faded[4:76, 6:122] = inset * 0.35 + 110
        self.assertEqual(identify(deck, self.footer, faded), 9)
        self.assertEqual(identify(deck, self.footer, self.map), 5)
        self.assertEqual(identify(deck, self.footer, faded), 9)
        self.assertIsNone(identify(deck, "", np.full_like(self.photo, 255)))
        self.assertIsNone(identify(deck, "Safe footbridges", self.photo))

    def test_identical_map_needs_distinguishing_text(self):
        deck = [page(12, "RIVER WALK pedestrian paths", self.map),
                page(3, "BUS LANES and traffic lights", self.map)]
        self.assertEqual(identify(deck, "traffic lights", self.map), 3)
        self.assertIsNone(identify(deck, "", self.map))

    def test_ambiguous_layout_cannot_override_clear_text_for_a_different_page(self):
        result = slide_video._identify_page(
            {3: 0.95, 1: 0.33, 2: 0.01}, {1: 0.85, 2: 0.81, 3: 0.20})
        self.assertEqual(result, (None, True))

    def test_contradictory_evidence_cannot_be_reassigned_as_a_revisit(self):
        deck = [page(1, "Safe footbridges and river paths", self.map),
                page(2, "Studio lighting and projectors", self.photo)]
        marks = [{"layout": [1, 2, 3], "ocr_text": "Safe footbridges and river paths",
                  "visual_sample": pack(im)} for im in (self.map, self.photo, self.map)]
        slide_video.match_pages(marks, deck)
        self.assertEqual([m.get("page") for m in marks], [1, None, 1])
        self.assertEqual([m["slide_id"] for m in marks], [1, 2, 1])

    def test_partial_or_invalid_references_preserve_text_only_matching(self):
        deck = [page(5, "Safe footbridges " + self.footer, self.map),
                {"n": 7, "text": "Lighting standards " + self.footer, "visual_ref": "bad-ref"}]
        self.assertIsNone(identify(deck, self.footer, self.map))
        self.assertEqual(identify(deck, "Lighting standards", self.map), 7)


if __name__ == "__main__":
    unittest.main()
