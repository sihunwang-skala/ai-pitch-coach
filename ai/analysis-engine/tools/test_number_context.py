"""리허설 숫자 대조와 다음 Q&A에 넘길 발화 근거를 함께 검증한다."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import crosscheck as C, qa_materials as Q


def sentence(t, text):
    return {"start": t, "end": t + 1, "text": text}


# 예시 발표에서 의도한 감소량 차이를 재현하는 문장.
PROPOSAL = "반복 문의의 절반을 AI가 맡으면 하루 약 380통의 전화가 줄어든다"
RFP = "민원 콜센터에 하루 평균 1,200통의 전화가 들어오며, 그중 62%가 반복 문의이다."
INCOMING = sentence(22.65, "민원 콜센터에는 하루 평균 1200통의 전화가 들어옵니다.")
REDUCTION = sentence(174.48, "반복 문의의 절반만 AI가 맡아도 하루 370통의 전화가 줄어듭니다.")


class NumberContextTest(unittest.TestCase):
    def test_recorded_proposal_quotes_and_example_proposal(self):
        # 녹화01 리포트(20261130-015424-92d6)의 doc에 저장된 촬영 당시 제안서 원문 두 행.
        recorded_quotes = ("하루 전화 상담 건수 | 1,200건 | 약 830건 (하루 370통 감소)\n"
                           "3~4개월 | 민원여권과 1곳 시범 운영, 상담사 2명 주간 검토 | 정답률 90% 이상 항목만 확대")
        samples = Path(__file__).resolve().parents[1] / "web" / "samples"
        example_proposal = (samples / "hanbit_proposal.txt").read_text()
        accuracy = sentence(161.23, "시범 기간의 정답률이 90 %에 미치지 못하면 그 항목은 확대하지 않습니다.")
        sents = [INCOMING, accuracy, REDUCTION, sentence(255.44, INCOMING["text"])]
        for doc, matched, differences in (
            (recorded_quotes, 4, []),
            (example_proposal, 2, [(90, 95), (370, 380)]),
        ):
            with self.subTest(matched=matched):
                project = {"proposal_text": doc, "rfp_text": RFP}
                cross = C.check_numbers(sents, doc, RFP)
                self.assertEqual(cross["matched"], matched)
                self.assertEqual([(x["said_value"], x["doc_value"]) for x in cross["mismatches"]], differences)
                rows = Q.build(project, {"transcript": sents, "crosscheck": cross})["qa_materials"]
                question_times = sorted(r["said_at"] for r in rows if r["key"].startswith(("num|", "alt|")))
                self.assertEqual(question_times, [x["t"] for x in cross["mismatches"]])

    def test_report_and_qa_quote_the_same_reduction(self):
        sents = [INCOMING, REDUCTION, sentence(255.44, INCOMING["text"])]
        cross = C.check_numbers(sents, PROPOSAL, RFP)
        self.assertEqual(cross["matched"], 2)
        self.assertEqual([(m["said_value"], m["doc_value"]) for m in cross["mismatches"]], [(370, 380)])
        report = {"transcript": sents, "crosscheck": cross}
        rows = Q.build({"proposal_text": PROPOSAL, "rfp_text": RFP}, report)["qa_materials"]
        numeric = [r for r in rows if r["type"] == Q.T_NUM]
        self.assertEqual(len(numeric), 1)
        self.assertEqual(numeric[0]["speech_ref"], {"said": True, "t": 174.48, "quote": REDUCTION["text"]})
        self.assertIn("370통", numeric[0]["question"])

    def test_equal_value_on_another_metric_does_not_hide_mismatch(self):
        doc = "신고 감소량은 60건, 신고 접수량은 50건입니다."
        r = C.check_numbers([sentence(0, "신고 감소량은 50건입니다.")], doc)
        self.assertEqual([(m["said_value"], m["doc_value"]) for m in r["mismatches"]], [(50, 60)])

    def test_explicit_metric_precedes_unlabelled_equal_value(self):
        for doc in ("주문 50건\n주문 감소량은 60건", "주문 감소량은 60건\n주문 50건"):
            with self.subTest(doc=doc):
                r = C.check_numbers([sentence(0, "주문이 50건 줄었습니다.")], doc)
                self.assertEqual([(m["said_value"], m["doc_value"]) for m in r["mismatches"]], [(50, 60)])

    def test_endpoint_is_distinct_from_amount_changed(self):
        doc = "주문 80건 감소"
        for text in ("주문 80건에서 50건으로 감소했습니다.", "주문 50건까지 줄었습니다."):
            with self.subTest(text=text):
                r = C.check_numbers([sentence(0, text)], doc)
                self.assertEqual((r["matched"], r["mismatches"]), (0, []))

    def test_estimate_of_a_named_reduction_is_still_a_reduction(self):
        r = C.check_numbers([sentence(0, "신고 감소량은 50건으로 추산합니다.")], "신고 60건 감소")
        self.assertEqual([(m["said_value"], m["doc_value"]) for m in r["mismatches"]], [(50, 60)])

    def test_increase_and_decrease_with_total(self):
        doc = "주문 총 60건 감소"
        for text in ("주문 총 60건 증가했습니다.", "주문 총 70건 늘었습니다."):
            with self.subTest(text=text):
                r = C.check_numbers([sentence(0, text)], doc)
                self.assertEqual((r["matched"], r["mismatches"]), (0, []))

    def test_unlabelled_count_still_compares(self):
        r = C.check_numbers([sentence(0, "상담 문의는 50건입니다.")], "상담 문의는 60건입니다.")
        self.assertEqual([(m["said_value"], m["doc_value"]) for m in r["mismatches"]], [(50, 60)])

    def test_existing_evidence_keys_use_best_confirmed_quote(self):
        # 구형 리포트도 같은 문서 수치 하나에 여러 발화를 저장할 수 있다.
        good = C.check_numbers([REDUCTION], PROPOSAL)["mismatches"][0]
        weak = dict(good, said="1200통", said_value=1200, t=INCOMING["start"], sentence=INCOMING["text"], overlap=2)
        later = dict(good, t=250)
        unsure = dict(weak, kind=C.ST_UNSURE, overlap=20)
        sents = [INCOMING, REDUCTION, sentence(250, REDUCTION["text"])]
        project = {"proposal_text": PROPOSAL}

        def build(matches):
            report = {"transcript": sents, "crosscheck": {"mismatches": matches}}
            return [r for r in Q.build(project, report)["qa_materials"] if r["type"] == Q.T_NUM]

        key = build([weak])[0]["key"]
        for matches in ([weak, later, good, unsure], [unsure, good, later, weak]):
            rows = build(matches)
            self.assertEqual([(r["key"], r["said_at"], r["detail"]["said"]) for r in rows], [(key, 174.48, "370통")])

    def test_quote_change_preserves_existing_rank_and_priority(self):
        samples = Path(__file__).resolve().parents[1] / "web" / "samples"
        project = {"proposal_text": PROPOSAL, "rfp_text": (samples / "hanbit_rfp.txt").read_text()}
        good = C.check_numbers([REDUCTION], PROPOSAL)["mismatches"][0]
        weak = dict(good, t=INCOMING["start"], sentence=INCOMING["text"], said="1200통", said_value=1200, overlap=2)
        def materials(matches):
            return Q.build(project, {"transcript": [INCOMING, REDUCTION], "crosscheck": {"mismatches": matches}})["qa_materials"]

        first, refreshed = materials([weak]), materials([weak, good])
        self.assertEqual([(r["key"], r["rank"], r["priority"], set(r)) for r in first],
                         [(r["key"], r["rank"], r["priority"], set(r)) for r in refreshed])
        self.assertEqual(next(r for r in refreshed if r["type"] == Q.T_NUM)["said_at"], REDUCTION["start"])


if __name__ == "__main__":
    unittest.main()
