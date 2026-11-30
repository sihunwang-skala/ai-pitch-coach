package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.AttemptStatusResponse;

/**
 * 분석 시작 선점 결과 (AttemptService.claimAnalysis).
 * claimed = true: 이 요청이 선점함 → 엔진을 부름 / false: 같은 회차를 다른 요청이 이미 시작함 → current를 그대로 돌려줌
 */
public record AnalysisClaim(boolean claimed, AttemptStatusResponse current) {

    public static AnalysisClaim claimed() {
        return new AnalysisClaim(true, null);
    }

    public static AnalysisClaim alreadyStarted(AttemptStatusResponse current) {
        return new AnalysisClaim(false, current);
    }
}
