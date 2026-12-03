"""지도를 투사한 화면처럼 밝은 바탕이 여러 조각으로 나뉘는 경우의 회귀 시험."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import slide_video as video


def projected_grid(top, left, sample):
    frame = np.full((video.HEIGHT, video.WIDTH, 3), 55, dtype=np.uint8)
    screen = frame[top:top + 80, left:left + 150]
    screen[:] = 220
    # 장마다 가로·세로 격자가 이동해 각각의 프레임에서는 큰 흰 사각형이 생기지 않는다.
    for x in range((sample * 17) % 42, 150, 42):
        screen[:, x:x + 6] = 85
    for y in range((sample * 13) % 34, 80, 34):
        screen[y:y + 5, :] = 85
    return frame


class ProjectorBoundsTest(unittest.TestCase):
    def test_mixed_pages_recover_the_fixed_projection_at_different_positions(self):
        for top, left in ((43, 59), (75, 154)):
            with self.subTest(top=top, left=left):
                frames = [projected_grid(top, left, i) for i in range(7)]
                self.assertTrue(all(video.monitor_bounds(f) is None for f in frames))
                with patch.object(video.subprocess, "run") as read:
                    read.side_effect = [video.subprocess.CompletedProcess([], 0, f.tobytes()) for f in frames]
                    self.assertEqual(video.sample_layout("test.mov", 20),
                                     (slice(top, top + 80), slice(left, left + 150)))

    def test_temporal_candidate_must_show_changing_content(self):
        wall = np.full((video.HEIGHT, video.WIDTH, 3), 55, dtype=np.uint8)
        wall[40:120, 60:210] = 200
        # 카메라 노출만 바뀌고 화면 내부의 내용은 고정돼 있다.
        frames = [wall + shift for shift in (0, 35, 5, 30, 10, 40, 15)]
        self.assertIsNone(video.projected_bounds(frames))

    def test_independent_samples_must_agree_on_position(self):
        frames = [projected_grid(20 if i % 2 else 90, 50, i) for i in range(7)]
        self.assertIsNone(video.projected_bounds(frames))


if __name__ == "__main__":
    unittest.main()
