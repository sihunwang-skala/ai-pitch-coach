package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.AttemptStatusResponse;

/**
 * 분석 시작 선점 결과 (AttemptService.claimAnalysis).
 * claimed = true: 이 요청이 선점함 → 엔진을 부름. token = 이 요청의 표시(풀기·저장할 때 같이 넘김)
 * claimed = false: 같은 회차를 다른 요청이 이미 시작함 → current를 그대로 돌려줌
 */
public record AnalysisClaim(boolean claimed, String token, AttemptStatusResponse current) {

    // 이름이 claimed()가 아닌 이유: record는 칸 claimed의 조회 메서드 claimed()를 자동으로 만들어서 같은 이름을 쓸 수 없음
    public static AnalysisClaim acquired(String token) {
        return new AnalysisClaim(true, token, null);
    }

    public static AnalysisClaim alreadyStarted(AttemptStatusResponse current) {
        return new AnalysisClaim(false, null, current);
    }
}
