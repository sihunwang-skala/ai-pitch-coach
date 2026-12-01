package com.captainq.coach.live;

import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineLiveTranscript;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyDouble;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 녹화 중 받아쓰기 → Q&A 중계: 엔진·Q&A 호출 순서와 실패 처리
class LiveQaRelayTest {

    private final EngineClient engineClient = mock(EngineClient.class);
    private final LiveSessionService liveSessionService = mock(LiveSessionService.class);
    private final QaTalkClient qaTalkClient = mock(QaTalkClient.class);
    private final LiveQaRelay relay = new LiveQaRelay(engineClient, liveSessionService, qaTalkClient,
            JsonMapper.builder().build());

    private static final byte[] TEN_SECONDS = new byte[320_000]; // 16kHz 모노 PCM16 10초

    @Test
    void 녹화_시작은_제안을_확인하고_엔진_세션을_열어_저장() {
        when(engineClient.openLiveSession()).thenReturn("abc123");

        relay.open(7L);

        verify(liveSessionService).checkProposal(7L);
        verify(liveSessionService).open(7L, "abc123");
    }

    @Test
    void 조각을_받아_적고_새로_확정된_글만_Q_A로() {
        List<LiveWord> words = List.of(new LiveWord("안녕하세요", 20.3, 20.9));
        when(engineClient.transcribeLive("abc123", 20.0, TEN_SECONDS)).thenReturn(new EngineLiveTranscript(words, 900L));
        when(liveSessionService.saveChunk(7L, "abc123", words, 20.0, 30.0)).thenReturn("오늘 발표를 시작하겠습니다");

        relay.receiveChunk(7L, "abc123", 20.0, TEN_SECONDS);

        verify(liveSessionService).checkOpen(7L, "abc123");
        verify(qaTalkClient).sendChunk("abc123", "오늘 발표를 시작하겠습니다", 20.0, 30.0);
    }

    @Test
    void 새로_확정된_글이_없으면_Q_A로_안_보냄() { // 첫 조각은 모두 대기
        when(engineClient.transcribeLive(anyString(), anyDouble(), any())).thenReturn(new EngineLiveTranscript(List.of(), 1L));
        when(liveSessionService.saveChunk(eq(7L), eq("abc123"), any(), anyDouble(), anyDouble())).thenReturn("");

        relay.receiveChunk(7L, "abc123", 0, TEN_SECONDS);

        verify(qaTalkClient, never()).sendChunk(anyString(), anyString(), anyDouble(), anyDouble());
    }

    @Test
    void 엔진이_실패하면_실패_수를_남기고_오류를_그대로() {
        when(engineClient.transcribeLive(anyString(), anyDouble(), any()))
                .thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        assertThatThrownBy(() -> relay.receiveChunk(7L, "abc123", 0, TEN_SECONDS))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
        verify(liveSessionService).recordFailure(7L, "abc123");
        verify(liveSessionService, never()).saveChunk(any(), any(), any(), anyDouble(), anyDouble());
    }

    @Test
    void 모양이_틀린_조각은_엔진에_보내지_않고_400() { // 너무 짧음·홀수 바이트
        assertThatThrownBy(() -> relay.receiveChunk(7L, "abc123", 0, new byte[100]))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.LIVE_AUDIO_INVALID);
        assertThatThrownBy(() -> relay.receiveChunk(7L, "abc123", 0, new byte[6_401]))
                .isInstanceOf(BusinessException.class);
        verify(engineClient, never()).transcribeLive(anyString(), anyDouble(), any());
    }

    @Test
    void 녹화_끝은_최종_전사를_Q_A로_바로_보냄() {
        when(liveSessionService.end(7L, "abc123"))
                .thenReturn(new LiveSessionService.LiveEnd("전체 발표 글", 12, 1, 330.0));

        relay.end(7L, "abc123", 2);

        verify(qaTalkClient).sendEnd("abc123", "전체 발표 글", 12, 1, 2);
    }

    @Test
    void 이미_끝낸_세션을_또_끝내면_다시_안_보냄() {
        when(liveSessionService.end(7L, "abc123")).thenReturn(new LiveSessionService.LiveEnd(null, 12, 1, 330.0));

        relay.end(7L, "abc123", 0);

        verify(qaTalkClient, never()).sendEnd(anyString(), anyString(), anyInt(), anyInt(), anyInt());
    }

    @Test
    void 분석이_끝나면_받아쓰기_세션이_있는_회차만_질문_재료를_보냄() {
        when(qaTalkClient.isEnabled()).thenReturn(true);
        when(liveSessionService.findLiveIdForAttempt(5L)).thenReturn(Optional.of("abc123"));
        when(liveSessionService.findLiveIdForAttempt(6L)).thenReturn(Optional.empty());
        String report = "{\"qa_materials\": [{\"question\": \"예산 근거는?\"}]}";

        relay.sendQaMaterials(5L, report);
        relay.sendQaMaterials(6L, report);

        verify(qaTalkClient).sendQaMaterials(eq("abc123"), any());
        verify(qaTalkClient, org.mockito.Mockito.times(1)).sendQaMaterials(anyString(), any());
    }

    @Test
    void 리포트가_깨져_있어도_질문_재료_보내기는_예외를_던지지_않음() { // 리포트 저장은 이미 끝남
        when(qaTalkClient.isEnabled()).thenReturn(true);
        when(liveSessionService.findLiveIdForAttempt(5L)).thenReturn(Optional.of("abc123"));

        relay.sendQaMaterials(5L, "{깨진");

        verify(qaTalkClient, never()).sendQaMaterials(anyString(), any());
    }
}
