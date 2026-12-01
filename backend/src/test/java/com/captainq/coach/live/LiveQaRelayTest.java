package com.captainq.coach.live;

import com.captainq.coach.attempt.EngineProjectLinker;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineLiveText;
import com.captainq.coach.engine.dto.EngineLiveTranscript;
import com.captainq.coach.engine.dto.EngineProjectTexts;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.InOrder;
import tools.jackson.databind.json.JsonMapper;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyDouble;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 녹화 중 받아쓰기 → Q&A 중계 (Q&A 순서: start → chunk(seq) → end, 겹침 정리·문장 확정은 엔진 #154)
class LiveQaRelayTest {

    private static final JsonMapper JSON = JsonMapper.builder().build();
    private static final byte[] TEN_SECONDS = new byte[320_000]; // 16kHz 모노 PCM16 10초

    private final EngineClient engineClient = mock(EngineClient.class);
    private final LiveSessionService liveSessionService = mock(LiveSessionService.class);
    private final QaTalkClient qaTalkClient = mock(QaTalkClient.class);
    private final EngineProjectLinker engineProjectLinker = mock(EngineProjectLinker.class);
    private final LiveQaRelay relay = new LiveQaRelay(engineClient, liveSessionService, qaTalkClient,
            engineProjectLinker, JSON);

    private static EngineLiveText text(String text, Double nextSince) {
        return new EngineLiveText(text, nextSince, 30.0, 2, List.of(), List.of(), 900L);
    }

    private static LiveSessionService.LiveState started(double nextSince, int nextSeq) {
        return new LiveSessionService.LiveState(true, nextSince, nextSeq);
    }

    @BeforeEach
    void setUp() {
        when(qaTalkClient.isEnabled()).thenReturn(true);
        when(engineClient.transcribeLive(anyString(), anyDouble(), any())).thenReturn(new EngineLiveTranscript(List.of(), 900L));
    }

    @Test
    void 녹화_시작은_제안을_확인하고_엔진_세션을_열어_저장() {
        when(engineClient.openLiveSession()).thenReturn("abc123");

        relay.open(7L);

        verify(liveSessionService).checkProposal(7L);
        verify(liveSessionService).open(7L, "abc123");
    }

    @Test
    void Q_A_시작은_엔진_발표_건을_맞춘_뒤_RFP_제안서_글로_알리고_문서_질문_재료를_보냄() {
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(engineClient.fetchProjectTexts("p1")).thenReturn(new EngineProjectTexts("RFP 글", "제안서 글"));
        when(qaTalkClient.start("abc123", "RFP 글", "제안서 글")).thenReturn(true);
        when(engineClient.fetchDocumentQaMaterials("p1")).thenReturn(JSON.readTree("[{\"key\": \"rfp-1\"}]"));

        relay.startQa(7L, "abc123");

        InOrder order = inOrder(qaTalkClient, liveSessionService);
        order.verify(qaTalkClient).start("abc123", "RFP 글", "제안서 글");
        order.verify(liveSessionService).markQaStarted(7L, "abc123");
        order.verify(qaTalkClient).sendQaMaterials(eq("abc123"), any());
    }

    @Test
    void Q_A_시작이_실패하면_표시하지_않고_질문_재료도_안_보냄() {
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(engineClient.fetchProjectTexts("p1")).thenReturn(new EngineProjectTexts(null, null));
        when(qaTalkClient.start(anyString(), any(), any())).thenReturn(false);

        relay.startQa(7L, "abc123");

        verify(liveSessionService, never()).markQaStarted(any(), any());
        verify(qaTalkClient, never()).sendQaMaterials(anyString(), any());
    }

    @Test
    void 조각을_받아_적은_뒤_넘긴_위치_뒤로_새로_확정된_문장을_다음_번호로_보냄() {
        when(liveSessionService.checkOpen(7L, "abc123")).thenReturn(started(12.4, 3));
        when(engineClient.fetchLiveTranscript("abc123", 12.4, false)).thenReturn(text("오늘 발표를 시작하겠습니다.", 25.1));
        when(qaTalkClient.sendChunk("abc123", 3, "오늘 발표를 시작하겠습니다.")).thenReturn(true);

        relay.receiveChunk(7L, "abc123", 20.0, TEN_SECONDS);

        verify(liveSessionService).recordChunk(7L, "abc123", 30.0);
        verify(liveSessionService).markSent(7L, "abc123", 3, 25.1);
    }

    @Test
    void Q_A로_못_보내면_번호와_위치를_그대로_둬_다음에_같은_번호로_다시() {
        when(liveSessionService.checkOpen(7L, "abc123")).thenReturn(started(12.4, 3));
        when(engineClient.fetchLiveTranscript("abc123", 12.4, false)).thenReturn(text("글", 25.1));
        when(qaTalkClient.sendChunk(anyString(), anyInt(), anyString())).thenReturn(false);

        relay.receiveChunk(7L, "abc123", 20.0, TEN_SECONDS);

        verify(liveSessionService, never()).markSent(any(), any(), anyInt(), anyDouble());
    }

    @Test
    void Q_A_시작_전이면_조각_글을_보내지_않음() { // 위치가 그대로라 시작 뒤 조각에서 같이 감
        when(liveSessionService.checkOpen(7L, "abc123")).thenReturn(new LiveSessionService.LiveState(false, 0, 0));

        relay.receiveChunk(7L, "abc123", 0, TEN_SECONDS);

        verify(liveSessionService).recordChunk(7L, "abc123", 10.0);
        verify(engineClient, never()).fetchLiveTranscript(anyString(), anyDouble(), eq(false));
        verify(qaTalkClient, never()).sendChunk(anyString(), anyInt(), anyString());
    }

    @Test
    void 새로_확정된_문장이_없으면_보내지_않음() { // 첫 조각 등
        when(liveSessionService.checkOpen(7L, "abc123")).thenReturn(started(0, 0));
        when(engineClient.fetchLiveTranscript("abc123", 0.0, false)).thenReturn(text("", 0.0));

        relay.receiveChunk(7L, "abc123", 0, TEN_SECONDS);

        verify(qaTalkClient, never()).sendChunk(anyString(), anyInt(), anyString());
    }

    @Test
    void 받아_적기가_실패하면_실패_수를_남기고_오류를_그대로() {
        when(liveSessionService.checkOpen(7L, "abc123")).thenReturn(started(0, 0));
        when(engineClient.transcribeLive(anyString(), anyDouble(), any()))
                .thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        assertThatThrownBy(() -> relay.receiveChunk(7L, "abc123", 0, TEN_SECONDS))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
        verify(liveSessionService).recordFailure(7L, "abc123");
        verify(liveSessionService, never()).recordChunk(any(), any(), anyDouble());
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
    void 녹화_끝은_엔진에서_최종_전사_전체를_꺼내_Q_A로_바로() {
        when(liveSessionService.checkOpen(7L, "abc123")).thenReturn(started(300.0, 11));
        when(engineClient.fetchLiveTranscript("abc123", 0, true)).thenReturn(text("전체 발표 글", 330.0));
        when(liveSessionService.end(7L, "abc123")).thenReturn(new LiveSessionService.LiveEnd(false, 12, 1, 330.0));

        relay.end(7L, "abc123", 2);

        verify(qaTalkClient).sendEnd("abc123", "전체 발표 글");
    }

    @Test
    void 시작을_못_알렸던_발표는_끝_전에_한_번_더_시작을_알림() {
        when(liveSessionService.checkOpen(7L, "abc123")).thenReturn(new LiveSessionService.LiveState(false, 0, 0));
        when(engineClient.fetchLiveTranscript("abc123", 0, true)).thenReturn(text("전체", 30.0));
        when(liveSessionService.end(7L, "abc123")).thenReturn(new LiveSessionService.LiveEnd(false, 3, 0, 30.0));
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(engineClient.fetchProjectTexts("p1")).thenReturn(new EngineProjectTexts("RFP", "제안서"));
        when(qaTalkClient.start("abc123", "RFP", "제안서")).thenReturn(true);

        relay.end(7L, "abc123", 0);

        InOrder order = inOrder(qaTalkClient);
        order.verify(qaTalkClient).start("abc123", "RFP", "제안서");
        order.verify(qaTalkClient).sendEnd("abc123", "전체");
    }

    @Test
    void 최종_전사를_못_꺼내면_끝내지_않아_다시_누를_수_있음() {
        when(liveSessionService.checkOpen(7L, "abc123")).thenReturn(started(0, 0));
        when(engineClient.fetchLiveTranscript("abc123", 0, true))
                .thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        assertThatThrownBy(() -> relay.end(7L, "abc123", 0)).isInstanceOf(BusinessException.class);
        verify(liveSessionService, never()).end(any(), any());
    }

    @Test
    void 동시에_두_번_끝내면_한_번만_넘김() {
        when(liveSessionService.checkOpen(7L, "abc123")).thenReturn(started(0, 0));
        when(engineClient.fetchLiveTranscript("abc123", 0, true)).thenReturn(text("전체", 10.0));
        when(liveSessionService.end(7L, "abc123")).thenReturn(new LiveSessionService.LiveEnd(true, 3, 0, 30.0));

        relay.end(7L, "abc123", 0);

        verify(qaTalkClient, never()).sendEnd(anyString(), anyString());
    }

    @Test
    void 분석이_끝나면_받아쓰기_세션이_있는_회차만_리포트_질문_재료를_보냄() {
        when(liveSessionService.findLiveIdForAttempt(5L)).thenReturn(Optional.of("abc123"));
        when(liveSessionService.findLiveIdForAttempt(6L)).thenReturn(Optional.empty());
        String report = "{\"qa_materials\": [{\"key\": \"rfp-1\"}]}";

        relay.sendQaMaterials(5L, report);
        relay.sendQaMaterials(6L, report);

        verify(qaTalkClient).sendQaMaterials(eq("abc123"), any());
        verify(qaTalkClient, times(1)).sendQaMaterials(anyString(), any());
    }

    @Test
    void 리포트가_깨져_있어도_질문_재료_보내기는_예외를_던지지_않음() { // 리포트 저장은 이미 끝남
        when(liveSessionService.findLiveIdForAttempt(5L)).thenReturn(Optional.of("abc123"));

        relay.sendQaMaterials(5L, "{깨진");

        verify(qaTalkClient, never()).sendQaMaterials(anyString(), any());
    }
}
