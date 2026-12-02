"""compare_engine_turns 시험 — 합성 녹화 30초(엔진 timeline 0.1초 + LiDAR 조회 0.5초)로 기준값별 결과를 확인한다.

장면 설계(엔진 tw는 몸을 돌리면 음수, LiDAR 어깨 회전은 양수 — 부호가 반대여도 |각도|로 비교되는지까지 본다)
- 5~9초: 웹캠 −30°, LiDAR 32° → 둘 다 돌림
- 15~16.5초: 웹캠 −22°, LiDAR 18° → 20°에서는 엔진만(잘못 잡음), 15°에서는 둘 다
- 20~22초: 웹캠 −10°, LiDAR 25° → 20°에서는 LiDAR만(엔진이 놓침)
- 25~27초: 웹캠 −30°, LiDAR 값 없음(측정 대기) → 판단 불가
"""
import json
import unittest

from compare_engine_turns import ENGINE, _covered, compare, lidar_runs, lidar_series, report

RULES = json.loads((ENGINE / "rubric.json").read_text(encoding="utf-8"))["motion_rules"]


def webcam_tw(t):
    if 5 <= t < 9 or 25 <= t < 27:
        return -30.0
    if 15 <= t < 16.5:
        return -22.0
    if 20 <= t < 22:
        return -10.0
    return 0.0


def lidar_yaw(t):
    if 25 <= t < 27:
        return None
    if 5 <= t < 9:
        return 32.0
    if 15 <= t < 16.5:
        return 18.0
    if 20 <= t < 22:
        return 25.0
    return 1.0


TIMELINE = {"fps": 10, "frames": [{"t": round(i / 10, 1), "pose": True, "ls": [0.6, 0.4], "rs": [0.4, 0.4],
                                   "tw": webcam_tw(i / 10)} for i in range(300)]}


def sample(i, run="r1"):
    t = i * 500
    yaw = lidar_yaw(t / 1000)
    return {"t_ms": t + 20, "frame_t_ms_est": t, "frame_seq": i, "receiver_run_id": run, "source": "cable",
            "connection": "connected", "calibration": "ready", "tracking": yaw is not None,
            "angles": None if yaw is None else {"shoulder": yaw, "hip": 0.0, "twist": yaw}}


EXPERIMENT = {"format": "captainq-lidar-experiment-v1", "duration_ms": 30000, "samples": [sample(i) for i in range(60)]}


class CompareEngineTurns(unittest.TestCase):
    def test_20_degrees(self):
        r = compare(TIMELINE, EXPERIMENT, 20, RULES)
        self.assertEqual([round(x["start"]) for x in r["lidar_turns"]], [5, 20])     # 15~16.5초는 18°라 안 듦
        self.assertEqual([round(x["start"]) for x in r["engine_turns"]], [5, 15, 25])  # 20~22초는 −10°라 안 듦
        self.assertEqual([round(x["start"]) for x in r["caught"]], [5])              # 20초 돌림은 엔진이 놓침
        self.assertEqual([round(x["start"]) for x in r["wrong"]], [15])              # LiDAR 18° → 잘못 잡음
        self.assertEqual([round(x["start"]) for x in r["unknown"]], [25])            # LiDAR 값 없음 → 판단 불가
        self.assertGreater(r["seconds"]["lidar_missing"], 1.5)

    def test_15_degrees_catches_the_small_turn(self):
        r = compare(TIMELINE, EXPERIMENT, 15, RULES)
        self.assertEqual([round(x["start"]) for x in r["caught"]], [5, 15])
        self.assertEqual(r["wrong"], [])

    def test_same_frame_counted_once_and_receiver_restart(self):
        dup = dict(EXPERIMENT, samples=[sample(10), dict(sample(10), t_ms=5300), sample(11, run="r2") | {"frame_seq": 10}])
        series = lidar_series(dup)
        self.assertEqual([(round(t, 2), y) for t, y in series], [(5.0, 32.0), (5.3, None), (5.5, 32.0)])

    def test_runs_break_on_gap(self):
        series = [(0.0, 30.0), (0.5, 30.0), (1.0, 30.0), (3.0, 30.0), (3.5, 30.0), (4.0, 30.0)]
        self.assertEqual(lidar_runs(series, 20), [{"start": 0.0, "end": 1.0}, {"start": 3.0, "end": 4.0}])

    def test_report_table(self):
        text = "\n".join(report(TIMELINE, EXPERIMENT, [15, 20, 25], RULES))
        # 열: 웹캠 기준값 | LiDAR 돌림 | 엔진 돌림 | 겹친 LiDAR 구간 | 웹캠 판단 불가 | 잘못 잡음 | LiDAR 판단 불가
        self.assertIn("| 20° | 2 | 3 | 1/2 (50%) | 0 | 1 | 1 |", text)
        self.assertIn("엔진 몸 방향 기준(tw 중앙값) 0.0°", text)
        self.assertIn("LiDAR 기준 20° 고정", text)

    def test_lidar_degree_fixed_across_rows(self):
        # #197 지원 님 리뷰 2: 웹캠 기준값을 바꿔도 LiDAR 돌림(같은 동작)은 그대로여야 행끼리 비교가 됨
        fixed = [compare(TIMELINE, EXPERIMENT, d, RULES, 20) for d in (15, 20, 25)]
        self.assertEqual([len(r["lidar_turns"]) for r in fixed], [2, 2, 2])
        moving = [compare(TIMELINE, EXPERIMENT, d, RULES) for d in (15, 20, 25)]
        self.assertEqual([len(r["lidar_turns"]) for r in moving], [3, 2, 2])  # 예전 동작: 15°에서 18° 돌림까지 들어와 행마다 동작이 달라짐

    def test_webcam_all_missing_is_unmeasurable(self):
        # #197 지원 님 리뷰 1: 웹캠이 아무것도 못 봤으면 'LiDAR만'이 아니라 측정 불가
        r = compare({"frames": []}, EXPERIMENT, 20, RULES, 20)
        self.assertEqual((len(r["web_unknown"]), r["judged"], r["engine_turns"]), (2, 0, []))
        self.assertEqual(r["seconds"]["lidar_only"], 0)
        text = "\n".join(report({"frames": []}, EXPERIMENT, [20], RULES))
        self.assertIn("| 20° | 2 | 0 | 측정 불가 | 2 |", text)

    def test_too_few_pose_frames_like_engine(self):
        # 상반신 장면 20장 미만이면 엔진이 몸 돌림 판정을 안 함 → 전 구간 웹캠 값 없음
        few = {"frames": TIMELINE["frames"][:19]}
        r = compare(few, EXPERIMENT, 20, RULES, 20)
        self.assertEqual((r["engine_turns"], r["judged"]), ([], 0))

    def test_webcam_gap_removes_turn_from_denominator(self):
        # 20~22초 LiDAR 돌림 동안 웹캠에 몸 방향이 없으면 놓침이 아니라 웹캠 판단 불가 → 1/1
        frames = [dict(f, tw=None) if 19.5 <= f["t"] < 22.5 else f for f in TIMELINE["frames"]]
        r = compare({"frames": frames}, EXPERIMENT, 20, RULES, 20)
        self.assertEqual([round(x["start"]) for x in r["web_unknown"]], [20])
        self.assertEqual((len(r["caught"]), r["judged"], r["missed"]), (1, 1, []))
        self.assertGreater(r["seconds"]["webcam_missing"], 2.5)

    def test_missing_spans_merged_before_coverage(self):
        # #197 지원 님 재현: 겹치는 결측을 두 번 더하면 48%가 58%로 50%를 넘어 판단 불가로 잘못 갈림
        seg = {"start": 0.0, "end": 2.6}
        self.assertFalse(_covered(seg, [(0.0, 1.0), (0.75, 1.25)]))   # 실제 결측 1.25초(48%)
        self.assertTrue(_covered(seg, [(0.0, 1.0), (1.0, 1.4)]))      # 1.4초(54%)

    def test_different_recordings_stop(self):
        exp = dict(EXPERIMENT, recording_id="a")
        with self.assertRaises(ValueError):
            report(dict(TIMELINE, recording_id="b"), exp, [20], RULES)
        same = "\n".join(report(dict(TIMELINE, recording_id="a"), exp, [20], RULES))
        self.assertNotIn("구형 파일", same)
        self.assertIn("구형 파일", "\n".join(report(TIMELINE, exp, [20], RULES)))   # 한쪽 ID 없음 → 안내

    def test_webcam_lost_during_turn_is_not_caught(self):
        # #197 지원 님 리뷰 3: 엔진 돌림 5~9초(−30°)인데 5.5~8.5초는 pose=False, LiDAR 돌림은 6~8초(+30°)
        # → 포착 0 · 웹캠 판단 불가 1 · 측정 불가. 겹침 여유(0.5초)가 결측을 건너 맞추지도 않아야 함
        frames = [dict(f, tw=-30.0 if 5 <= f["t"] < 9 else 0.0, pose=not (5.5 <= f["t"] < 8.5)) for f in TIMELINE["frames"]]
        exp = dict(EXPERIMENT, samples=[dict(sample(i), angles={"shoulder": 30.0 if 6 <= i / 2 < 8 else 1.0, "hip": 0.0, "twist": 0.0})
                                        for i in range(60)])
        r = compare({"frames": frames}, exp, 20, RULES, 20)
        self.assertEqual([round(x["start"]) for x in r["engine_turns"]], [5])
        self.assertEqual((len(r["caught"]), len(r["web_unknown"]), r["judged"]), (0, 1, 0))
        self.assertEqual(r["seconds"]["both"], 0.0)
        self.assertIn("| 20° | 1 | 1 | 측정 불가 | 1 |", "\n".join(report({"frames": frames}, exp, [20], RULES)))

    def test_rejects_other_format(self):
        with self.assertRaises(ValueError):
            lidar_series({"format": "x", "samples": []})


if __name__ == "__main__":
    unittest.main()
