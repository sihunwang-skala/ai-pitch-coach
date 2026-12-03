package com.captainq.coach.qa;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.qa.dto.QaQuestionResponse;
import com.captainq.coach.qa.dto.QaQuestionsUpdateRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.ArrayList;
import java.util.List;

// 질의응답 연습 · 내가 추가한 질문 (GET·PUT /api/proposals/{proposalId}/qa-questions)
@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class QaQuestionService {

    private final QaQuestionRepository qaQuestionRepository;
    private final ProposalRepository proposalRepository;

    public List<QaQuestionResponse> getQuestions(Long proposalId) {
        if (!proposalRepository.existsById(proposalId)) {
            throw new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND);
        }
        return qaQuestionRepository.findAllByProposalIdOrderByOrderNoAsc(proposalId).stream()
                .map(QaQuestionResponse::from)
                .toList();
    }

    // 목록 전체를 보낸 목록으로 바꾸고, 바뀐 목록을 돌려줌. 글이 비었거나 너무 긴 것·20개 초과는 요청 DTO 검사에서 이미 400
    @Transactional
    public List<QaQuestionResponse> updateQuestions(Long proposalId, QaQuestionsUpdateRequest request) {
        // 제안을 잠그고 읽음 — 질문을 빠르게 두 번 저장해서 두 요청이 동시에 "지우고 넣기"를 하면 질문이 두 벌 남을 수 있음 → 한쪽씩 차례로
        Proposal proposal = proposalRepository.findByIdForUpdate(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        // 저장할 때마다 모든 행에 새 ID가 생긴다. 방금 읽은 순서와 ID가 바뀌면 해당 편집은 오래된 판이다.
        List<Long> currentIds = qaQuestionRepository.findAllByProposalIdOrderByOrderNoAsc(proposalId)
                .stream().map(QaQuestion::getId).toList();
        if (!currentIds.equals(request.expectedIds())) {
            throw new BusinessException(ErrorCode.QA_QUESTIONS_CHANGED);
        }
        qaQuestionRepository.deleteAllByProposalId(proposalId);

        // 보낸 순서대로 새 질문을 만들어 한 목록에 모은 뒤 한 번에 저장 (순서 번호가 필요해서 인덱스 for)
        List<QaQuestionsUpdateRequest.Item> items = request.questions();
        List<QaQuestion> questions = new ArrayList<>();
        for (int i = 0; i < items.size(); i++) {
            questions.add(QaQuestion.added(proposal, i, items.get(i).text().strip()));
        }
        List<QaQuestion> saved = qaQuestionRepository.saveAll(questions); // 저장된 목록 (DB가 id를 채워 줌)

        return saved.stream()
                .map(QaQuestionResponse::from)
                .toList();
    }
}
