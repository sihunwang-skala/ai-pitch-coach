package com.captainq.coach.keymessage;

import com.captainq.coach.attempt.EngineProjectLinker;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.dto.KeyMessageSuggestionResponse;
import org.junit.jupiter.api.Test;
import org.mockito.InOrder;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 꼭 전달할 메시지 자동 추출 — 발표 건을 먼저 맞추고(발표 자료 보내기) 엔진에 뽑아 달라고 함
class KeyMessageSuggesterTest {

    private final EngineProjectLinker engineProjectLinker = mock(EngineProjectLinker.class);
    private final EngineClient engineClient = mock(EngineClient.class);
    private final KeyMessageSuggester suggester = new KeyMessageSuggester(engineProjectLinker, engineClient);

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
    void 없는_제안이면_엔진에_묻지_않음() {
        when(engineProjectLinker.ensureProject(9L)).thenThrow(new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));

        assertThatThrownBy(() -> suggester.suggest(9L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);
        verify(engineClient, never()).suggestMessages(anyString());
    }
}
