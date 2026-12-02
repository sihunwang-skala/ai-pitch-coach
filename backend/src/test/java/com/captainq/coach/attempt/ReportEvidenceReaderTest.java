package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.ReportEvidence;
import com.captainq.coach.attempt.dto.ReportEvidence.NumberScreenEvidence;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.tuple;

// report.json → 근거 카드 셋 (빠뜨린 메시지 · 숫자 대조 · 내 말버릇)
class ReportEvidenceReaderTest {

    private static final JsonMapper JSON = JsonMapper.builder().build();

    private static ReportEvidence read(String reportJson) {
        JsonNode report = JSON.readTree(reportJson);
        return ReportEvidenceReader.read(report);
    }

    @Test
    void 메시지는_빠뜨린_것과_전달한_것으로_나누고_전달한_것은_말한_시각_순() {
        ReportEvidence evidence = read("""
                {"messages": {"checks": [
                  {"id": "M1", "text": "보안 인증 확보", "pass": false, "quote": "", "t": null, "reason": "말하지 않음"},
                  {"id": "M2", "text": "여섯 달 안에 전환", "pass": true, "quote": "여섯 달 안에 바꾸겠습니다", "t": 300.5},
                  {"id": "M3", "text": "내부 서버 처리", "pass": true, "quote": "전산실 내부 서버에서", "t": 120.0},
                  {"id": "M4", "text": "pass 칸 없음"}
                ]}}
                """);

        assertThat(evidence.messages().total()).isEqualTo(4);
        assertThat(evidence.messages().missed()).extracting("id", "quote", "startSec", "reason")
                .containsExactly(tuple("M1", null, null, "말하지 않음"), tuple("M4", null, null, null)); // pass가 없으면 누락
        assertThat(evidence.messages().delivered()).extracting("id", "startSec")
                .containsExactly(tuple("M3", 120.0), tuple("M2", 300.5));
    }

    @Test
    void 빠뜨린_메시지의_이유는_엔진이_뒤집은_이유를_먼저_씀() {
        ReportEvidence evidence = read("""
                {"messages": {"checks": [
                  {"id": "M1", "text": "정답률 90%에 못 미치면 확대하지 않음", "pass": false, "llm_pass": true,
                   "quote": "기대에 못 미치는 항목은 확대하지 않습니다", "t": 200.0,
                   "reason": "확대 기준을 말함", "rejected": "메시지의 숫자(90%)를 말하지 않음 — 일부만 전달"},
                  {"id": "M2", "text": "여섯 달 안에 전환", "pass": false, "reason": "말함", "rejected": "다수결 1/3"},
                  {"id": "M3", "text": "내부 서버 처리", "pass": false, "reason": "언급 없음", "rejected": ""},
                  {"id": "M4", "text": "상담 대기 줄이기", "pass": false, "reason": "말함", "rejected": "인용이 전사문에 없음"},
                  {"id": "M5", "text": "보안 점검 통과", "pass": false, "reason": "말함",
                   "rejected": "인용한 문장이 메시지와 낱말이 거의 겹치지 않음 (20%, 다른 내용일 수 있음)"},
                  {"id": "M6", "text": "운영비 절감", "pass": false, "reason": "말함", "rejected": "처음 보는 이유"}
                ]}}
                """);

        assertThat(evidence.messages().missed()).extracting("id", "quote", "reason")
                .containsExactly(tuple("M1", null, "메시지의 숫자(90%)를 말하지 않아서 일부만 전달했어요."),
                        tuple("M2", null, "AI 판단이 엇갈려서 말하지 않은 것으로 셌어요."),
                        tuple("M3", null, "언급 없음"),
                        tuple("M4", null, "AI가 말했다고 한 문장을 발표에서 찾지 못했어요."),
                        tuple("M5", null, "AI가 고른 문장이 메시지와 다른 내용으로 보여요."),
                        tuple("M6", null, "처음 보는 이유")); // 모르는 글은 그대로
    }

    @Test
    void 메시지를_정하지_않았으면_메시지_카드는_null() {
        assertThat(read("{\"messages\": null}").messages()).isNull();
        assertThat(read("{\"messages\": {\"checks\": []}}").messages()).isNull();
        assertThat(read("{}").messages()).isNull();
    }

    @Test
    void 숫자_대조는_다른_숫자만_시각_순으로_맞은_숫자는_개수만() {
        ReportEvidence evidence = read("""
                {"crosscheck": {"matched": 5, "docs": 30, "mismatches": [
                  {"t": 418.2, "said": "6개월", "sentence": "구축 기간은 6개월입니다", "kind": "틀림",
                   "source": "제안서", "doc": "구축 기간은 7개월로 한다", "doc_frag": "7개월"},
                  {"t": 250.0, "said": "120명", "sentence": "상담원 120명이 함께 씁니다", "kind": "질문 나올 수 있음",
                   "source": "RFP", "doc": "상담원 150명 규모", "doc_frag": "150명"}
                ]}}
                """);

        assertThat(evidence.numbers().matched()).isEqualTo(5);
        assertThat(evidence.numbers().mismatches()).extracting("said", "kind", "source", "docFragment", "startSec")
                .containsExactly(tuple("120명", "질문 나올 수 있음", "RFP", "150명", 250.0),
                        tuple("6개월", "틀림", "제안서", "7개월", 418.2));
        assertThat(evidence.numbers().mismatches()).allMatch(mismatch -> mismatch.screenEvidence() == null);
    }

    @Test
    void 같은_발화와_제안서_근거에만_화면을_붙이고_숫자를_말한_시각으로_이동한다() {
        ReportEvidence evidence = read("""
                {
                  "transcript": [
                    {"start": 0.95, "end": 5.0, "text": "하루 300통 줄어듭니다."},
                    {"start": 11.0, "end": 15.0, "text": "하루 300통 줄어듭니다."}
                  ],
                  "crosscheck": {"matched": 0, "mismatches": [
                    {"t": 0.95, "said": "300통", "sentence": "하루 300통 줄어듭니다.",
                     "kind": "틀림", "source": "제안서", "doc_frag": "370통", "doc": "전화\\u0001문의는 하루 370통 감소합니다."},
                    {"t": 0.95, "said": "300통", "sentence": "하루 300통 줄어듭니다.",
                     "kind": "질문 나올 수 있음", "source": "RFP", "doc_frag": "370통"},
                    {"t": 11.0, "said": "300통", "sentence": "하루 300통 줄어듭니다.",
                     "kind": "틀림", "source": "제안서", "doc_frag": "370통", "doc": "전화 문의는 하루 370통 감소합니다."}
                  ]},
                  "slide_number_checks": {"findings": [
                    {"slide": 6, "t": 4.03,
                     "speech": {"frag": "300통", "quote": "하루 300통 줄어듭니다."},
                     "proposal_ref": {"frag": "370통", "quote": "전화 문의는 하루 370통 감소합니다."},
                     "screen_ref": {"quote": "하루 370통 감소"}},
                    {"slide": 6, "t": 4.03,
                     "speech": {"frag": "300통", "quote": "하루 300통 줄어듭니다."},
                     "proposal_ref": {"frag": "370통", "quote": "챗봇은 하루 370통 처리합니다."},
                     "screen_ref": {"quote": "챗봇 하루 370통 처리"}},
                    {"slide": 7, "t": 13.0,
                     "speech": {"frag": "300통", "quote": "하루 300통 줄어듭니다."},
                     "proposal_ref": {"frag": "370통", "quote": "전화 문의는 하루 370통 감소합니다."}, "screen_ref": null}
                  ]}
                }
                """);

        assertThat(evidence.numbers().mismatches()).extracting("source", "startSec", "screenEvidence")
                .containsExactly(tuple("RFP", 0.95, null),
                        tuple("제안서", 4.03, new NumberScreenEvidence(6, "하루 370통 감소")),
                        tuple("제안서", 11.0, null));
    }

    @Test
    void 제안서_없이_분석했으면_우리_문서는_발표_자료와_스크립트로_보여_줌() {
        ReportEvidence evidence = read("""
                {"crosscheck": {"matched": 1, "ours": "발표 자료·스크립트", "mismatches": [
                  {"t": 10.0, "said": "6개월", "kind": "틀림", "source": "제안서", "doc_frag": "7개월"},
                  {"t": 20.0, "said": "120명", "kind": "질문 나올 수 있음", "source": "RFP", "doc_frag": "150명"}
                ]}}
                """);

        assertThat(evidence.numbers().mismatches()).extracting("source")
                .containsExactly("발표 자료·스크립트", "RFP"); // RFP 쪽은 그대로
    }

    @Test
    void 문서_없이_분석했으면_숫자_대조_카드는_null() {
        assertThat(read("{\"crosscheck\": null}").numbers()).isNull();
    }

    @Test
    void 말버릇_시작말은_많이_쓴_것부터_어구는_엔진_순서에_띄어쓰기를_빼고_같은_말_두_번은_말끼리_셈() {
        ReportEvidence evidence = read("""
                {"habits": {
                  "openers": [{"word": "이제", "count": 4, "script_count": 0}, {"word": "그래서", "count": 18, "script_count": 2}],
                  "phrases": [{"text": "말씀 드리 면", "count": 5, "script_count": 1, "per_min": 0.8},
                              {"text": "고객 센터", "count": 9, "script_count": 8, "per_min": 1.4}],
                  "repeats": [{"word": "이", "t": 10.0}, {"word": "저", "t": 20.0}, {"word": "이", "t": 30.0}],
                  "endings": {"nida": 29, "yo": 17, "other": 4, "hedge": {"count": 6, "script_count": 1, "flag": true}}
                }}
                """);

        ReportEvidence.Habits habits = evidence.habits();
        assertThat(habits.openers()).extracting("word", "count", "scriptCount")
                .containsExactly(tuple("그래서", 18, 2), tuple("이제", 4, 0));
        assertThat(habits.phrases()).extracting("text", "perMin") // 엔진 순서 그대로 (대본보다 더 쓴 횟수 순)
                .containsExactly(tuple("말씀드리면", 0.8), tuple("고객센터", 1.4));
        assertThat(habits.repeats()).extracting("word", "count").containsExactly(tuple("이", 2), tuple("저", 1));
        assertThat(habits.endings()).extracting("nida", "yo", "other", "hedgeCount", "hedgeFlag")
                .containsExactly(29, 17, 4, 6, true);
    }

    @Test
    void 말버릇이_없는_옛_리포트는_null이고_문장이_없으면_말끝은_null() {
        assertThat(read("{}").habits()).isNull();
        ReportEvidence noSentences = read("""
                {"habits": {"openers": [], "endings": {}, "phrases": [], "repeats": []}}
                """);
        assertThat(noSentences.habits().openers()).isEmpty();
        assertThat(noSentences.habits().endings()).isNull();
    }
}
