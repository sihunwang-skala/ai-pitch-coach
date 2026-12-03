"""영상에서 찾은 장 표시를 쓸지·못 알아본 쪽을 대본 추정으로 채울지 (pipeline.pick_slide_marks) 회귀 시험.

왜: 리포트의 '장별 시간 · 말 빠르기' 막대 숫자는 발표 PPT 장 번호와 같아야 하는데, 영상 업로드 회차는 영상 장 찾기 결과가
    대본 추정을 늘 덮어써서 쪽을 못 알아본 구간이 "?"로 나오거나, PPT 화면이 안 찍힌 영상이면 "?" 한 칸이 됐음 (12/3 인서)
무엇을 (#348 은주·지원 리뷰 반영):
  ① 표시가 0초 하나뿐이고 쪽도 못 알아봤으면(PPT가 안 찍힌 영상) 쓸 수 있는 대본 추정이 있을 때만 대본 추정으로
  ② 실제 전환이 잡혔으면 쪽을 못 알아봐도 영상 구간 경계·다시 돌아간 장(slide_id)은 그대로 둠 (지원 님 재현 사례)
  ③ 못 알아본 구간은 그 구간 안에서 말하기 시작한 대본 장으로만 채움 — 늦은 첫 대사도 맞게 (지원 님 1·1·3 사례)
  ④ 채울 번호가 바로 앞·뒤 구간과 같으면 채우지 않음 (은주 님)
  ⑤ 다시 돌아간 장(같은 slide_id)은 처음 방문의 장 번호를 따름
  ⑥ 입력 목록은 고치지 않음 (복사본만)
사용: 엔진 폴더에서 python tools/test_slide_page_fallback.py (LLM·영상 없이)
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import pipeline  # noqa: E402


def mark(t, visit, page, slide_id=None):
    m = {"source": "video", "t": t, "n": visit, "page": page}
    if slide_id is not None:
        m["slide_id"] = slide_id
    return m


def pages(timeline):
    return [m["page"] for m in timeline["slides"]]


class PickSlideMarksTest(unittest.TestCase):
    def test_no_video_marks_keeps_timeline(self):
        timeline = {"script": "[슬라이드 1] 안녕하십니까"}
        used, warning = pipeline.pick_slide_marks(timeline, [], [{"n": 1, "t": 0.0}])
        self.assertIs(used, timeline)
        self.assertIsNone(warning)

    def test_single_unknown_mark_falls_back_to_usable_script(self):
        # PPT가 안 찍힌 영상: 첫 프레임 표시 하나뿐 → 대본 추정으로 (은주 님 ②)
        used, warning = pipeline.pick_slide_marks({"slide_video": True}, [mark(0.0, 1, None)],
                                                  [{"n": 1, "t": 0.0}, {"n": 2, "t": 15.0}])
        self.assertNotIn("slides", used)
        self.assertIn("대본으로 추정", warning)

    def test_single_unknown_mark_without_usable_script_kept(self):
        used, warning = pipeline.pick_slide_marks({}, [mark(0.0, 1, None)], [{"n": 1, "t": None}])
        self.assertEqual(pages(used), [None])
        self.assertIsNone(warning)

    def test_real_transitions_without_script_keep_segments_and_revisits(self):
        # 지원 님 재현: 0·12·30초 전환, slide_id 1·2·1, 쪽은 셋 다 못 알아봄, 대본 없음
        marks = [mark(0.0, 1, None, 1), mark(12.0, 2, None, 2), mark(30.0, 3, None, 1)]
        for estimated in ([], None, [{"n": 1, "t": None}, {"n": 2, "t": None}]):
            used, warning = pipeline.pick_slide_marks({}, marks, estimated)
            self.assertIsNone(warning)
            self.assertEqual(pages(used), [None, None, None])
            slides = pipeline.slide_info(used, 42, None, [], None)
            self.assertEqual([(s["start"], s["end"]) for s in slides], [(0.0, 12.0), (12.0, 30.0), (30.0, 42.0)])
            self.assertEqual([s["slide_id"] for s in slides], [1, 2, 1])

    def test_late_first_line_fills_the_right_page(self):
        # 지원 님 재현: 20초에 화면이 바뀌고 2장 첫 대사는 23초 → 1·2·3 (예전 1·1·3)
        marks = [mark(0.0, 1, None, 1), mark(20.0, 2, None, 2), mark(40.0, 3, None, 3)]
        estimated = [{"n": 1, "t": 0.0}, {"n": 2, "t": 23.0}, {"n": 3, "t": 43.0}]
        used, _ = pipeline.pick_slide_marks({}, marks, estimated)
        self.assertEqual(pages(used), [1, 2, 3])
        self.assertEqual([m.get("page_estimated") for m in used["slides"]], [True, True, True])

    def test_no_script_start_inside_segment_stays_unknown(self):
        # 그 구간 안에서 말하기 시작한 대본 장이 없으면 앞 장 번호로 채우지 않음 (은주 님 ③-1)
        marks = [mark(0.0, 1, 1), mark(30.0, 2, None), mark(50.0, 3, 4)]
        used, _ = pipeline.pick_slide_marks({}, marks, [{"n": 1, "t": 1.0}, {"n": 3, "t": 25.0}])
        self.assertEqual(pages(used), [1, None, 4])

    def test_same_as_neighbor_stays_unknown(self):
        # 채울 번호가 앞 구간과 같으면 다른 장이라고 볼 근거가 없음 (은주 님 ③-2)
        marks = [mark(0.0, 1, 2), mark(10.0, 2, None), mark(20.0, 3, 5)]
        used, _ = pipeline.pick_slide_marks({}, marks, [{"n": 2, "t": 11.0}])
        self.assertEqual(pages(used), [2, None, 5])

    def test_revisit_follows_first_visit(self):
        marks = [mark(0.0, 1, None, 1), mark(12.0, 2, None, 2), mark(30.0, 3, None, 1)]
        used, _ = pipeline.pick_slide_marks({}, marks, [{"n": 1, "t": 0.5}, {"n": 2, "t": 13.0}])
        self.assertEqual(pages(used), [1, 2, 1])

    def test_measured_end_limits_the_segment(self):
        # 지원 님 재현: 영상 구간 20~28초, 28초에 PPT가 사라지고 3장 첫 대사는 35초 → 그 구간을 3장으로 채우지 않음
        marks = [mark(0.0, 1, 1, 1), mark(10.0, 2, 2, 2), {**mark(20.0, 3, None, 3), "end": 28.0}]
        estimated = [{"n": 1, "t": 0.0}, {"n": 2, "t": 10.5}, {"n": 3, "t": 35.0}]
        used, _ = pipeline.pick_slide_marks({}, marks, estimated)
        self.assertEqual(pages(used), [1, 2, None])
        slides = pipeline.slide_info(used, 60, None, [], None)
        self.assertEqual((slides[-1]["start"], slides[-1]["end"]), (20.0, 28.0))  # 구간 시간은 그대로

    def test_first_line_before_measured_end_still_fills(self):
        marks = [mark(0.0, 1, 1, 1), {**mark(20.0, 2, None, 2), "end": 28.0}]
        used, _ = pipeline.pick_slide_marks({}, marks, [{"n": 1, "t": 0.0}, {"n": 2, "t": 22.0}])
        self.assertEqual(pages(used), [1, 2])

    def test_revisit_keeps_confirmed_page_over_script_guess(self):
        # 지원 님 재현: slide_id 1→2→1, 알아본 쪽 1→2→미상, 세 번째 구간에 대본 3장 발화 → 1·2·1 (예전 1·2·3)
        marks = [mark(0.0, 1, 1, 1), mark(12.0, 2, 2, 2), mark(30.0, 3, None, 1)]
        estimated = [{"n": 1, "t": 0.0}, {"n": 2, "t": 12.5}, {"n": 3, "t": 31.0}]
        used, _ = pipeline.pick_slide_marks({}, marks, estimated)
        self.assertEqual(pages(used), [1, 2, 1])
        slides = pipeline.slide_info(used, 42, None, [], None)
        self.assertEqual([(s["slide_id"], s["page"]) for s in slides], [(1, 1), (2, 2), (1, 1)])

    def test_confirmed_page_of_a_later_visit_is_used_too(self):
        marks = [mark(0.0, 1, None, 1), mark(12.0, 2, 2, 2), mark(30.0, 3, 1, 1)]
        used, _ = pipeline.pick_slide_marks({}, marks, [{"n": 3, "t": 0.5}])
        self.assertEqual(pages(used), [1, 2, 1])

    def test_revisit_with_conflicting_script_guesses_stays_unknown(self):
        # 영상이 알아본 쪽이 없고, 앞선 방문 추정(1장)과 이번 대본 추정(3장)이 다르면 보류
        marks = [mark(0.0, 1, None, 1), mark(12.0, 2, None, 2), mark(30.0, 3, None, 1)]
        estimated = [{"n": 1, "t": 0.0}, {"n": 2, "t": 12.5}, {"n": 3, "t": 31.0}]
        used, _ = pipeline.pick_slide_marks({}, marks, estimated)
        self.assertEqual(pages(used), [1, 2, None])

    def test_single_mark_with_measured_end_is_kept(self):
        # 지원 님 재현: 영상 60초, 표시 t=0·end=28·쪽 미상, 대본 대사 2초·35초 → 0~28초 한 구간을 지키고 그 안의 대사(1장)만 씀
        marks = [{**mark(0.0, 1, None, 1), "end": 28.0}]
        used, warning = pipeline.pick_slide_marks({}, marks, [{"n": 1, "t": 2.0}, {"n": 2, "t": 35.0}])
        self.assertIsNone(warning)
        self.assertEqual(pages(used), [1])
        slides = pipeline.slide_info(used, 60, None, [], None)
        self.assertEqual([(s["start"], s["end"]) for s in slides], [(0.0, 28.0)])

    def test_single_mark_with_measured_end_and_no_line_inside_stays_unknown(self):
        marks = [{**mark(0.0, 1, None, 1), "end": 28.0}]
        used, warning = pipeline.pick_slide_marks({}, marks, [{"n": 2, "t": 35.0}])
        self.assertIsNone(warning)
        self.assertEqual(pages(used), [None])

    def test_line_just_before_a_transition_is_not_given_to_both_segments(self):
        # 지원 님 재현: 10~20초·20~40초 둘 다 쪽 미상, 3장 첫 대사 19.5초 → 어느 구간 것인지 정할 수 없어 둘 다 비움 (예전 3장 → ?)
        marks = [mark(0.0, 1, 1, 1), mark(10.0, 2, None, 2), mark(20.0, 3, None, 3)]
        used, _ = pipeline.pick_slide_marks({}, marks, [{"n": 1, "t": 0.0}, {"n": 3, "t": 19.5}])
        self.assertEqual(pages(used), [1, None, None])

    def test_line_just_before_a_transition_goes_to_the_next_segment_when_decidable(self):
        # 앞 구간이 자기 대사(2장)로 채워졌으면 전환 직전 대사(3장)는 뒤 구간 것
        marks = [mark(0.0, 1, 1, 1), mark(10.0, 2, None, 2), mark(20.0, 3, None, 3)]
        estimated = [{"n": 1, "t": 0.0}, {"n": 2, "t": 11.0}, {"n": 3, "t": 19.5}]
        used, _ = pipeline.pick_slide_marks({}, marks, estimated)
        self.assertEqual(pages(used), [1, 2, 3])

    def test_line_just_before_a_known_next_page_is_not_used_for_the_segment_before(self):
        # 뒤 구간의 쪽을 영상이 알아봤고 그 쪽이 이 대사의 장과 같으면 앞 구간에 붙이지 않음
        marks = [mark(0.0, 1, 1, 1), mark(10.0, 2, None, 2), mark(20.0, 3, 3, 3)]
        used, _ = pipeline.pick_slide_marks({}, marks, [{"n": 1, "t": 0.0}, {"n": 3, "t": 19.5}])
        self.assertEqual(pages(used), [1, None, 3])

    def test_one_line_is_not_given_to_two_separate_unknown_segments(self):
        # 지원 님 재현: (0초 미상) → (20초 2장) → (20.5초 미상), slide_id가 모두 다르고 3장 첫 대사가 19.8초
        # 예전에는 앞·뒤 미상 구간이 같은 대사를 각각 가져가 3장 → 2장 → 3장
        marks = [mark(0.0, 1, None, 1), mark(20.0, 2, 2, 2), mark(20.5, 3, None, 3)]
        used, _ = pipeline.pick_slide_marks({}, marks, [{"n": 3, "t": 19.8}])
        self.assertEqual(pages(used), [None, 2, None])

    def test_line_candidate_of_one_unknown_segment_still_fills(self):
        # 대사가 미상 구간 하나의 후보일 때는 그대로 채움 (위 보류가 다른 경우까지 막지 않게)
        marks = [mark(0.0, 1, None, 1), mark(20.0, 2, 2, 2), mark(40.0, 3, None, 3)]
        used, _ = pipeline.pick_slide_marks({}, marks, [{"n": 1, "t": 0.5}, {"n": 3, "t": 41.0}])
        self.assertEqual(pages(used), [1, 2, 3])

    def test_number_checks_get_original_video_marks(self):
        # 지원 님 재현: 대본으로 채운 쪽 번호가 숫자 대조(slide_check)에 들어가면 영상에서 확인하지 않은 장을 정식 비교로 셈
        # → 시간표에는 채운 표시, 숫자 대조에는 원래 영상 표시 (채우기 전, 고치지 않은 목록 그대로)
        marks = [mark(0.0, 1, None, 1), mark(10.0, 2, 2, 2)]
        used, _ = pipeline.pick_slide_marks({}, marks, [{"n": 1, "t": 0.5}])
        self.assertEqual(pages(used), [1, 2])
        self.assertIs(pipeline.number_check_marks({}, marks), marks)
        self.assertEqual([m["page"] for m in pipeline.number_check_marks({}, marks)], [None, 2])
        # 영상 표시가 없으면(실시간 등) 요청에 온 표시 그대로 — 예전과 같음
        manual = [{"n": 3, "t": 5.0}]
        self.assertIs(pipeline.number_check_marks({"slides": manual}, []), manual)

    def test_known_pages_untouched_and_input_not_mutated(self):
        marks = [mark(0.0, 1, None), mark(10.0, 2, 2), mark(25.0, 3, None), mark(40.0, 4, 4)]
        estimated = [{"n": 1, "t": 0.0}, {"n": 2, "t": 9.5}, {"n": 3, "t": 26.0}]
        used, _ = pipeline.pick_slide_marks({}, marks, estimated)
        self.assertEqual(pages(used), [1, 2, 3, 4])
        self.assertEqual([m["page"] for m in marks], [None, 2, None, 4])  # 원래 목록은 그대로
        self.assertNotIn("page_estimated", marks[0])

    def test_bar_labels_match_ppt_pages_after_slide_info(self):
        titles = ["표지", "현황", "구축 방식", "일정"]
        marks = [mark(0.0, 1, None), mark(10.0, 2, 2), mark(25.0, 3, None), mark(40.0, 4, 4)]
        estimated = [{"n": 1, "t": 0.0}, {"n": 2, "t": 9.5}, {"n": 3, "t": 26.0}]
        used, _ = pipeline.pick_slide_marks({}, marks, estimated)
        slides = pipeline.slide_info(used, 50, None, [], {"slide_titles": "\n".join(titles)})
        self.assertEqual([s["page"] for s in slides], [1, 2, 3, 4])
        self.assertEqual([s["title"] for s in slides], titles)
        self.assertEqual([s.get("page_estimated", False) for s in slides], [True, False, True, False])


if __name__ == "__main__":
    unittest.main()
