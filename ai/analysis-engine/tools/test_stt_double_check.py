"""외부 호출 없이 재전사 후보, 기본 분석 경로, CPU/GPU 디코딩 조건을 검증한다."""
from contextlib import closing
import copy
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
import numpy as np
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import whisper_server
from analysis import audio, pipeline, stt_double_check as check


def word(text, start, end):
    return {"word": text, "start": start, "end": end, "prob": .9}


class Verify(unittest.TestCase):
    def setUp(self):
        self.wav = np.zeros(audio.SR * 8, dtype=np.float32)
        self.words = [word(t, n, n+.45) for n, t in enumerate(
            ["오늘", "두", "번", "AI를", "소개합니다."])]
        self.terms = ["AI"]

    def test_target_selection(self):
        words = [word(t, i, i+.5) for i, t in enumerate(
            ["뒤에만", "개선했습니다.", "한빛시스템", "한빛시는", "1,200", "통", "2026"])]
        self.assertEqual(list(check.targets(words, check.term_patterns(["한빛시"]))),
                         [(3, 3), (4, 5), (6, 6)])

    def test_only_changed_target_marked(self):
        original = copy.deepcopy(self.words)
        with patch.object(audio, "transcribe", side_effect=[
            [word("세 번", 1, 2.4)], [word("에이아이", 3, 3.4)]]) as decode:
            out = check.annotate(self.wav, self.words, self.terms, None, [])
        self.assertEqual(out, [dict(w, double_check=check.MARK) if i in (1, 2) else w
                               for i, w in enumerate(original)])
        self.assertEqual(self.words, original)
        self.assertEqual(decode.call_count, 2)
        for call in decode.call_args_list:
            self.assertGreater(len(call.args[0]), 3*audio.SR)
            self.assertIs(call.kwargs["prompt"], False)
            self.assertTrue(call.kwargs["second_pass"])

    def test_changed_unit_and_repeated_occurrences(self):
        words = [word("2개", 0., .7), word("그리고", .8, 1.), word("2개", 1.2, 2.)]
        with patch.object(audio, "transcribe", side_effect=[[word("두 개", 0, .7)], [word("2명", 1.2, 2.)]]):
            result = check.annotate(self.wav, words, [], None, [])
        self.assertEqual(result, [*words[:2], dict(words[2], double_check=check.MARK)])

    def test_review_false_alarms(self):
        for original, heard in [
            ("3가지", "세 가지"), ("3가지", "세가지"), ("6달", "감사합니다."),
            ("한 번쯤", "버튼!"), ("1200", "선이백"),
            ("두 번", "그리고, 어, 그러니까 발표를 시작하겠습니다"),
            ("6달", "6달 6달 6달 7달 7달 7달"),
        ]:
            with self.subTest(original=original, heard=heard):
                words = [word(original, 2, 3)]
                self.assertEqual(list(check.targets(words, [])), [(0, 0)])
                with patch.object(audio, "transcribe", return_value=[word(heard, 2, 3)]):
                    self.assertEqual(check.annotate(self.wav, words, [], None, []), words)
        self.assertNotEqual(check.reliable_key([word("네 가지", 2, 3)], 2, 3, []),
                            check.reliable_key([word("세가지", 2, 3)], 2, 3, []))

    def test_context_and_unreliable_alternative(self):
        words = [word("2개", 2, 3)]
        for second, marked in [
            ([word("3개", 1, 2), word("두 개", 2, 3), word("4개", 3, 4)], False),
            ([word("3개", 1, 2), word("세 개", 2, 3), word("4개", 3, 4)], True),
            ([dict(word("3개", 2, 3), prob=.2)], False),
            ([word("3개", 2, 3), *[word("반복", 3+i, 4+i) for i in range(3)]], False),
            ([word("엉뚱한 3개 문장", 2, 3)], False),
        ]:
            with self.subTest(second=second), patch.object(audio, "transcribe", return_value=second):
                out = check.annotate(self.wav, words, [], None, [])
                self.assertEqual("double_check" in out[0], marked)

    def test_term_requires_another_official_term_at_the_target(self):
        words = [word("한빛시는", 2, 3)]
        for heard, marked in [("큐랩은", True), ("한빛시", False), ("그래서", False), ("2개", False)]:
            with self.subTest(heard=heard), patch.object(audio, "transcribe", return_value=[word(heard, 2, 3)]):
                result = check.annotate(self.wav, words, ["한빛시", "큐랩"], None, [])
                self.assertEqual("double_check" in result[0], marked)

    def test_equal_and_failed(self):
        with patch.object(audio, "transcribe", side_effect=[[word("2회", 1, 2.4)], []]):
            self.assertEqual(check.annotate(self.wav, self.words, self.terms, None, []), self.words)
        warnings = []
        with patch.object(audio, "transcribe", side_effect=RuntimeError):
            self.assertEqual(check.annotate(self.wav, self.words, self.terms, None, warnings), self.words)
        self.assertEqual(len(warnings), 1)

    def test_pipeline_modes_and_score(self):
        def run(**kw):
            return pipeline.analyze(Path("test.wav"), {}, "시험", use_llm=False, log=lambda *_:None,
                                    project={"terms": "AI"}, **kw)
        with patch.object(audio, "load_audio", return_value=self.wav), patch.object(audio, "transcribe") as decode:
            with patch.dict(os.environ, STT_DOUBLE_CHECK="0"):
                decode.return_value = self.words
                baseline = run()
                self.assertEqual(decode.call_count, 1)
            with patch.dict(os.environ, STT_DOUBLE_CHECK="1"):
                decode.side_effect = [self.words, [word("세 번", 1, 2.4)], [word("AI", 3, 3.4)]]
                revised = run()
                for key in ("transcript", "total", "items", "metrics_raw", "findings"):
                    self.assertEqual(revised[key], baseline[key])
                self.assertIn("double_check", revised["words"][1])
                self.assertIn("stt_double_check", revised["timing"])
                decode.reset_mock()
                for reuse in (True, False):
                    self.assertEqual(run(words=self.words, reuse_words=reuse)["words"], self.words)
                decode.assert_not_called()

    def test_local_and_gpu_use_distinct_decoder(self):
        model = Mock()
        model.transcribe.return_value = ([], None)
        with closing(TestClient(whisper_server.app)) as client, patch.object(audio, "_model", return_value=model), \
             patch.object(audio, "stt_device", return_value=("cpu","int8")):
            def send(url, files, data, **kw):
                return client.post("/transcribe", files=files, data=data)
            with patch.dict(os.environ, STT_GPU_URL="http://gpu"), patch.object(httpx, "post", side_effect=send):
                audio.transcribe(self.wav)
                self.assertNotIn("beam_size", model.transcribe.call_args.kwargs)
                audio.transcribe(self.wav, second_pass=True)
                self.assertEqual(model.transcribe.call_count, 2)
                self.assertEqual(model.transcribe.call_args.kwargs["beam_size"], 1)
                self.assertEqual(model.transcribe.call_args.kwargs["temperature"], 0.)
            legacy = httpx.Response(200, json={"words":[]}, request=httpx.Request("POST","http://gpu"))
            with patch.dict(os.environ, STT_GPU_URL="http://gpu"), patch.object(httpx, "post", return_value=legacy):
                audio.transcribe(self.wav, second_pass=True)
                self.assertEqual(model.transcribe.call_count, 3)
                self.assertEqual(model.transcribe.call_args.kwargs["beam_size"], 1)


if __name__ == "__main__":
    unittest.main()
