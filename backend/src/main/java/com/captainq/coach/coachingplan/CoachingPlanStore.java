package com.captainq.coach.coachingplan;

import com.captainq.coach.coachingplan.dto.CoachingPlanUpdateRequest;
import com.captainq.coach.coachingplan.dto.CoachingPlanView;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.json.JsonMapper;

import java.util.List;
import java.util.Objects;
import java.util.Optional;

/**
 * 사전 코칭의 DB 일 (트랜잭션). 엔진 호출은 CoachingPlanService가 트랜잭션 밖에서 하고 여기는 저장·선택만 (AttemptService와 같은 구조)
 */
@Component
@RequiredArgsConstructor
public class CoachingPlanStore {

    private static final TypeReference<List<CoachingCandidate>> CANDIDATES = new TypeReference<>() {};

    private final MessageCoachingPlanRepository planRepository;
    private final ProposalRepository proposalRepository;
    private final JsonMapper jsonMapper;
    private final CoachingContextReader contextReader;

    @Transactional(readOnly = true)
    public Optional<CoachingPlanView> find(Long proposalId, String messageId) {
        return planRepository.findByProposalIdAndMessageId(proposalId, messageId).map(this::view);
    }

    @Transactional(readOnly = true)
    public Optional<MessageCoachingPlan> findCurrent(Long proposalId, String messageId, String revision) {
        return planRepository.findByProposalIdAndMessageId(proposalId, messageId)
                .filter(plan -> plan.getRevision().equals(revision));
    }

    /**
     * 새 판본의 후보를 저장. 줄이 있으면 바꾸고(고른 것은 지움), 없으면 만듦 — 제안·메시지마다 한 줄 (UNIQUE).
     * 같은 판본이어도 저장된 후보가 비었으면 바꿈 (엔진에 다시 물어 받은 것, 빈 후보라 고른 것도 없음).
     * 동시에 처음 저장하면 한쪽이 UNIQUE에 걸려 DataIntegrityViolationException → CoachingPlanService가 먼저 저장된 줄을 다시 읽음
     */
    @Transactional
    public CoachingPlanView save(Long proposalId, String messageId, CoachingContext context, String sourceQuote,
                                 String scriptQuote, List<CoachingCandidate> candidates) {
        requireCurrent(proposalId, messageId, context);
        String candidatesJson = jsonMapper.writeValueAsString(candidates);
        Optional<MessageCoachingPlan> existing = planRepository.findForUpdate(proposalId, messageId);
        if (existing.isPresent()) {
            MessageCoachingPlan plan = existing.get();
            // 같은 판본에 후보가 있으면 그사이 다른 요청이 먼저 저장한 것 → 그대로
            if (!plan.getRevision().equals(context.revision()) || candidates(plan).isEmpty()) {
                plan.refresh(context, sourceQuote, scriptQuote, candidatesJson);
            } else if (plan.getCandidateVersion() < MessageCoachingPlan.CURRENT_CANDIDATE_VERSION) {
                // 줄 잠금을 얻은 뒤 현재 선택을 보존한다. 사용자가 조회 중에 바꾼 선택도 포함한다.
                Optional<CoachingCandidate> chosen = selectedCandidate(plan);
                if (chosen.isEmpty()) {
                    plan.refresh(context, sourceQuote, scriptQuote, candidatesJson);
                } else if (Objects.equals(plan.getSourceQuote(), sourceQuote) && candidates.stream()
                        .anyMatch(c -> c.kind() == chosen.get().kind() && c.anchorText().equals(chosen.get().anchorText()))) {
                    // 안내 문구만 달라졌으면 원래 선택을 그대로 유지하면서 다른 종류의 새 후보를 제공한다.
                    candidatesJson = jsonMapper.writeValueAsString(candidates.stream()
                            .map(c -> c.kind() == chosen.get().kind() ? chosen.get() : c).toList());
                    plan.refresh(context, sourceQuote, scriptQuote, candidatesJson);
                    plan.select(chosen.get().kind());
                } else {
                    plan.markCandidatesChecked();
                }
            }
            return view(plan);
        }
        return view(planRepository.save(MessageCoachingPlan.suggested(proposalRepository.getReferenceById(proposalId),
                messageId, context, sourceQuote, scriptQuote, candidatesJson)));
    }

    /**
     * 선택 저장. 고를 때 본 판본(request.revision)·저장된 판본·지금 판본(currentRevision)이 모두 같아야 함 — 아니면 409 (C9).
     * 그 판본이 준 후보 종류만 고를 수 있음 (아니면 400). 같은 줄을 고쳐서 여러 번 저장해도 목표가 하나
     */
    @Transactional
    public CoachingPlanView select(Long proposalId, String messageId, CoachingContext context,
                                   CoachingPlanUpdateRequest request) {
        requireCurrent(proposalId, messageId, context);
        MessageCoachingPlan plan = planRepository.findForUpdate(proposalId, messageId)
                .filter(found -> found.getRevision().equals(request.revision())
                        && found.getRevision().equals(context.revision()))
                .orElseThrow(() -> new BusinessException(ErrorCode.COACHING_PLAN_STALE));
        if (request.kind() != null && candidates(plan).stream().noneMatch(each -> each.kind() == request.kind())) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        plan.select(request.kind());
        return view(plan);
    }

    private void requireCurrent(Long proposalId, String messageId, CoachingContext expected) {
        proposalRepository.findByIdForUpdate(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        contextReader.read(proposalId, messageId, expected.messageText())
                .filter(current -> current.revision().equals(expected.revision()))
                .orElseThrow(() -> new BusinessException(ErrorCode.COACHING_PLAN_STALE));
    }

    // 회차 스냅샷용 — 고른 종류의 후보 (없으면 비어 있음: 판본이 바뀌어 후보에서 빠진 경우)
    Optional<CoachingCandidate> selectedCandidate(MessageCoachingPlan plan) {
        return candidates(plan).stream().filter(each -> each.kind() == plan.getSelectedKind()).findFirst();
    }

    CoachingPlanView view(MessageCoachingPlan plan) {
        List<CoachingCandidate> candidates = candidates(plan);
        CoachingCandidate selected = plan.getSelectedKind() == null ? null : candidates.stream()
                .filter(each -> each.kind() == plan.getSelectedKind()).findFirst().orElse(null);
        return new CoachingPlanView(plan.getRevision(), plan.getSlideNo(), plan.getSourceQuote(), plan.getScriptQuote(),
                candidates, selected);
    }

    private List<CoachingCandidate> candidates(MessageCoachingPlan plan) {
        return jsonMapper.readValue(plan.getCandidatesJson(), CANDIDATES);
    }
}
