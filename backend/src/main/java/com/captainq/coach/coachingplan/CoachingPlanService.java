package com.captainq.coach.coachingplan;

import com.captainq.coach.coachingplan.dto.CoachingPlanUpdateRequest;
import com.captainq.coach.coachingplan.dto.CoachingPlanView;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineCoachingPlanRequest;
import com.captainq.coach.engine.dto.EngineCoachingPlanSuggestion;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.EngineMessageIds;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.EnumSet;
import java.util.List;
import java.util.Optional;
import java.util.Set;

/**
 * 문장별 사전 코칭 조회·선택 (W3 C9, W-B8). 리허설 전에 대본 화면에서 메시지마다 잴 수 있는 행동 하나를 고름.
 * 후보는 엔진이 그 메시지·장 대본·장표 글로 만들고(POST /api/projects/{pid}/coaching-plan/suggest), 판본(revision)마다 한 번만 받아 저장.
 * 엔진 호출은 트랜잭션 밖, 저장은 CoachingPlanStore (EngineProjectLinker·AttemptService와 같은 나눔). 제안 소유는 ProposalAccessInterceptor가 확인
 */
@Service
@RequiredArgsConstructor
public class CoachingPlanService {

    private final EngineMessageIds engineMessageIds;
    private final CoachingContextReader contextReader;
    private final EngineClient engineClient;
    private final ProposalRepository proposalRepository;
    private final CoachingPlanStore store;

    /**
     * 지금 판본의 후보와 고른 것. 같은 판본을 저장해 뒀으면 그대로(엔진을 다시 안 부름), 판본이 바뀌었으면 후보를 새로 받고 고른 것을 지움.
     * 장을 못 찾은 메시지는 근거가 없어 후보 [] (엔진을 안 부름). 엔진에 후보 주소가 아직 없으면(W-E8 전) 후보 []를 저장하지 않고 돌려줌
     */
    public CoachingPlanView get(Long proposalId, String messageId) {
        CoachingContext context = context(proposalId, messageId);
        Optional<CoachingPlanView> current = store.findCurrent(proposalId, messageId, context.revision());
        if (current.isPresent()) {
            return current.get();
        }
        if (context.slideNo() == null) {
            return save(proposalId, messageId, context, null, null, List.of());
        }
        Optional<EngineCoachingPlanSuggestion> suggestion = engineClient.suggestCoachingPlan(engineProjectId(proposalId),
                new EngineCoachingPlanRequest(messageId, context.messageText(), context.slideNo(), context.revision(),
                        context.scriptText(), context.sourceText()));
        if (suggestion.isEmpty()) {
            return new CoachingPlanView(context.revision(), context.slideNo(), null, null, List.of(), null);
        }
        return save(proposalId, messageId, context, suggestion.get().sourceQuote(), suggestion.get().scriptQuote(),
                usable(suggestion.get(), context.scriptText()));
    }

    // 선택 저장 (kind null = 해제). 지금 판본을 다시 계산해 고를 때 본 판본과 비교 — 자료·대본이 바뀌었으면 409
    public CoachingPlanView update(Long proposalId, String messageId, CoachingPlanUpdateRequest request) {
        CoachingContext context = context(proposalId, messageId);
        return store.select(proposalId, messageId, context.revision(), request);
    }

    // 이 제안의 지금 메시지인지 확인하고 판본 재료를 읽음. 엔진에 없는 ID·지운 메시지는 404
    private CoachingContext context(Long proposalId, String messageId) {
        String text = engineMessageIds.textOf(proposalId, messageId)
                .orElseThrow(() -> new BusinessException(ErrorCode.COACHING_MESSAGE_NOT_FOUND));
        return contextReader.read(proposalId, messageId, text)
                .orElseThrow(() -> new BusinessException(ErrorCode.COACHING_MESSAGE_NOT_FOUND));
    }

    private CoachingPlanView save(Long proposalId, String messageId, CoachingContext context, String sourceQuote,
                                  String scriptQuote, List<CoachingCandidate> candidates) {
        try {
            return store.save(proposalId, messageId, context, sourceQuote, scriptQuote, candidates);
        } catch (DataIntegrityViolationException e) { // 동시에 처음 저장 → 먼저 저장된 줄
            return store.find(proposalId, messageId).orElseThrow(() -> e);
        }
    }

    /**
     * 화면에 보일 후보만: 아는 종류이고, 지시가 있고, 붙일 대사가 그 장 대본에서 다시 찾아지는 것 (띄어쓰기 무시, C9).
     * 종류마다 하나 (선택은 종류로 저장해서)
     */
    private List<CoachingCandidate> usable(EngineCoachingPlanSuggestion suggestion, String scriptText) {
        List<CoachingCandidate> usable = new ArrayList<>();
        Set<CoachingPlanKind> seen = EnumSet.noneOf(CoachingPlanKind.class);
        String script = CoachingContextReader.compact(scriptText);
        for (EngineCoachingPlanSuggestion.Candidate candidate : Optional.ofNullable(suggestion.candidates()).orElse(List.of())) {
            CoachingPlanKind kind = kindOf(candidate.kind());
            String anchor = CoachingContextReader.compact(candidate.anchorText());
            if (kind == null || candidate.instruction() == null || candidate.instruction().isBlank()
                    || anchor.isEmpty() || !script.contains(anchor) || !seen.add(kind)) {
                continue;
            }
            usable.add(new CoachingCandidate(kind, candidate.instruction().strip(), candidate.anchorText().strip()));
        }
        return usable;
    }

    private static CoachingPlanKind kindOf(String kind) {
        try {
            return kind == null ? null : CoachingPlanKind.valueOf(kind);
        } catch (IllegalArgumentException e) {
            return null;
        }
    }

    private String engineProjectId(Long proposalId) {
        return proposalRepository.findById(proposalId).map(Proposal::getEngineProjectId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
    }
}
