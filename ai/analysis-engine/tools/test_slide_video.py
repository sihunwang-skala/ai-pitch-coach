"""영상 속 화면 선택과 자막 갱신에 대한 회귀 시험. 엔진 폴더에서 python tools/test_slide_video.py."""
import io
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

    def test_revisit_without_deck_needs_layout_and_text(self):
        marks = [
            {"layout": layout, "ocr_text": text}
            for layout, text in [([0, 1, 2], "운영보안기술도입계획"), ([2, 1, 0], "운영보안기술도입계획"),
                                 ([0, 1, 2], "일정관리비용추산내용"), ([0, 2, 4], "운영보안기술도입계획")]
        ]
        video.match_pages(marks, [])
        self.assertEqual([m["slide_id"] for m in marks], [1, 2, 3, 1])
        self.assertTrue(all("page" not in m and "layout" not in m for m in marks))

    def test_chart_revisits_with_one_changed_bar(self):
        first = self.frame.copy()
        first[40:160, 70:95] = 180
        first[70:160, 140:165] = 180
        second = first.copy()
        second[65:70, 140:165] = 180
        for text in ("", "분기별예상수요와운영예산집행금액"):
            with self.subTest(text=text):
                marks = [{"layout": video.layout_signature(f), "chart_thumbnail": video.chart_thumbnail(f),
                          "ocr_text": text} for f in (first, second, first.copy())]
                video.match_pages(marks, [])
                self.assertEqual([m["slide_id"] for m in marks], [1, 2, 1])
                self.assertTrue(all("chart_thumbnail" not in m for m in marks))

    def test_numeric_value_change_takes_precedence_over_layout(self):
        marks = [{"layout": [0, 1, 4], "ocr_text": f"분기별예상수요와운영예산집행금액{n}"}
                 for n in (120, 128, 120)]
        video.match_pages(marks, [])
        self.assertEqual([m["slide_id"] for m in marks], [1, 2, 1])

    def test_revisit_rate_uses_combined_speech_time(self):
        rows = [
            dict(slide_id=1, page=None, visit=1, dur=5, word_count=3, syllable_count=8, speech_sec=2),
            dict(slide_id=2, page=None, visit=2, dur=4, word_count=0, syllable_count=0, speech_sec=0),
            dict(slide_id=1, page=None, visit=3, dur=10, word_count=5, syllable_count=12, speech_sec=6),
        ]
        first, second = pipeline.slide_totals(rows)
        self.assertEqual((first["visits"], first["dur"], first["word_count"], first["spm"]), ([1, 3], 15, 8, 150))
        self.assertIsNone(second["spm"])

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

    def camera_marks(self, sequence):
        # page=None이면 카메라가 돌아서서 화면 바깥 배경까지 바뀐다.
        bounds = (slice(18, 100), slice(40, 192))
        chunks = []
        for page, count in sequence:
            frame = np.zeros(self.frame.shape, dtype=np.uint8)
            if page is None:
                frame[:] = 255
            else:
                frame[bounds] = page * 10
            chunks.append(frame.tobytes() * count)
        with (patch.object(video, "sample_layout", return_value=bounds),
              patch.object(video, "monitor_features", side_effect=lambda f, b: int(f[b][0, 0, 0])),
              patch.object(video, "monitor_difference", side_effect=lambda a, b: abs(a - b)),
              patch.object(video, "ocr", return_value=""),
              patch.object(video.subprocess, "Popen") as popen):
            process = popen.return_value.__enter__.return_value
            process.stdout = io.BytesIO(b"".join(chunks))
            return video.detect_frames("clip", sum(n for _, n in sequence) / 10)

    def test_navigation_then_terminal_camera_loss(self):
        marks = self.camera_marks([(1, 12), (2, 5), (3, 5), (None, 16)])
        self.assertEqual([(m["t"], m["end"]) for m in marks], [(0, 1.2)])

    def test_sustained_loss_without_navigation_and_brief_occlusion(self):
        self.assertEqual(self.camera_marks([(1, 24), (None, 15)])[0]["end"], 2.4)
        self.assertNotIn("end", self.camera_marks([(1, 24), (None, 4), (1, 15)])[0])

    def test_navigation_then_resumed_presentation(self):
        marks = self.camera_marks([(1, 12), (2, 6), (3, 4), (4, 20)])
        self.assertEqual([(m["t"], m.get("end")) for m in marks], [(0, 1.2), (2.2, None)])
        restored = self.camera_marks([(1, 12), (2, 6), (3, 4), (1, 20)])
        self.assertEqual([(m["t"], m.get("end")) for m in restored], [(0, None)])

    def test_outside_words_do_not_count_toward_last_slide(self):
        marks = [{"n": 1, "t": 0, "source": "video", "page": 2, "end": 2.0}]
        findings = [{"start": 2.0, "type": "improve"}]
        slides = pipeline.slide_info({"slides": marks}, 5, None, findings, None)
        self.assertEqual((slides[0]["dur"], slides[0]["improve"]), (2, 0))
        scoring.attach_slides(findings, slides)
        self.assertIsNone(findings[0]["slide"])
        words = [{"start": t, "end": t + 0.5, "word": "발표"} for t in (1, 2, 3)]
        self.assertEqual(audio.slide_speech(words, 0, slides[0]["end"], None)["word_count"], 1)
        self.assertEqual(len(words), 3)

    def test_caption_and_body_changes(self):
        after = self.frame.copy()
        after[172:184, 20:220] = 200
        self.assertEqual(video.difference(self.frame, after), 0)
        after[45:65, 20:220] = 200
        self.assertGreater(video.difference(self.frame, after), video.MIN_CHANGE)


if __name__ == "__main__":
    unittest.main()
