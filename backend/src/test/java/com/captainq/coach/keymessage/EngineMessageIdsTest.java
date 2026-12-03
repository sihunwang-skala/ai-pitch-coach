package com.captainq.coach.keymessage;

import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineMessage;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.Test;

import java.util.Arrays;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 꼭 전달할 메시지 ↔ 엔진 고정 ID (W-B8 준비, #330 ScriptKeyword.messageId)
class EngineMessageIdsTest {

    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final EngineClient engineClient = mock(EngineClient.class);
    private final KeyMessageService keyMessageService = mock(KeyMessageService.class);
    private final EngineMessageIds engineMessageIds =
            new EngineMessageIds(proposalRepository, engineClient, keyMessageService);

    private final Proposal proposal = mock(Proposal.class);

    @Test
    void 엔진_발표_건의_같은_글_메시지_ID를_순서대로_붙임() {
        linked("p1");
        when(engineClient.fetchProjectMessages("p1")).thenReturn(List.of(
                new EngineMessage("M2", "TCO 30% 절감"), new EngineMessage("M4", "무중단 전환")));

        assertThat(engineMessageIds.idsFor(7L, List.of("무중단 전환", "TCO 30% 절감")))
                .containsExactly("M4", "M2");
    }

    @Test
    void 같은_글이_두_번이면_엔진_순서대로_하나씩() { // 엔진도 같은 글 둘에 서로 다른 ID를 줌 (W-E1 ④)
        linked("p1");
        when(engineClient.fetchProjectMessages("p1")).thenReturn(List.of(
                new EngineMessage("M1", "보안 인증"), new EngineMessage("M3", "보안 인증")));

        assertThat(engineMessageIds.idsFor(7L, List.of("보안 인증", "보안 인증", "보안 인증")))
                .containsExactly("M1", "M3", null);
    }

    @Test
    void 엔진에_아직_없는_글은_null() { // 저장한 뒤 엔진에 못 보낸 메시지 → 화면은 사전 코칭을 안 보여 줌
        linked("p1");
        when(engineClient.fetchProjectMessages("p1")).thenReturn(List.of(new EngineMessage("M1", "예전 글")));

        assertThat(engineMessageIds.idsFor(7L, List.of("새 글"))).containsExactly((String) null);
    }

    @Test
    void 엔진에_연결되지_않은_제안은_엔진을_부르지_않고_모두_null() { // 분석·자동 추출을 한 번도 안 한 제안
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));

        assertThat(engineMessageIds.idsFor(7L, List.of("가", "나"))).containsExactly(null, null);
        verify(engineClient, never()).fetchProjectMessages(anyString());
    }

    @Test
    void 엔진이_안_되면_모두_null이고_에러를_내지_않음() { // 스크립트 화면은 엔진 없이도 열려야 함
        linked("p1");
        when(engineClient.fetchProjectMessages("p1")).thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        assertThat(engineMessageIds.idsFor(7L, List.of("가"))).containsExactly((String) null);
    }

    @Test
    void 메시지가_없으면_엔진을_부르지_않음() {
        linked("p1");

        assertThat(engineMessageIds.idsFor(7L, List.of())).isEmpty();
        verify(engineClient, never()).fetchProjectMessages(anyString());
    }

    @Test
    void 저장한_메시지를_연결된_엔진_발표_건에_바로_보냄() { // 첫 리허설 전에도 엔진 ID가 생기게
        linked("p1");
        List<KeyMessage> saved = List.of(mock(KeyMessage.class));
        when(keyMessageService.findForEngine(7L)).thenReturn(saved);

        engineMessageIds.push(7L);

        verify(engineClient).updateProjectMessages("p1", saved);
    }

    @Test
    void 엔진에_연결되지_않은_제안은_보내지_않음() { // 첫 분석·자동 추출 때 EngineProjectLinker가 보냄
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));

        engineMessageIds.push(7L);

        verify(engineClient, never()).updateProjectMessages(anyString(), any());
    }

    @Test
    void 보내기가_실패해도_에러를_내지_않음() { // 메시지 저장은 이미 끝남. 다음 분석 때 EngineProjectLinker가 다시 보냄
        linked("p1");
        when(keyMessageService.findForEngine(7L)).thenReturn(List.of());
        doThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE))
                .when(engineClient).updateProjectMessages("p1", List.of());

        engineMessageIds.push(7L);

        verify(engineClient).updateProjectMessages("p1", List.of());
    }

    @Test
    void 없는_제안이면_모두_null이고_보내지_않음() {
        when(proposalRepository.findById(7L)).thenReturn(Optional.empty());

        assertThat(engineMessageIds.idsFor(7L, Arrays.asList("가"))).containsExactly((String) null);
        engineMessageIds.push(7L);
        verify(engineClient, never()).updateProjectMessages(anyString(), any());
    }

    @Test
    void 메시지_ID로_엔진의_메시지_글을_찾음() { // 사전 코칭 GET·PUT coaching-plan
        linked("p1");
        when(engineClient.fetchProjectMessages("p1")).thenReturn(List.of(
                new EngineMessage("M2", "TCO 30% 절감"), new EngineMessage("M4", "무중단 전환")));

        assertThat(engineMessageIds.textOf(7L, "M4")).contains("무중단 전환");
        assertThat(engineMessageIds.textOf(7L, "M9")).isEmpty();
    }

    @Test
    void 엔진에_연결되지_않은_제안의_메시지_ID는_없음() {
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));

        assertThat(engineMessageIds.textOf(7L, "M1")).isEmpty();
        verify(engineClient, never()).fetchProjectMessages(anyString());
    }

    @Test
    void 메시지_ID로_찾을_때_엔진이_안_되면_ENGINE_UNAVAILABLE() { // 화면 목록과 달리 없다고 답하면 안 됨 (404로 오해)
        linked("p1");
        when(engineClient.fetchProjectMessages("p1")).thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        assertThatThrownBy(() -> engineMessageIds.textOf(7L, "M1"))
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
    }

    private void linked(String engineProjectId) {
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(proposal.getEngineProjectId()).thenReturn(engineProjectId);
    }
}
