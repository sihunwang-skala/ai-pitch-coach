package com.captainq.coach.keymessage;

import com.captainq.coach.attempt.EngineProjectLinker;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.dto.KeyMessageSuggestionResponse;
import com.captainq.coach.proposal.Proposal;
import org.junit.jupiter.api.Test;
import org.mockito.InOrder;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 꼭 전달할 메시지 자동 추출 — 발표 건을 먼저 맞추고(발표 자료 보내기) 엔진에 뽑아 달라고 한 뒤, 엔진 메시지를 우리 목록으로 되돌림
class KeyMessageSuggesterTest {

    private final EngineProjectLinker engineProjectLinker = mock(EngineProjectLinker.class);
    private final EngineClient engineClient = mock(EngineClient.class);
    private final KeyMessageService keyMessageService = mock(KeyMessageService.class);
    private final KeyMessageSuggester suggester =
            new KeyMessageSuggester(engineProjectLinker, engineClient, keyMessageService);

    @Test
    void 발표_건을_먼저_맞춘_뒤_그_발표_건에서_뽑은_후보를_돌려줌() {
        List<KeyMessageSuggestionResponse> suggestions = List.of(new KeyMessageSuggestionResponse("6개월 안에 전환", "일정 슬라이드", 3));
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(engineClient.suggestMessages("p1")).thenReturn(suggestions);

        assertThat(suggester.suggest(7L)).isEqualTo(suggestions);
        InOrder order = inOrder(engineProjectLinker, engineClient); // 최신 발표 자료를 보낸 뒤에 뽑아야 함
        order.verify(engineProjectLinker).ensureProject(7L);
        order.verify(engineClient).suggestMessages("p1");
    }

    @Test
    void 뽑은_뒤_엔진_발표_건의_메시지를_우리_저장_목록으로_되돌림() { // 엔진은 후보를 자기 발표 건에 저장해 버림
        List<KeyMessage> saved = List.of(KeyMessage.added(mock(Proposal.class), 0, "보안 인증 확보", KeyMessageSource.USER,
                null, null));
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(engineClient.suggestMessages("p1")).thenReturn(List.of());
        when(keyMessageService.findForEngine(7L)).thenReturn(saved);

        suggester.suggest(7L);

        InOrder order = inOrder(engineClient);
        order.verify(engineClient).suggestMessages("p1");
        order.verify(engineClient).updateProjectMessages("p1", saved);
    }

    @Test
    void 되돌리기에_실패해도_후보는_돌려줌() { // 다음 분석 시작 때 어차피 우리 목록으로 다시 덮음
        List<KeyMessageSuggestionResponse> suggestions = List.of(new KeyMessageSuggestionResponse("6개월 안에 전환", null, null));
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(engineClient.suggestMessages("p1")).thenReturn(suggestions);
        when(keyMessageService.findForEngine(7L)).thenReturn(List.of());
        doThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE))
                .when(engineClient).updateProjectMessages(anyString(), any());

        assertThat(suggester.suggest(7L)).isEqualTo(suggestions);
    }

    @Test
    void 없는_제안이면_엔진에_묻지_않음() {
        when(engineProjectLinker.ensureProject(9L)).thenThrow(new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));

        assertThatThrownBy(() -> suggester.suggest(9L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);
        verify(engineClient, never()).suggestMessages(anyString());
    }
}
