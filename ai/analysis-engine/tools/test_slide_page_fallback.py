"""영상에서 찾은 장 표시를 쓸지·못 알아본 쪽을 대본 추정으로 채울지 (pipeline.pick_slide_marks) 회귀 시험.

왜: 리포트의 '장별 시간 · 말 빠르기' 막대 숫자는 발표 PPT 장 번호와 같아야 하는데, 영상 업로드 회차는 영상 장 찾기 결과가
    대본 추정을 늘 덮어써서 쪽을 못 알아본 구간이 "?"로 나오거나, PPT 화면이 안 찍힌 영상이면 전부 "?"가 됐음 (12/3 인서)
무엇을:
  ① 영상에서 쪽(page)을 하나도 못 알아봤으면 영상 표시를 버리고 대본 추정으로 (경고 한 줄)
  ② 일부만 못 알아봤으면 그 구간만 같은 시각의 대본 추정 장 번호로 채우고 page_estimated 표시
  ③ 대본 추정이 없으면 못 알아본 구간은 그대로 (꾸며 넣지 않음)
  ④ slide_info를 거친 막대의 page가 PPT 장 번호와 같음
사용: 엔진 폴더에서 python tools/test_slide_page_fallback.py (LLM·영상 없이)
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import pipeline  # noqa: E402


def mark(t, visit, page):
    return {"source": "video", "t": t, "n": visit, "page": page}


class PickSlideMarksTest(unittest.TestCase):
    def test_no_video_marks_keeps_timeline(self):
        timeline = {"script": "[슬라이드 1] 안녕하십니까"}
        used, warning = pipeline.pick_slide_marks(timeline, [], [{"n": 1, "t": 0.0}])
        self.assertIs(used, timeline)
        self.assertIsNone(warning)

    def test_no_page_recognized_falls_back_to_script(self):
        timeline = {"slide_video": True}
        marks = [mark(0.0, 1, None), mark(12.0, 2, None), mark(30.0, 3, None)]
        used, warning = pipeline.pick_slide_marks(timeline, marks, [{"n": 1, "t": 0.0}, {"n": 2, "t": 15.0}])
        self.assertNotIn("slides", used)  # 영상 표시를 버려서 slide_info가 대본으로 추정함
        self.assertIn("대본으로 추정", warning)

    def test_unknown_pages_filled_from_script_estimate(self):
        timeline = {"slide_video": True}
        marks = [mark(0.0, 1, None), mark(10.0, 2, 2), mark(25.0, 3, None), mark(40.0, 4, 4)]
        estimated = [{"n": 1, "t": 0.0}, {"n": 2, "t": 9.5}, {"n": 3, "t": 24.0}, {"n": 4, "t": None}]
        used, warning = pipeline.pick_slide_marks(timeline, marks, estimated)
        self.assertIsNone(warning)
        self.assertEqual([m["page"] for m in used["slides"]], [1, 2, 3, 4])
        self.assertEqual([m.get("page_estimated", False) for m in used["slides"]], [True, False, True, False])

    def test_without_script_estimate_unknown_stays_unknown(self):
        marks = [mark(0.0, 1, None), mark(10.0, 2, 2)]
        used, _ = pipeline.pick_slide_marks({}, marks, [])
        self.assertEqual([m["page"] for m in used["slides"]], [None, 2])

    def test_estimate_must_have_started_by_then(self):
        # 대본 추정의 첫 장이 그 구간보다 늦게 시작하면 채우지 않음 (앞 구간을 뒤 장으로 꾸미지 않게)
        marks = [mark(0.0, 1, None), mark(10.0, 2, 2)]
        used, _ = pipeline.pick_slide_marks({}, marks, [{"n": 2, "t": 8.0}])
        self.assertEqual(used["slides"][0]["page"], None)

    def test_bar_labels_match_ppt_pages_after_slide_info(self):
        titles = ["표지", "현황", "구축 방식", "일정"]
        marks = [mark(0.0, 1, None), mark(10.0, 2, 2), mark(25.0, 3, None), mark(40.0, 4, 4)]
        estimated = [{"n": 1, "t": 0.0}, {"n": 2, "t": 9.5}, {"n": 3, "t": 24.0}]
        used, _ = pipeline.pick_slide_marks({}, marks, estimated)
        slides = pipeline.slide_info(used, 50, None, [], {"slide_titles": "\n".join(titles)})
        self.assertEqual([s["page"] for s in slides], [1, 2, 3, 4])
        self.assertEqual([s["title"] for s in slides], titles)


if __name__ == "__main__":
    unittest.main()
