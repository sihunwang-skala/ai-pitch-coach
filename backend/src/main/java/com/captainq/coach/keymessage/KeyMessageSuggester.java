package com.captainq.coach.keymessage;

import com.captainq.coach.attempt.EngineProjectLinker;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.usage.DailyUsageLimiter;
import com.captainq.coach.global.usage.UsageFeature;
import com.captainq.coach.keymessage.dto.KeyMessageSuggestionResponse;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.time.LocalDate;
import java.util.List;

/**
 * 꼭 전달할 메시지 자동 추출 (POST /api/proposals/{proposalId}/key-messages/auto). 후보만 돌려주고 저장은 안 함.
 * 엔진 호출이라 트랜잭션 밖 (@Transactional 없음, EngineProjectLinker와 같은 구조) — 엔진이 AI로 뽑는 동안 DB 연결을 붙잡지 않게
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class KeyMessageSuggester {

    private final EngineProjectLinker engineProjectLinker;
    private final EngineClient engineClient;
    private final KeyMessageService keyMessageService;
    private final DailyUsageLimiter dailyUsageLimiter;
    private final ProposalRepository proposalRepository;

    public List<KeyMessageSuggestionResponse> suggest(Long proposalId) {
        // 없는 제안은 한도보다 먼저 404 (AI 코치와 같은 순서, #139 인서 님 3) — 한도가 차도 404가 나가고 거절 수에 안 셈
        if (!proposalRepository.existsById(proposalId)) {
            throw new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND);
        }
        // 하루 한도(팀 전체)를 엔진 부르기 전에 하나 잡음. 다 썼으면 429 KEY_MESSAGE_DAILY_LIMIT
        LocalDate usageDay = dailyUsageLimiter.use(UsageFeature.KEY_MESSAGE_AUTO);
        List<KeyMessageSuggestionResponse> suggestions;
        String engineProjectId;
        try {
            // 엔진은 자기 발표 건의 발표 자료·스크립트에서 뽑음 → 먼저 발표 건을 연결하고 최신 발표 자료를 보내 둠
            engineProjectId = engineProjectLinker.ensureProject(proposalId);
            suggestions = engineClient.suggestMessages(engineProjectId);
        } catch (RuntimeException e) {
            // 후보를 못 받음 → 잡아 둔 한 번을 돌려줌 (시간 초과는 엔진이 계속 뽑고 있어서 빼고)
            dailyUsageLimiter.refundIfNotRunning(UsageFeature.KEY_MESSAGE_AUTO, usageDay, e);
            throw e;
        }
        restoreSavedMessages(proposalId, engineProjectId);
        return suggestions;
    }

    // 엔진은 뽑은 후보를 자기 발표 건의 메시지로 저장해 버림. 그사이 돌고 있던 분석이 발표 건을 읽으면
    // 사용자가 고르지도 않은 후보로 판정함(엔진은 영상을 받은 뒤 발표 건을 읽음) → 바로 우리 저장 목록으로 되돌림
    // 되돌리기에 실패해도 후보는 돌려줌: 다음 분석을 시작할 때 EngineProjectLinker가 어차피 우리 목록으로 다시 덮음
    private void restoreSavedMessages(Long proposalId, String engineProjectId) {
        try {
            engineClient.updateProjectMessages(engineProjectId, keyMessageService.findForEngine(proposalId));
        } catch (BusinessException e) {
            log.warn("자동 추출 뒤 엔진 메시지를 되돌리지 못함: proposalId={} engineProjectId={}", proposalId, engineProjectId);
        }
    }
}
