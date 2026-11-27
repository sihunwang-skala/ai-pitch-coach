package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.ReportEvidence;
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
    }

    @Test
    void 문서_없이_분석했으면_숫자_대조_카드는_null() {
        assertThat(read("{\"crosscheck\": null}").numbers()).isNull();
    }

    @Test
    void 말버릇은_많이_쓴_것부터_어구는_띄어쓰기를_빼고_같은_말_두_번은_말끼리_셈() {
        ReportEvidence evidence = read("""
                {"habits": {
                  "openers": [{"word": "이제", "count": 4, "script_count": 0}, {"word": "그래서", "count": 18, "script_count": 2}],
                  "phrases": [{"text": "말씀 드리 면", "count": 5, "script_count": 1, "per_min": 0.8}],
                  "repeats": [{"word": "이", "t": 10.0}, {"word": "저", "t": 20.0}, {"word": "이", "t": 30.0}],
                  "endings": {"nida": 29, "yo": 17, "other": 4, "hedge": {"count": 6, "script_count": 1, "flag": true}}
                }}
                """);

        ReportEvidence.Habits habits = evidence.habits();
        assertThat(habits.openers()).extracting("word", "count", "scriptCount")
                .containsExactly(tuple("그래서", 18, 2), tuple("이제", 4, 0));
        assertThat(habits.phrases()).extracting("text", "perMin").containsExactly(tuple("말씀드리면", 0.8));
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
