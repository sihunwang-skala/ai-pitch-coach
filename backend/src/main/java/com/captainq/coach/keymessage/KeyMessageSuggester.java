package com.captainq.coach.keymessage;

import com.captainq.coach.attempt.EngineProjectLinker;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.keymessage.dto.KeyMessageSuggestionResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * 꼭 전달할 메시지 자동 추출 (POST /api/proposals/{proposalId}/key-messages/auto). 후보만 돌려주고 저장은 안 함.
 * 엔진 호출이라 트랜잭션 밖 (@Transactional 없음, EngineProjectLinker와 같은 구조) — 엔진이 AI로 뽑는 동안 DB 연결을 붙잡지 않게
 */
@Component
@RequiredArgsConstructor
public class KeyMessageSuggester {

    private final EngineProjectLinker engineProjectLinker;
    private final EngineClient engineClient;

    public List<KeyMessageSuggestionResponse> suggest(Long proposalId) {
        // 엔진은 자기 발표 건의 발표 자료·스크립트에서 뽑음 → 먼저 발표 건을 연결하고 최신 발표 자료를 보내 둠
        // (없는 제안이면 여기서 PROPOSAL_NOT_FOUND)
        String engineProjectId = engineProjectLinker.ensureProject(proposalId);
        // 엔진은 뽑은 메시지를 자기 발표 건에도 저장해 버리지만, 분석을 시작할 때 우리 저장 목록으로 다시 덮으니 괜찮음
        return engineClient.suggestMessages(engineProjectId);
    }
}
