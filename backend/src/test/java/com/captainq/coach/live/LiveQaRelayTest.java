package com.captainq.coach.live;

import com.captainq.coach.attempt.EngineProjectLinker;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineLiveText;
import com.captainq.coach.engine.dto.EngineLiveTranscript;
import com.captainq.coach.engine.dto.EngineProjectTexts;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.keymessage.KeyMessageService;
import com.captainq.coach.keymessage.KeyMessageSource;
import com.captainq.coach.live.QaTalkClient.QaResult;
import com.captainq.coach.live.dto.LiveChunkResponse;
import com.captainq.coach.proposal.Proposal;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.mockito.InOrder;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyDouble;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 녹화 중 받아쓰기 → Q&A 중계 (Q&A 순서: start·문서 재료 → chunk(구간) → end, 겹침 정리·문장 확정은 엔진 #154)
class LiveQaRelayTest {

    @Test
    void sessionChargesOnceAndAllowsRecorderOverlap() {
        var now = java.time.LocalDateTime.now();
        var session = LiveSession.opened(null, "recorder");
        assertThat(session.admitChunk(0, 30, 960000, now)).isTrue();
        assertThat(session.admitChunk(27.5, 57.5, 960000, now)).isFalse();
        session.finishChunk(30);
        assertThat(session.admitChunk(0, 30, 960000, now)).isFalse();
        assertThat(session.admitChunk(27.5, 57.5, 960000, now)).isTrue();
    }

    private static final java.util.UUID REQUEST = java.util.UUID.randomUUID();
    private static final JsonMapper JSON = JsonMapper.builder().build();
    private static final byte[] TEN_SECONDS = new byte[320_000]; // 16kHz 모노 PCM16 10초

    private final EngineClient engineClient = mock(EngineClient.class);
    private final LiveSessionService liveSessionService = mock(LiveSessionService.class);
    private final QaTalkClient qaTalkClient = mock(QaTalkClient.class);
    private final EngineProjectLinker engineProjectLinker = mock(EngineProjectLinker.class);
    private final KeyMessageService keyMessageService = mock(KeyMessageService.class);
    private final QaReportService qaReportService = mock(QaReportService.class); // 기본: 다시 출제 기록 없음(빈 Optional)
    private final LiveQaRelay relay = new LiveQaRelay(engineClient, liveSessionService, qaTalkClient,
            engineProjectLinker, keyMessageService, JSON, qaReportService);
    private final List<Long> waits = new ArrayList<>();

    private static EngineLiveText text(String text, Double nextSince) {
        return new EngineLiveText(text, nextSince, 30.0, 2, List.of(), List.of(), 900L);
    }

    private static LiveSessionService.LiveState started(double nextSince) {
        return new LiveSessionService.LiveState(true, nextSince);
    }

    @BeforeEach
    void setUp() {
        relay.background = Runnable::run; // 뒤에서 하는 Q&A 보내기를 바로 실행
        relay.sleeper = waits::add;       // 다시 보내기 전 기다림은 적기만
        when(qaTalkClient.isEnabled()).thenReturn(true);
        when(engineClient.transcribeLive(anyString(), anyDouble(), any())).thenReturn(new EngineLiveTranscript(List.of(), 900L));
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(engineClient.fetchProjectTexts("p1")).thenReturn(new EngineProjectTexts("RFP 글", "제안서 글"));
        when(engineClient.fetchDocumentQaMaterials("p1")).thenReturn(JSON.readTree("[{\"key\": \"rfp-1\"}]"));
    }

    // ── 녹화 시작 ──

    @Test
    void 녹화_시작은_엔진_세션을_열고_Q_A_시작_문서_재료를_보냄() {
        KeyMessage message = KeyMessage.added(mock(Proposal.class), 0, "보안 인증 확보", KeyMessageSource.USER, null, null);
        when(keyMessageService.findForEngine(7L)).thenReturn(List.of(message));
        when(liveSessionService.reserve(7L, REQUEST)).thenReturn(new LiveSessionService.Reservation("abc123", false));
        when(liveSessionService.confirmEngine(7L, "abc123")).thenReturn(true);
        when(qaTalkClient.start(anyLong(), eq("abc123"), eq("RFP 글"), eq("제안서 글"), eq(List.of("보안 인증 확보")), any(), anyInt()))
                .thenReturn(QaResult.OK);

        relay.open(7L, REQUEST);

        verify(engineClient).openLiveSession("abc123");
        InOrder order = inOrder(qaTalkClient, liveSessionService);
        order.verify(qaTalkClient).start(anyLong(), eq("abc123"), eq("RFP 글"), eq("제안서 글"), any(), any(), anyInt());
        order.verify(qaTalkClient).sendQaMaterials(eq("abc123"), any(), anyInt());
        order.verify(liveSessionService).markQaStarted(7L, "abc123");
    }

    @Test
    void 새_발표를_시작할_때_저장해_둔_다시_출제_기록을_넘김() { // 새로 녹화해도 틀렸던 질문이 다시 나오게 (#188)
        var state = JSON.readTree("{\"practice\": 2, \"items\": {}}");
        when(qaReportService.reviewStateFor(7L)).thenReturn(java.util.Optional.of(state));
        when(liveSessionService.reserve(7L, REQUEST)).thenReturn(new LiveSessionService.Reservation("abc123", false));
        when(liveSessionService.confirmEngine(7L, "abc123")).thenReturn(true);
        when(qaTalkClient.start(anyLong(), anyString(), any(), any(), any(), any(), anyInt())).thenReturn(QaResult.OK);

        relay.open(7L, REQUEST);

        verify(qaTalkClient).start(anyLong(), eq("abc123"), any(), any(), any(), eq(state), anyInt());
    }

    @Test
    void 제안서_글이_없어도_Q_A를_시작함() { // 화면이 제안서를 필수로 막지만, 읽는 중에 시작하거나 지운 뒤의 안전망 (#272)
        when(engineClient.fetchProjectTexts("p1")).thenReturn(new EngineProjectTexts("RFP 글", null));
        when(liveSessionService.reserve(7L, REQUEST)).thenReturn(new LiveSessionService.Reservation("abc123", false));
        when(liveSessionService.confirmEngine(7L, "abc123")).thenReturn(true);
        when(qaTalkClient.start(anyLong(), anyString(), any(), any(), any(), any(), anyInt())).thenReturn(QaResult.OK);

        relay.open(7L, REQUEST);

        verify(qaTalkClient).start(anyLong(), eq("abc123"), eq("RFP 글"), eq(null), any(), any(), anyInt());
        verify(liveSessionService).markQaStarted(7L, "abc123");
        verify(engineClient, never()).fetchDocumentQaMaterials(any()); // 제안서가 없으면 문서끼리 재료가 안 나와서 부르지 않음
    }

    @Test
    void Q_A_시작이_안_되면_표시하지_않고_문서_재료도_안_보냄() { // Q&A 서버가 안 닿음
        when(liveSessionService.reserve(7L, REQUEST)).thenReturn(new LiveSessionService.Reservation("abc123", false));
        when(liveSessionService.confirmEngine(7L, "abc123")).thenReturn(true);
        when(qaTalkClient.start(anyLong(), anyString(), any(), any(), any(), any(), anyInt())).thenReturn(QaResult.FAILED);

        relay.open(7L, REQUEST);

        verify(liveSessionService, never()).markQaStarted(any(), any());
        verify(qaTalkClient, never()).sendQaMaterials(anyString(), any(), anyInt());
    }

    @Test
    void 이미_준비된_세션의_재요청은_외부_작업을_다시_시작하지_않음() {
        when(liveSessionService.reserve(7L, REQUEST)).thenReturn(new LiveSessionService.Reservation("abc123", true));
        assertThat(relay.open(7L, REQUEST).liveId()).isEqualTo("abc123");
        verify(engineClient, never()).openLiveSession(anyString());
        verify(qaTalkClient, never()).start(anyLong(), anyString(), any(), any(), any(), any(), anyInt());
    }

    @Test
    void 동의하지_않은_녹화와_질의응답은_접수되지_않음() {
        var controller = new LiveController(relay);
        assertThatThrownBy(() -> controller.open(7L, new LiveController.OpenRequest(REQUEST, false)))
                .isInstanceOf(BusinessException.class);
        var tickets = mock(QaTicketService.class);
        assertThatThrownBy(() -> new QaTicketController(tickets).issue(7L, false)).isInstanceOf(BusinessException.class);
        verify(tickets, never()).issue(any());
        verify(liveSessionService, never()).reserve(any(), any());
    }

    // ── 조각 ──

    @Test
    void 조각을_받아_적은_뒤_넘긴_위치_뒤로_새로_확정된_문장을_그_구간으로_보냄() {
        when(liveSessionService.currentState(7L, "abc123")).thenReturn(started(12.4));
        when(engineClient.fetchLiveTranscript("abc123", 12.4, false)).thenReturn(text("오늘 발표를 시작하겠습니다.", 25.1));
        when(qaTalkClient.sendChunk(eq("abc123"), eq("오늘 발표를 시작하겠습니다."), eq(12.4), eq(25.1), anyInt()))
                .thenReturn(QaResult.OK);

        relay.receiveChunk(7L, "abc123", 20.0, TEN_SECONDS);

        verify(liveSessionService).recordChunk(7L, "abc123", 30.0);
        verify(liveSessionService).markSent(7L, "abc123", 25.1);
    }

    @Test
    void 조각_응답으로_받아_적은_단어를_돌려주고_칸이_빠진_단어는_뺌() { // 화면 실시간 지표의 채움말 (#15)
        java.util.Map<String, Object> word = java.util.Map.of("word", "음", "start", 20.5, "end", 20.8, "prob", 0.9);
        java.util.Map<String, Object> broken = java.util.Map.of("word", "어");
        when(engineClient.transcribeLive(anyString(), anyDouble(), any()))
                .thenReturn(new EngineLiveTranscript(List.of(word, broken), 900L));
        when(liveSessionService.currentState(7L, "abc123")).thenReturn(started(0));
        when(engineClient.fetchLiveTranscript(anyString(), anyDouble(), eq(false))).thenReturn(text("", 0.0));

        var response = relay.receiveChunk(7L, "abc123", 20.0, TEN_SECONDS);

        assertThat(response.words()).containsExactly(new LiveChunkResponse.Word("음", 20.5, 20.8));
    }

    @Test
    void Q_A로_못_보내면_넘긴_위치를_그대로_둬_다음_조각_때_같이_보냄() {
        when(liveSessionService.currentState(7L, "abc123")).thenReturn(started(12.4));
        when(engineClient.fetchLiveTranscript("abc123", 12.4, false)).thenReturn(text("글", 25.1));
        when(qaTalkClient.sendChunk(anyString(), anyString(), anyDouble(), anyDouble(), anyInt())).thenReturn(QaResult.FAILED);

        relay.receiveChunk(7L, "abc123", 20.0, TEN_SECONDS);

        verify(liveSessionService, never()).markSent(any(), any(), anyDouble());
    }

    @Test
    void Q_A가_다시_켜져_발표를_잊었으면_시작_문서_재료부터_다시_알리고_처음부터의_글을_보냄() { // 409 unknown_talk
        when(liveSessionService.currentState(7L, "abc123")).thenReturn(started(12.4));
        when(engineClient.fetchLiveTranscript("abc123", 12.4, false)).thenReturn(text("뒷글", 25.1));
        when(engineClient.fetchLiveTranscript("abc123", 0.0, false)).thenReturn(text("앞글 뒷글", 25.1));
        when(qaTalkClient.sendChunk(eq("abc123"), eq("뒷글"), anyDouble(), anyDouble(), anyInt())).thenReturn(QaResult.UNKNOWN_TALK);
        when(qaTalkClient.sendChunk(eq("abc123"), eq("앞글 뒷글"), eq(0.0), eq(25.1), anyInt())).thenReturn(QaResult.OK);
        when(qaTalkClient.start(anyLong(), anyString(), any(), any(), any(), any(), anyInt())).thenReturn(QaResult.OK);

        relay.receiveChunk(7L, "abc123", 20.0, TEN_SECONDS);

        InOrder order = inOrder(qaTalkClient, liveSessionService);
        order.verify(qaTalkClient).start(anyLong(), eq("abc123"), any(), any(), any(), any(), anyInt());
        order.verify(qaTalkClient).sendQaMaterials(eq("abc123"), any(), anyInt()); // 문서 재료도 다시 (#157 지원 님 2)
        order.verify(qaTalkClient).sendChunk(eq("abc123"), eq("앞글 뒷글"), eq(0.0), eq(25.1), anyInt());
        order.verify(liveSessionService).markSent(7L, "abc123", 25.1);
    }

    @Test
    void Q_A_시작_전이면_조각_글을_보내지_않음() { // 위치가 그대로라 시작 뒤 조각에서 같이 감
        when(liveSessionService.currentState(7L, "abc123")).thenReturn(new LiveSessionService.LiveState(false, 0));

        relay.receiveChunk(7L, "abc123", 0, TEN_SECONDS);

        verify(liveSessionService).recordChunk(7L, "abc123", 10.0);
        verify(engineClient, never()).fetchLiveTranscript(anyString(), anyDouble(), eq(false));
    }

    @Test
    void 뒤에서_글_꺼내기가_실패해도_조각_요청은_성공() { // 조각 받아 적기는 됐으니 다음 조각 때 이어서
        when(liveSessionService.currentState(7L, "abc123")).thenReturn(started(0));
        when(engineClient.fetchLiveTranscript(anyString(), anyDouble(), eq(false)))
                .thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        relay.receiveChunk(7L, "abc123", 0, TEN_SECONDS);

        verify(liveSessionService).recordChunk(7L, "abc123", 10.0);
        verify(liveSessionService, never()).markSent(any(), any(), anyDouble());
    }

    @Test
    void 받아_적기가_실패하면_실패_수를_남기고_오류를_그대로() {
        when(engineClient.transcribeLive(anyString(), anyDouble(), any()))
                .thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        assertThatThrownBy(() -> relay.receiveChunk(7L, "abc123", 0, TEN_SECONDS))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
        verify(liveSessionService).recordFailure(eq(7L), eq("abc123"), anyDouble());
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

    // ── 녹화 끝 ──

    @Test
    void 녹화_끝은_최종_전사_전체와_실패_건너뜀_수를_Q_A로() {
        when(engineClient.fetchLiveTranscript("abc123", 0, true)).thenReturn(text("전체 발표 글", 330.0));
        when(liveSessionService.end(7L, "abc123")).thenReturn(new LiveSessionService.LiveEnd(false, 12, 1, 330.0));
        when(liveSessionService.currentState(7L, "abc123")).thenReturn(started(300.0));
        when(qaTalkClient.sendEnd(anyString(), anyString(), anyInt(), anyInt(), anyInt())).thenReturn(QaResult.OK);

        relay.end(7L, "abc123", 2);

        verify(qaTalkClient, times(1)).sendEnd(eq("abc123"), eq("전체 발표 글"), eq(1), eq(2), anyInt());
    }

    @Test
    void 최종_전사가_안_가면_간격을_늘려_성공할_때까지_다시() { // #157 지원 님 1
        when(engineClient.fetchLiveTranscript("abc123", 0, true)).thenReturn(text("전체", 30.0));
        when(liveSessionService.end(7L, "abc123")).thenReturn(new LiveSessionService.LiveEnd(false, 3, 0, 30.0));
        when(liveSessionService.currentState(7L, "abc123")).thenReturn(started(30.0));
        when(qaTalkClient.sendEnd(anyString(), anyString(), anyInt(), anyInt(), anyInt()))
                .thenReturn(QaResult.FAILED, QaResult.FAILED, QaResult.OK);

        relay.end(7L, "abc123", 0);

        verify(qaTalkClient, times(3)).sendEnd(eq("abc123"), eq("전체"), eq(0), eq(0), anyInt());
        assertThat(waits).containsExactly(2_000L, 5_000L); // 첫 번째는 바로, 그다음부터 간격을 늘림
    }

    @Test
    void 최종_전사를_끝내_못_보내도_정해진_만큼만_다시_보내고_멈춤() { // 그 뒤는 접속권을 줄 때 리포트 전사로 보냄
        when(engineClient.fetchLiveTranscript("abc123", 0, true)).thenReturn(text("전체", 30.0));
        when(liveSessionService.end(7L, "abc123")).thenReturn(new LiveSessionService.LiveEnd(false, 3, 0, 30.0));
        when(liveSessionService.currentState(7L, "abc123")).thenReturn(started(30.0));
        when(qaTalkClient.sendEnd(anyString(), anyString(), anyInt(), anyInt(), anyInt())).thenReturn(QaResult.FAILED);

        relay.end(7L, "abc123", 0);

        verify(qaTalkClient, times(LiveQaRelay.END_RETRY_WAIT_MS.length)).sendEnd(anyString(), anyString(), anyInt(), anyInt(), anyInt());
    }

    @Test
    void 시작을_못_알렸던_발표는_끝_전에_시작_문서_재료부터() {
        when(engineClient.fetchLiveTranscript("abc123", 0, true)).thenReturn(text("전체", 30.0));
        when(liveSessionService.end(7L, "abc123")).thenReturn(new LiveSessionService.LiveEnd(false, 3, 0, 30.0));
        when(liveSessionService.currentState(7L, "abc123")).thenReturn(new LiveSessionService.LiveState(false, 0));
        when(qaTalkClient.start(anyLong(), anyString(), any(), any(), any(), any(), anyInt())).thenReturn(QaResult.OK);
        when(qaTalkClient.sendEnd(anyString(), anyString(), anyInt(), anyInt(), anyInt())).thenReturn(QaResult.OK);

        relay.end(7L, "abc123", 0);

        InOrder order = inOrder(qaTalkClient);
        order.verify(qaTalkClient).start(anyLong(), eq("abc123"), eq("RFP 글"), eq("제안서 글"), any(), any(), anyInt());
        order.verify(qaTalkClient).sendQaMaterials(eq("abc123"), any(), anyInt());
        order.verify(qaTalkClient).sendEnd(eq("abc123"), eq("전체"), eq(0), eq(0), anyInt());
    }

    @Test
    void 녹화가_끝나면_조각_보내기_잠금을_지움() { // 쌓아 두지 않게 (#167 인서 님 3)
        when(liveSessionService.currentState(7L, "abc123")).thenReturn(new LiveSessionService.LiveState(false, 0));
        when(engineClient.fetchLiveTranscript("abc123", 0, true)).thenReturn(text("전체", 10.0));
        when(liveSessionService.end(7L, "abc123")).thenReturn(new LiveSessionService.LiveEnd(false, 1, 0, 10.0));
        when(qaTalkClient.start(anyLong(), anyString(), any(), any(), any(), any(), anyInt())).thenReturn(QaResult.OK);
        when(qaTalkClient.sendEnd(anyString(), anyString(), anyInt(), anyInt(), anyInt())).thenReturn(QaResult.OK);

        relay.receiveChunk(7L, "abc123", 0, TEN_SECONDS);
        assertThat(relay.hasSendLock("abc123")).isTrue();

        relay.end(7L, "abc123", 0);

        assertThat(relay.hasSendLock("abc123")).isFalse();
    }

    @Test
    void 최종_전사를_못_꺼내면_끝내지_않아_다시_누를_수_있음() {
        when(engineClient.fetchLiveTranscript("abc123", 0, true))
                .thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        assertThatThrownBy(() -> relay.end(7L, "abc123", 0)).isInstanceOf(BusinessException.class);
        verify(liveSessionService, never()).end(any(), any());
    }

    @Test
    void 동시에_두_번_끝내면_한_번만_넘김() {
        when(engineClient.fetchLiveTranscript("abc123", 0, true)).thenReturn(text("전체", 10.0));
        when(liveSessionService.end(7L, "abc123")).thenReturn(new LiveSessionService.LiveEnd(true, 3, 0, 30.0));

        relay.end(7L, "abc123", 0);

        verify(qaTalkClient, never()).sendEnd(anyString(), anyString(), anyInt(), anyInt(), anyInt());
    }

    // ── 분석 뒤 리포트 재료 ──

    @Test
    void 분석이_끝나면_녹화_회차는_받아쓰기_세션으로_올린_영상은_attempt_발표로_리포트_질문_재료를_보냄() {
        // 올린 영상도 보냄 — 분석 중에 대본으로 만든 발표(#323)에도 재료가 가게. 발표가 없으면 Q&A가 거절할 뿐 (#323 승민 님)
        when(liveSessionService.talkIdFor(5L)).thenReturn("abc123");
        when(liveSessionService.talkIdFor(6L)).thenReturn("attempt-6");
        String report = "{\"qa_materials\": [{\"key\": \"rfp-1\"}]}";

        relay.sendQaMaterials(5L, report);
        relay.sendQaMaterials(6L, report);

        verify(qaTalkClient).sendQaMaterials(eq("abc123"), any(), anyInt());
        verify(qaTalkClient).sendQaMaterials(eq("attempt-6"), any(), anyInt());
    }

    @Test
    void 분석이_끝나면_리포트의_구간_지적도_그대로_Q_A로_보냄() { // 말이 흔들린 순간 → 질문·꼬리질문 (#300 시훈 님, quote는 엔진 #309)
        when(liveSessionService.talkIdFor(5L)).thenReturn("abc123");
        String report = "{\"qa_materials\": [], \"findings\": [{\"code\": \"SLOW_SPEECH\", \"type\": \"improve\","
                + " \"start\": 12.0, \"end\": 22.0, \"slide\": 3, \"quote\": \"기본 단계에 35퍼센트를 배정하고\"},"
                + " {\"code\": \"GAZE_AWAY\", \"type\": \"improve\", \"start\": 30.0, \"end\": 34.0}]}";

        relay.sendQaMaterials(5L, report);

        ArgumentCaptor<JsonNode> findings = ArgumentCaptor.forClass(JsonNode.class);
        verify(qaTalkClient).sendDelivery(eq("abc123"), findings.capture(), anyInt());
        // 고르지 않고 그대로 (어떤 지적을 질문으로 쓸지는 Q&A가 정함 — 시선 등은 Q&A가 ignored로 셈)
        assertThat(findings.getValue()).hasSize(2);
        assertThat(findings.getValue().get(0).path("quote").asString()).isEqualTo("기본 단계에 35퍼센트를 배정하고");
        verify(qaTalkClient, never()).sendQaMaterials(anyString(), any(), anyInt()); // 질문 재료가 비면 안 보냄 (예전 그대로)
    }

    @Test
    void 구간_지적이_없거나_목록이_아니면_보내지_않음() {
        when(liveSessionService.talkIdFor(5L)).thenReturn("abc123");

        relay.sendQaMaterials(5L, "{\"qa_materials\": [{\"key\": \"rfp-1\"}], \"findings\": []}");
        relay.sendQaMaterials(5L, "{\"qa_materials\": [{\"key\": \"rfp-1\"}], \"findings\": {\"code\": \"X\"}}");
        relay.sendQaMaterials(5L, "{\"qa_materials\": [{\"key\": \"rfp-1\"}]}"); // 예전 리포트

        verify(qaTalkClient, never()).sendDelivery(anyString(), any(), anyInt());
        verify(qaTalkClient, times(3)).sendQaMaterials(eq("abc123"), any(), anyInt());
    }

    @Test
    void 리포트가_깨져_있어도_질문_재료_보내기는_예외를_던지지_않음() { // 리포트 저장은 이미 끝남
        when(liveSessionService.talkIdFor(5L)).thenReturn("abc123");

        relay.sendQaMaterials(5L, "{깨진");

        verify(qaTalkClient, never()).sendQaMaterials(anyString(), any(), anyInt());
        verify(qaTalkClient, never()).sendDelivery(anyString(), any(), anyInt());
    }
}
