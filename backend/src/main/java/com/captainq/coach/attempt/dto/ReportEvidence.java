package com.captainq.coach.attempt.dto;

import java.util.List;

/**
 * 리포트 "근거" 카드 셋 (피그마 v5 항목별 점수를 펼친 아래: 빠뜨린 메시지 · 숫자 대조 · 내 말버릇).
 * 엔진 report.json의 messages · crosscheck · habits에서 화면에 쓰는 칸만 옮김. 칸이 없는 리포트면 그 카드는 null
 * 말한 문장·인용이 들어 있어서 로그에 찍지 않음 (보안 가이드 7절)
 */
public record ReportEvidence(
        Messages messages,  // 꼭 전달할 메시지 판정. 메시지를 정하지 않고 분석했으면 null
        Numbers numbers,    // 말한 숫자 ↔ 제안서(없으면 발표 자료·스크립트)·RFP. 맞춰 볼 문서가 하나도 없었으면 null
        Habits habits       // 말버릇. 형식 1.2 이전 리포트면 null
) {

    // 메시지 판정 (report.json messages.checks[]). 빠뜨린 것과 전달한 것을 나눠 둠
    public record Messages(
            int total,
            List<MessageCheck> missed,     // pass가 true가 아닌 것 (false거나 없으면 누락, 회차 비교와 같은 규칙)
            List<MessageCheck> delivered   // pass가 true인 것, 말한 시각 순
    ) {}

    public record MessageCheck(
            String id,          // 예 "M1"
            String text,        // 메시지 문장 (사용자가 자료 올리기에서 적은 것)
            String quote,       // 말한 문장 인용. 빠뜨렸으면 null
            Double startSec,    // 말한 시각(초). 빠뜨렸거나 위치를 못 찾았으면 null
            String reason       // 전달: AI가 판단한 이유. 빠뜨림: 엔진이 뒤집은 이유(rejected)가 있으면 그것, 없으면 AI 이유. 없으면 null
    ) {}

    // 숫자 대조 (report.json crosscheck). 맞은 숫자는 개수만, 다른 숫자는 하나씩
    public record Numbers(
            int matched,
            List<NumberMismatch> mismatches   // 말한 시각 순
    ) {}

    public record NumberMismatch(
            String sentence,    // 숫자를 말한 문장 (예 "구축 기간은 6개월입니다")
            String said,        // 말한 숫자 조각 (예 "6개월")
            String kind,        // "틀림"(우리 문서와 다름) / "질문 나올 수 있음"(RFP와 다름)
            String source,      // 비교한 문서: "제안서" / "RFP" / "발표 자료·스크립트"(제안서 없이 분석해서 대신 쓴 경우, crosscheck.ours)
            String docFragment, // 문서 쪽 숫자 조각 (예 "7개월")
            String docSentence, // 문서 쪽 문장 — 엉뚱한 문장과 짝지었을 수 있어서 같이 보여 줌 (엔진 crosscheck 설명)
            Double startSec,
            NumberScreenEvidence screenEvidence // 영상 속 장표에서 같은 숫자를 확인했을 때만
    ) {}

    public record NumberScreenEvidence(int slide, String quote) {}

    // 말버릇 (report.json habits, 형식 1.2). 점수에는 안 들어감
    public record Habits(
            List<Opener> openers,   // 문장 시작 말 (예 "그래서"), 많이 쓴 것부터
            List<Phrase> phrases,   // 자주 쓴 말 (예 "말씀드리면"), 대본보다 더 쓴 횟수 순 (엔진 순서)
            List<Repeat> repeats,   // 같은 말 두 번 (예 "이 이"), 많이 나온 것부터
            Endings endings         // 말끝 비율
    ) {}

    public record Opener(String word, int count, int scriptCount) {}

    public record Phrase(String text, int count, int scriptCount, Double perMin) {}

    public record Repeat(String word, int count) {}

    // 말끝: 문장 수. 비율은 화면이 계산. hedgeCount = "~것 같습니다" 횟수, hedgeFlag = 대본보다 많아 알려 줄 만한지 (엔진 판단)
    public record Endings(int nida, int yo, int other, int hedgeCount, boolean hedgeFlag) {}
}
