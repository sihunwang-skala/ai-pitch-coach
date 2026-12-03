package com.captainq.coach.practice;

import com.captainq.coach.practice.dto.PracticeView;

/**
 * 분석 접수 결과. started면 이 요청이 토큰을 받아 엔진을 부름. 아니면 view를 그대로 돌려줌
 * (DONE·FAILED는 200, 같은 연습이 분석 중이면 202). audioKey는 엔진에 보낼 고정한 녹음 키
 */
record PracticeClaim(boolean started, PracticeView view, String token, Long practiceId, String engineReportId,
                     String audioKey, String messageId, String line) {

    static PracticeClaim answered(PracticeView view) {
        return new PracticeClaim(false, view, null, null, null, null, null, null);
    }

    static PracticeClaim started(String token, Practice practice, String engineReportId) {
        return new PracticeClaim(true, null, token, practice.getId(), engineReportId, practice.getAnalyzedKey(),
                practice.getMessageId(), practice.getLine());
    }
}
