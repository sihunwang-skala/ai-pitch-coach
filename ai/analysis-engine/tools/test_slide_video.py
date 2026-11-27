"""영상 속 화면 선택과 자막 갱신에 대한 회귀 시험. 엔진 폴더에서 python tools/test_slide_video.py."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import slide_video as video


class SlideVideoTest(unittest.TestCase):
    def setUp(self):
        self.frame = np.zeros((video.HEIGHT, video.WIDTH, 3), dtype=np.int16)

    def test_late_visible_monitor(self):
        bright = self.frame.copy()
        bright[40:110, 80:200] = 230
        samples = [self.frame] * 2 + [bright] * 5
        with patch.object(video.subprocess, "run") as read:
            read.side_effect = [video.subprocess.CompletedProcess([], 0, f.astype('uint8').tobytes())
                                for f in samples]
            self.assertEqual(video.sample_layout("test.mov", 20), video.monitor_bounds(bright))

    def test_dim_display_in_different_positions(self):
        for top, left in [(12, 30), (100, 150)]:
            bright = self.frame.copy()
            bright[top:top + 65, left:left + 140] = 160
            samples = [self.frame] * 2 + [bright] * 5
            with patch.object(video.subprocess, "run") as read:
                read.side_effect = [video.subprocess.CompletedProcess([], 0, f.astype("uint8").tobytes())
                                    for f in samples]
                self.assertEqual(video.sample_layout("dim.mov", 20),
                                 (slice(top + 2, top + 63), slice(left + 2, left + 138)))

    def test_ocr_jitter_and_shared_title(self):
        before = "민원처리절차와운영시간에대해상세히안내합니다담당부서모집"
        after = "민원처리절차와운영시간에대해상세히안내합니다당담부셔모칩"
        self.assertTrue(video.same_text_or_build(before, after, modest_monitor_change=True))
        self.assertFalse(video.same_text_or_build("제안발표개요기술구성도와보안설계",
                                                  "제안발표개요운영일정과담당인력",
                                                  modest_monitor_change=True))

    def test_caption_and_body_changes(self):
        after = self.frame.copy()
        after[172:184, 20:220] = 200
        self.assertEqual(video.difference(self.frame, after), 0)
        after[45:65, 20:220] = 200
        self.assertGreater(video.difference(self.frame, after), video.MIN_CHANGE)


if __name__ == "__main__":
    unittest.main()
