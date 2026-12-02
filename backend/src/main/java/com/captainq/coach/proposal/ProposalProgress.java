package com.captainq.coach.proposal;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.ReportAssembler;

/**
 * 내 제안 카드의 준비 단계와 최근 발표 점수. 단계 규칙은 제안 홈(frontend homeRules.homeSteps)과 같음:
 * 꼭 해야 하는 단계(① 자료 올리기 · ③ 발표 리허설) 중 아직 안 한 첫 단계, 둘 다 했으면 ④ 질의응답 연습.
 * ② 발표 스크립트는 선택이라 지금 단계가 되지 않음 (전에는 currentStep이 만들 때의 1에서 바뀌지 않았음)
 *
 * @param currentStep 1 자료 올리기 · 3 발표 리허설 · 4 질의응답 연습
 * @param latestScore 가장 최근 분석이 끝난 회차의 발표 점수(100점, 발표 리포트와 같은 식). 리허설 전이면 null
 */
public record ProposalProgress(int currentStep, Integer latestScore) {

    static final int STEP_DOCUMENTS = 1;
    static final int STEP_REHEARSAL = 3;
    static final int STEP_QA = 4;

    /**
     * @param slidesUploaded 발표 자료를 올렸는지 (제안 홈의 slidesUploaded와 같음)
     * @param latestDone     가장 최근 분석이 끝난 회차. 없으면 null
     */
    public static ProposalProgress of(boolean slidesUploaded, Attempt latestDone) {
        int step = !slidesUploaded ? STEP_DOCUMENTS : latestDone == null ? STEP_REHEARSAL : STEP_QA;
        Integer score = latestDone == null ? null : ReportAssembler.toHundred(latestDone.getTotalScore());
        return new ProposalProgress(step, score);
    }
}
