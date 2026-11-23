package com.captainq.coach.attempt;

import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

/**
 * 제안 ↔ 엔진 발표 건 연결 (회의 안건 6 A).
 * 엔진 발표 건 = 제안의 "정답지"(꼭 전달할 메시지·슬라이드·스크립트·제한 시간). 엔진은 이걸 보고 내용 누락·슬라이드 번호·시간 초과를 판정하고,
 * 같은 발표 건의 지난 회차와도 비교한다.
 * 분석을 시작할 때 부름 → 제안을 만들 때가 아니라서, 예전에 만든 제안도 첫 분석 때 저절로 연결됨.
 * 엔진 호출은 트랜잭션 밖, 번호 저장만 AttemptService의 트랜잭션에서 (AttemptAnalysisService와 같은 구조라 @Transactional 없음)
 */
@Component
@RequiredArgsConstructor
public class EngineProjectLinker {

    private final ProposalRepository proposalRepository;
    private final AttemptService attemptService;
    private final EngineClient engineClient;

    // 제안의 엔진 발표 건 번호. 없으면 만들고, 있으면 제목·제한 시간을 제안과 맞춘 뒤 돌려줌
    public String ensureProject(Long proposalId) {
        Proposal proposal = proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        String linkedId = proposal.getEngineProjectId();

        if (linkedId == null) { // 처음 분석 → 새로 만들어 연결
            return createAndLink(proposalId, proposal, null);
        }
        if (engineClient.updateProject(linkedId, proposal.getTitle(), proposal.getPresentationMinutes())) {
            return linkedId; // 이미 연결됨 → 제목·제한 시간만 맞춤
        }
        return createAndLink(proposalId, proposal, linkedId); // 엔진에서 사라짐 → 새로 만들어 번호를 바꿈
    }

    // 엔진에 새로 만들고 제안에 저장한 뒤, 제안에 실제로 남은 번호를 돌려줌
    // staleId가 null이면 처음 연결(비어 있을 때만 저장), 아니면 사라진 번호를 새 번호로 바꿈
    // 남은 번호가 내가 만든 것과 다르면 다른 요청이 먼저 연결한 것 → 내가 만든 건 엔진에서 지움
    // 저장이 실패해도(그 사이 제안이 지워짐 = PROPOSAL_NOT_FOUND 등) 내가 만든 건 지우고 에러는 그대로 올림 → 엔진에 주인 없는 발표 건이 안 남음
    private String createAndLink(Long proposalId, Proposal proposal, String staleId) {
        String createdId = engineClient.createProject(proposal.getTitle(), proposal.getPresentationMinutes());
        String keptId;
        try {
            keptId = staleId == null
                    ? attemptService.saveEngineProjectId(proposalId, createdId)
                    : attemptService.replaceEngineProjectId(proposalId, staleId, createdId);
        } catch (RuntimeException e) {
            engineClient.deleteProject(createdId); // 엔진 오류는 deleteProject 안에서 로그만 남김 → 원래 에러를 가리지 않음
            throw e;
        }
        if (!createdId.equals(keptId)) {
            engineClient.deleteProject(createdId);
        }
        return keptId;
    }
}
