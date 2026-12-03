package com.captainq.coach.keymessage;

import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineMessage;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Optional;

/**
 * 꼭 전달할 메시지 ↔ 엔진 고정 ID ("M3" 꼴). ID는 엔진이 정함 (W-E1: 같은 글은 같은 ID, 새 글은 새 번호, 지운 번호는 다시 안 씀).
 * 우리 DB에는 ID를 두지 않고 엔진 발표 건에서 그때그때 읽음 → 엔진이 ID를 바꾸는 규칙과 따로 놀지 않음.
 * 스크립트 화면 키워드의 messageId(#330 사전 코칭)에 씀. 엔진을 못 부르면 ID 없이(null) — 화면은 사전 코칭만 안 보여 줌.
 * 엔진 호출이라 트랜잭션 밖에서 부름 (@Transactional 없음, EngineProjectLinker와 같은 구조)
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class EngineMessageIds {

    private final ProposalRepository proposalRepository;
    private final EngineClient engineClient;
    private final KeyMessageService keyMessageService;

    /**
     * 메시지 글마다 엔진 ID (같은 순서, 같은 개수). 엔진 발표 건에서 글이 똑같은 메시지의 ID를 씀.
     * 같은 글이 여럿이면 엔진 순서대로 하나씩. 엔진에 없는 글·엔진에 연결 안 된 제안·엔진 오류는 null
     */
    public List<String> idsFor(Long proposalId, List<String> texts) {
        List<String> ids = new ArrayList<>(Collections.nCopies(texts.size(), null));
        String engineProjectId = engineProjectId(proposalId);
        if (texts.isEmpty() || engineProjectId == null) {
            return ids;
        }
        List<EngineMessage> remaining;
        try {
            remaining = new ArrayList<>(engineClient.fetchProjectMessages(engineProjectId));
        } catch (BusinessException e) {
            log.warn("엔진 메시지 ID를 못 읽어 ID 없이 보여 줌: proposalId={} reason={}", proposalId, e.getErrorCode());
            return ids;
        }
        for (int i = 0; i < texts.size(); i++) {
            String text = texts.get(i);
            for (int j = 0; j < remaining.size(); j++) {
                if (remaining.get(j).text().equals(text)) {
                    ids.set(i, remaining.remove(j).id());
                    break;
                }
            }
        }
        return ids;
    }

    /**
     * 엔진 메시지 ID → 그 메시지 글 (사전 코칭 GET·PUT coaching-plan, C9). 엔진에 연결 안 된 제안·엔진에 없는 ID는 비어 있음.
     * 엔진 오류는 그대로 던짐 (ENGINE_UNAVAILABLE) — "없는 메시지(404)"로 답하면 화면이 메시지가 사라진 줄 앎
     */
    public Optional<String> textOf(Long proposalId, String messageId) {
        String engineProjectId = engineProjectId(proposalId);
        if (engineProjectId == null) {
            return Optional.empty();
        }
        return engineClient.fetchProjectMessages(engineProjectId).stream()
                .filter(message -> message.id().equals(messageId))
                .map(EngineMessage::text)
                .findFirst();
    }

    /**
     * 저장한 메시지 목록을 엔진 발표 건에 바로 보냄 → 첫 리허설 전에도 엔진 ID가 생김 (사전 코칭은 리허설 전에 씀).
     * 엔진에 아직 연결 안 된 제안은 안 보냄 (첫 분석·자동 추출 때 EngineProjectLinker가 발표 건을 만들고 보냄).
     * 실패해도 저장은 이미 끝났으니 에러를 내지 않음 — 다음 분석 때 EngineProjectLinker가 다시 보냄
     */
    public void push(Long proposalId) {
        String engineProjectId = engineProjectId(proposalId);
        if (engineProjectId == null) {
            return;
        }
        try {
            engineClient.updateProjectMessages(engineProjectId, keyMessageService.findForEngine(proposalId));
        } catch (BusinessException e) {
            log.warn("저장한 메시지를 엔진에 바로 보내지 못함 (다음 분석 때 다시): proposalId={} reason={}",
                    proposalId, e.getErrorCode());
        }
    }

    private String engineProjectId(Long proposalId) {
        return proposalRepository.findById(proposalId).map(Proposal::getEngineProjectId).orElse(null);
    }
}
