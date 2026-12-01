"""발화 위치에 따른 인사 판정, RC2 연결, 입력이 없는 경우를 확인한다."""
from pathlib import Path
import copy
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import audio, form_checks, pipeline, rules


def timed(lines):
    return [{"word": token, "start": start + i * .3, "end": start + (i + 1) * .3}
            for start, text in lines for i, token in enumerate(text.split())]


class FormChecks(unittest.TestCase):
    def test_greetings_use_speech_edges(self):
        words = timed([(20, "여러분 안녕하십니까?"), (55, "절차를 설명합니다."),
                       (88, "경청해 주셔서 감사합니다."), (89, "질문 받겠습니다.")])
        opening, closing, time = form_checks.build(words, None)
        self.assertEqual([opening["ok"], closing["ok"], time["ok"]], [True, True, None])
        for text in ["여기까지 발표를 마치겠습니다.", "감사합니다 질문을 받겠습니다", "이상입니다."]:
            with self.subTest(text=text):
                self.assertTrue(form_checks.build(timed([(90, text)]), None)[1]["ok"])

    def test_middle_thanks_and_company_are_not_greetings(self):
        for lines in [
            [(0, "주식회사 큐랩입니다."), (30, "안녕하세요. 감사합니다."), (60, "보안 감사 결과입니다.")],
            [(0, "결론입니다."), (5, "감사합니다."), (8, "마지막 수치는 두 배입니다.")],
            [(0, "예산은 2억 이상입니다.")],
            [(0, "예시의 안녕하세요라는 표현입니다."), (3, "질문 받겠습니다.")],
        ]:
            with self.subTest(lines=lines):
                self.assertEqual([r["ok"] for r in form_checks.build(timed(lines), None)[:2]], [False, False])

    def test_no_transcript_is_unknown(self):
        self.assertEqual([r["ok"] for r in form_checks.build([], None)], [None]*3)

    def test_analyze_and_rescore_without_form_checks(self):
        words = timed([(1, "안녕하십니까."), (10, "감사합니다.")])
        for w in words:
            w["prob"] = .9
        with patch.object(audio, "load_audio", return_value=np.zeros(audio.SR*12, dtype=np.float32)):
            report = pipeline.analyze(Path("sample.wav"), {}, "시험", words=words, use_llm=False,
                                      project={"time_limit_min": 0.2}, log=lambda *_: None)
        checks = report.pop("form_checks")
        self.assertEqual([r["ok"] for r in checks], [True, True, True])
        again = pipeline.rescore(copy.deepcopy(report), {}, log=lambda *_: None)
        self.assertEqual(again["form_checks"], checks)
        self.assertEqual(again["total"], report["total"])
        self.assertEqual(again["schemaVersion"], report["schemaVersion"])
        self.assertEqual({k: i["score"] for k, i in again["items"].items()},
                         {k: i["score"] for k, i in report["items"].items()})

    def test_rc2_is_the_only_time_source(self):
        for limit, duration, expected in [(None, 60, None), (1, 59, True), (1, 80, False)]:
            with self.subTest(limit=limit):
                rc2 = rules.check_time({"time_limit_min": limit}, duration)
                time = form_checks.build([], {"checks": [rc2]})[-1]
                self.assertEqual(time, dict(kind="time_limit", rule_ref="RC2", ok=expected,
                                            message=rc2["message"]))


if __name__ == "__main__":
    unittest.main()
