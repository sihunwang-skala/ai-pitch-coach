"""영상 속 화면 선택과 자막 갱신에 대한 회귀 시험. 엔진 폴더에서 python tools/test_slide_video.py."""
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import audio, pipeline, scoring, slide_video as video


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

    def test_page_identity_survives_skips_revisits_and_ambiguous_text(self):
        titles = ["공통 머리글 전화 상담 현황", "공통 머리글 운영 인력 계획", "공통 머리글 보안 시스템", "공통 머리글 최종 도입 일정"]
        deck = [{"n": i, "text": title} for i, title in enumerate(titles, 1)]
        readings = [titles[1], titles[3], titles[1], "공통 머리글"]
        marks = [{"source": "video", "t": i, "n": i + 1, "ocr_text": text}
                 for i, text in enumerate(readings)]
        video.match_pages(marks, deck)
        slides = pipeline.slide_info({"slides": marks}, 4, None, [], {"slide_titles": "\n".join(titles)})
        self.assertEqual([row["page"] for row in slides], [2, 4, 2, None])
        self.assertEqual([row["visit"] for row in slides], [1, 2, 3, 4])
        self.assertEqual([row["title"] for row in slides], [titles[1], titles[3], titles[1], ""])
        findings = [{"start": i + 0.5} for i in range(4)]
        scoring.attach_slides(findings, slides)
        self.assertEqual([f["slide"] for f in findings], [2, 4, 2, None])

    def test_boundary_word_counts_time_and_syllables_on_one_page(self):
        words = [{"start": 0.5, "end": 1.5, "word": "발표"}]
        first = audio.slide_speech(words, 0, 1, None)
        second = audio.slide_speech(words, 1, 2, None)
        self.assertEqual((first["word_count"], first["speech_sec"], first["spm"]), (1, 1.0, 120))
        self.assertEqual((second["word_count"], second["speech_sec"], second["spm"]), (0, 0, None))

    def test_stalled_worker_releases_caller(self):
        start = time.monotonic()
        with self.assertRaisesRegex(ValueError, "시간 제한"):
            video.run_worker([sys.executable, "-c", "import time; time.sleep(60)"], 0.1)
        self.assertLess(time.monotonic() - start, 5)

    def test_caption_and_body_changes(self):
        after = self.frame.copy()
        after[172:184, 20:220] = 200
        self.assertEqual(video.difference(self.frame, after), 0)
        after[45:65, 20:220] = 200
        self.assertGreater(video.difference(self.frame, after), video.MIN_CHANGE)


if __name__ == "__main__":
    unittest.main()
