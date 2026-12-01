package com.captainq.coach.coach;

import com.captainq.coach.attempt.AttemptService;
import com.captainq.coach.coach.dto.CoachAnswerResponse;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.global.usage.DailyUsageLimiter;
import com.captainq.coach.global.usage.UsageFeature;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;

import java.time.LocalDate;

/**
 * AI 코치 대화창 — 리포트 하나를 근거로 질문 하나에 답 하나 (엔진 #125). 대화는 저장하지 않음.
 * 엔진 호출(LLM, 보통 2~3초)이라 트랜잭션 밖 (컨벤션 6절): 회차 확인만 AttemptService의 짧은 읽기로
 */
@Service
@RequiredArgsConstructor
public class CoachService {

    private final AttemptService attemptService;
    private final EngineClient engineClient;
    private final DailyUsageLimiter dailyUsageLimiter;

    public CoachAnswerResponse ask(Long proposalId, Long attemptId, String question) {
        // 리포트 화면과 같은 규칙: 분석 중이면 REPORT_NOT_READY, 실패면 ATTEMPT_ANALYSIS_FAILED
        // 회차부터 확인 → 물을 수 없는 질문은 한도에서 세지 않음
        String engineReportId = attemptService.getReportEngineId(proposalId, attemptId);
        // 하루 한도(팀 전체)를 엔진 부르기 전에 하나 잡음. 다 썼으면 429 COACH_DAILY_LIMIT
        LocalDate usageDay = dailyUsageLimiter.use(UsageFeature.COACH);
        try {
            return CoachAnswerResponse.from(engineClient.askCoach(engineReportId, question.strip()));
        } catch (RuntimeException e) {
            // 답을 못 받음 → 잡아 둔 한 번을 돌려줌 (시간 초과는 엔진이 계속 답을 만들고 있어서 빼고)
            dailyUsageLimiter.refundIfNotRunning(UsageFeature.COACH, usageDay, e);
            throw e;
        }
    }
}
