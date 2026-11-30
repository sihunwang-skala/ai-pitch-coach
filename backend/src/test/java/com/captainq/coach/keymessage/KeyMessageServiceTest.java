package com.captainq.coach.keymessage;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.dto.KeyMessageResponse;
import com.captainq.coach.keymessage.dto.KeyMessagesUpdateRequest;
import com.captainq.coach.keymessage.dto.KeyMessagesUpdateRequest.Item;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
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

// 꼭 전달할 메시지 목록 조회·저장 (GET·PUT)
class KeyMessageServiceTest {

    private final KeyMessageRepository keyMessageRepository = mock(KeyMessageRepository.class);
    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final KeyMessageService service = new KeyMessageService(keyMessageRepository, proposalRepository);

    private final Proposal proposal = mock(Proposal.class);

    @BeforeEach
    void setUp() {
        // saveAll은 받은 목록을 그대로 돌려주게 (진짜 DB라면 id가 채워져서 돌아옴)
        when(keyMessageRepository.saveAll(anyList())).thenAnswer(invocation -> invocation.getArgument(0));
    }

    @Test
    void 목록_전체를_지우고_보낸_순서대로_글과_근거의_앞뒤_공백을_빼서_저장함() {
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        KeyMessagesUpdateRequest request = new KeyMessagesUpdateRequest(List.of(
                new Item("  보안 인증(ISMS-P) 확보  ", KeyMessageSource.USER, null, null),
                new Item("6개월 안에 전환", KeyMessageSource.AUTO, "  3장 일정표의 핵심  ", 3)));

        List<KeyMessageResponse> result = service.updateMessages(7L, request);

        // 지우기가 저장보다 먼저
        InOrder order = inOrder(keyMessageRepository);
        order.verify(keyMessageRepository).deleteAllByProposalId(7L);
        @SuppressWarnings("unchecked")
        ArgumentCaptor<List<KeyMessage>> saved = ArgumentCaptor.forClass(List.class);
        order.verify(keyMessageRepository).saveAll(saved.capture());

        assertThat(saved.getValue())
                .extracting(KeyMessage::getProposal, KeyMessage::getOrderNo, KeyMessage::getText,
                        KeyMessage::getSource, KeyMessage::getWhy, KeyMessage::getSlide)
                .containsExactly(
                        tuple(proposal, 0, "보안 인증(ISMS-P) 확보", KeyMessageSource.USER, null, null),
                        tuple(proposal, 1, "6개월 안에 전환", KeyMessageSource.AUTO, "3장 일정표의 핵심", 3));
        assertThat(result).extracting(KeyMessageResponse::text, KeyMessageResponse::source)
                .containsExactly(tuple("보안 인증(ISMS-P) 확보", KeyMessageSource.USER),
                        tuple("6개월 안에 전환", KeyMessageSource.AUTO));
    }

    @Test
    void 근거가_공백뿐이면_null로_저장함() { // 화면이 "근거 없음"을 null 하나로만 보게
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));

        service.updateMessages(7L, new KeyMessagesUpdateRequest(List.of(
                new Item("보안 인증 확보", KeyMessageSource.AUTO, "   ", null))));

        @SuppressWarnings("unchecked")
        ArgumentCaptor<List<KeyMessage>> saved = ArgumentCaptor.forClass(List.class);
        verify(keyMessageRepository).saveAll(saved.capture());
        assertThat(saved.getValue()).extracting(KeyMessage::getWhy).containsExactly((String) null);
    }

    @Test
    void 빈_목록을_보내면_모두_지우고_빈_목록을_돌려줌() {
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));

        List<KeyMessageResponse> result = service.updateMessages(7L, new KeyMessagesUpdateRequest(List.of()));

        verify(keyMessageRepository).deleteAllByProposalId(7L);
        assertThat(result).isEmpty();
    }

    @Test
    void 바꿀_때_없는_제안이면_PROPOSAL_NOT_FOUND이고_아무것도_지우지_않음() {
        when(proposalRepository.findByIdForUpdate(9L)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.updateMessages(9L, new KeyMessagesUpdateRequest(List.of())))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);
        verify(keyMessageRepository, never()).deleteAllByProposalId(anyLong());
    }

    @Test
    void 조회할_때_없는_제안이면_PROPOSAL_NOT_FOUND() {
        when(proposalRepository.existsById(9L)).thenReturn(false);

        assertThatThrownBy(() -> service.getMessages(9L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);
    }

    @Test
    void 조회는_화면_순서대로() {
        when(proposalRepository.existsById(7L)).thenReturn(true);
        when(keyMessageRepository.findAllByProposalIdOrderByOrderNoAsc(7L)).thenReturn(List.of(
                KeyMessage.added(proposal, 0, "첫째", KeyMessageSource.USER, null, null),
                KeyMessage.added(proposal, 1, "둘째", KeyMessageSource.AUTO, "근거", 2)));

        assertThat(service.getMessages(7L)).extracting(KeyMessageResponse::text).containsExactly("첫째", "둘째");
    }
}
