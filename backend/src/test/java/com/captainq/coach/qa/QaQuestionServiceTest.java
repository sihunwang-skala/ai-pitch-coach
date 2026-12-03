package com.captainq.coach.qa;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.qa.dto.QaQuestionResponse;
import com.captainq.coach.qa.dto.QaQuestionsUpdateRequest;
import com.captainq.coach.qa.dto.QaQuestionsUpdateRequest.Item;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.mockito.InOrder;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.tuple;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 질의응답 연습 · 내가 추가한 질문 — updateQuestions의 TODO가 명세
class QaQuestionServiceTest {

    private final QaQuestionRepository qaQuestionRepository = mock(QaQuestionRepository.class);
    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final QaQuestionService service = new QaQuestionService(qaQuestionRepository, proposalRepository);

    private final Proposal proposal = mock(Proposal.class);

    @BeforeEach
    void setUp() {
        // saveAll은 받은 목록을 그대로 돌려주게 (진짜 DB라면 id가 채워져서 돌아옴)
        when(qaQuestionRepository.saveAll(anyList())).thenAnswer(invocation -> invocation.getArgument(0));
    }

    @Test
    void 목록_전체를_지우고_보낸_순서대로_앞뒤_공백을_빼서_저장함() {
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        QaQuestionsUpdateRequest request = new QaQuestionsUpdateRequest(List.of(), List.of(
                new Item("  전담 PM의 유사 사업 경험은 몇 건인가요?  "),
                new Item("보안 인증은 언제 받나요?")));

        List<QaQuestionResponse> result = service.updateQuestions(7L, request);

        // 지우기가 저장보다 먼저
        InOrder order = inOrder(qaQuestionRepository);
        order.verify(qaQuestionRepository).deleteAllByProposalId(7L);
        @SuppressWarnings("unchecked")
        ArgumentCaptor<List<QaQuestion>> saved = ArgumentCaptor.forClass(List.class);
        order.verify(qaQuestionRepository).saveAll(saved.capture());

        assertThat(saved.getValue())
                .extracting(QaQuestion::getProposal, QaQuestion::getOrderNo, QaQuestion::getText)
                .containsExactly(
                        tuple(proposal, 0, "전담 PM의 유사 사업 경험은 몇 건인가요?"),
                        tuple(proposal, 1, "보안 인증은 언제 받나요?"));
        assertThat(result).extracting(QaQuestionResponse::text)
                .containsExactly("전담 PM의 유사 사업 경험은 몇 건인가요?", "보안 인증은 언제 받나요?");
    }

    @Test
    void staleSnapshotDoesNotReplaceAnotherEditorsQuestions() {
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        QaQuestion stored = mock(QaQuestion.class);
        when(stored.getId()).thenReturn(18L);
        when(qaQuestionRepository.findAllByProposalIdOrderByOrderNoAsc(7L)).thenReturn(List.of(stored));

        var stale = new QaQuestionsUpdateRequest(List.of(17L), List.of(new Item("늦은 저장")));
        assertThatThrownBy(() -> service.updateQuestions(7L, stale))
                .isInstanceOf(BusinessException.class).extracting("errorCode")
                .isEqualTo(ErrorCode.QA_QUESTIONS_CHANGED);
        verify(qaQuestionRepository, never()).deleteAllByProposalId(anyLong());
        verify(qaQuestionRepository, never()).saveAll(anyList());
    }

    @Test
    void 빈_목록을_보내면_모두_지우고_빈_목록을_돌려줌() {
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));

        List<QaQuestionResponse> result = service.updateQuestions(7L, new QaQuestionsUpdateRequest(List.of(), List.of()));

        verify(qaQuestionRepository).deleteAllByProposalId(7L);
        assertThat(result).isEmpty();
    }

    @Test
    void 바꿀_때_없는_제안이면_PROPOSAL_NOT_FOUND이고_아무것도_지우지_않음() {
        when(proposalRepository.findByIdForUpdate(9L)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.updateQuestions(9L, new QaQuestionsUpdateRequest(List.of(), List.of())))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);
        verify(qaQuestionRepository, never()).deleteAllByProposalId(anyLong());
    }

    @Test
    void 조회할_때_없는_제안이면_PROPOSAL_NOT_FOUND() {
        when(proposalRepository.existsById(9L)).thenReturn(false);

        assertThatThrownBy(() -> service.getQuestions(9L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);
    }
}
