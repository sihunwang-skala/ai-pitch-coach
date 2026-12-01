"""실제 모델 없이 CPU·GPU 전사와 최종 리포트의 제외 기록을 확인한다."""
import json
import os
import tempfile
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import numpy as np
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reanalyze_project
import whisper_server
from analysis import audio, pipeline


class DroppedSegmentsTest(unittest.TestCase):
    def setUp(self):
        self.samples = np.zeros(audio.SR * 4, dtype=np.float32)
        word = SimpleNamespace(word=" 발표", start=1.0, end=1.5, probability=0.9)
        rejected = SimpleNamespace(text=" 시청해 주셔서", start=0.2, end=0.8,
                                   no_speech_prob=0.403, avg_logprob=-0.2, words=[])
        kept = SimpleNamespace(text=" 발표", start=1.0, end=1.5, no_speech_prob=0.1,
                               avg_logprob=-0.1, words=[word])
        model = Mock()
        model.transcribe.return_value = ([rejected, kept], None)
        for ctx in (patch.object(audio, "_model", return_value=model),
                    patch.object(audio, "stt_device", return_value=("cpu", "int8")),
                    patch.dict(os.environ, STT_GPU_URL="")):
            ctx.start()
            self.addCleanup(ctx.stop)

    def snapshot(self):
        dropped = audio.DropLog()
        words = audio.transcribe(self.samples, offset=3, dropped_segments=dropped)
        return words, dropped.result()

    def test_cpu_gpu_and_fallback(self):
        words, dropped = self.snapshot()
        self.assertEqual(words, [dict(word="발표", start=4.0, end=4.5, prob=0.9)])
        self.assertEqual(dropped, [dict(t0=3.2, t1=3.8, text="시청해 주셔서",
                                        prob=0.4, reason="자막·방송 관용 문구")])
        audio.stt_used_reset()
        client = TestClient(whisper_server.app)
        self.addCleanup(client.close)

        def send(url, files, data, **kwargs):
            return client.post("/transcribe", files=files, data=data)

        with patch.dict(os.environ, STT_GPU_URL="http://whisper"), patch.object(httpx, "post", side_effect=send):
            self.assertEqual(self.snapshot(), (words, dropped))
            self.assertIn(audio.GPU_SERVER_DEVICE, audio.stt_used())
        legacy = httpx.Response(200, json={"words": words}, request=httpx.Request("POST", "http://whisper"))
        with patch.dict(os.environ, STT_GPU_URL="http://whisper"), patch.object(httpx, "post", return_value=legacy):
            self.assertEqual(self.snapshot(), (words, None))
        with patch.dict(os.environ, STT_GPU_URL="http://whisper"), patch.object(httpx, "post", side_effect=httpx.ConnectError("offline")):
            self.assertEqual(self.snapshot(), (words, dropped))

    def test_rule_boundaries(self):
        for text, prob, logprob, rejected in [
                ("뉴스 분석", 0.3, -0.8, False), ("뉴스 분석", 0.31, -0.8, True),
                ("뉴스 분석", 0.3, -0.81, True), ("내용", 0.6, -1.1, False),
                ("내용", 0.61, -1.0, False), ("내용", 0.61, -1.1, True)]:
            self.assertEqual(audio.is_hallucination(text, prob, logprob), rejected)

    def test_gap_excludes_context(self):
        def decode(*args, dropped_segments, **kwargs):
            dropped_segments.record([dict(t0=t, t1=t+0.2) for t in (0.5, 1.5, 2.9, 3.1)])
            return []

        dropped = audio.DropLog()
        with patch.object(audio, "word_gaps", return_value=[(1, 3)]), patch.object(audio, "transcribe", side_effect=decode):
            audio.fill_live_gaps(self.samples, [], dropped_segments=dropped, log=lambda *_: None)
        self.assertEqual(dropped.result(), [dict(t0=1.5, t1=1.7), dict(t0=2.9, t1=3.1)])

    def test_report_owns_its_records(self):
        with patch.object(audio, "load_audio", return_value=self.samples):
            def report(**kwargs):
                return pipeline.analyze(Path("sample.wav"), {}, "시험", use_llm=False, log=lambda *_: None, **kwargs)

            recorded = report()
            self.assertEqual([s["text"] for s in recorded["dropped_segments"]], ["시청해 주셔서"])
            corrected = report(words=recorded["words"])
            self.assertIsNone(corrected["dropped_segments"])
            with patch.object(audio._model.return_value, "transcribe", return_value=([], None)):
                self.assertEqual(report()["dropped_segments"], [])

    def test_partial_collection(self):
        log = audio.DropLog()
        log.record([])
        log.record(None)
        self.assertIsNone(log.result())
        log.record([{"text": "관측됨"}])
        self.assertEqual(log.result(), [{"text": "관측됨"}])

    def test_reanalysis_reuses_recorded_state(self):
        for fields in ({}, {"dropped_segments": None}, {"dropped_segments": []},
                       {"dropped_segments": [{"text": "보존할 원문", "prob": 0.423}]}):
            with self.subTest(fields=fields), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                session = root / "sessions" / "sid"
                session.mkdir(parents=True)
                (root / "project.json").write_text("{}")
                (session / "media.wav").touch()
                for name in ("meta", "timeline"):
                    (session / f"{name}.json").write_text("{}")
                old = dict(title="시험", words=[], created="2026-11-30", **fields)
                report_path = session / "report.json"
                report_path.write_text(json.dumps(old))
                with patch.multiple(reanalyze_project, DATA=session.parent, PROJECTS=root,
                                    BACKUP=root / "backup", analyze=Mock(return_value={"total": None})), \
                     patch.object(sys, "argv", ["reanalyze_project", "project", "sid"]):
                    reanalyze_project.main()
                self.assertEqual(json.loads(report_path.read_text())["dropped_segments"], fields.get("dropped_segments"))


if __name__ == "__main__":
    unittest.main()
