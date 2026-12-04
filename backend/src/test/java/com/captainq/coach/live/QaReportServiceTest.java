package com.captainq.coach.live;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.live.QaTalkClient.QaReply;
import com.captainq.coach.live.QaTalkClient.QaResult;
import com.captainq.coach.live.dto.QaNextRoundRequest;
import com.captainq.coach.live.dto.QaReportResponse;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 질의응답 리포트 (Q&A 서버 #188 중계) — 다 만든 리포트·다시 출제 기록은 DB에 남기고, Q&A가 잊으면 남긴 것으로
class QaReportServiceTest {

    private static final JsonMapper JSON = JsonMapper.builder().build();

    private static final String READY = """
            {"ok": true, "talk_id": "abc123", "practice": 2, "practices": [1, 2], "status": "ready",
             "summary": {"verdicts": {"맞음": 1, "부분 맞음": 0, "틀림": 1, "모름": 0}, "avg_seconds": 21.4, "answers": 2},
             "evaluators": [{"key": "tech", "name": "기술 평가위원", "verdict": "흔들림", "questions": 2, "good": ["…"], "improve": []}],
             "sets": [{"n": 1, "evaluator": "tech", "status": "보통", "items": [
               {"n": 1, "kind": "question", "question": "보안 인증은요?", "answer": "있습니다", "verdict": "맞음",
                "better_answer": "", "needs_check": false, "interrupt_kind": null, "evidence": [{"source": "제안서", "quote": "ISMS-P"}]}]}],
             "unanswered": [],
             "coming_back": {"next": [{"question": "일정은요?", "reason": "틀렸거나 부족했던 질문", "from_practice": 3, "correct": 0, "need": 2}],
                             "later": [], "done": []},
             "review_state": {"practice": 2, "items": {}}}
            """;

    private final LiveSessionService liveSessionService = mock(LiveSessionService.class);
    private final QaTalkClient qaTalkClient = mock(QaTalkClient.class);
    private final QaReportStore qaReportStore = mock(QaReportStore.class);
    private final QaReportService service = new QaReportService(liveSessionService, qaTalkClient, qaReportStore, JSON);

    @BeforeEach
    void setUp() {
        when(liveSessionService.findCurrentTalk(7L))
                .thenReturn(Optional.of(new LiveSessionService.QaTalkSource(3L, "abc123", "{}")));
    }

    @Test
    void 다_만든_리포트는_저장하고_다시_출제_기록도_남기고_화면_이름으로_돌려줌() {
        when(qaTalkClient.fetchReport("abc123")).thenReturn(new QaReply(QaResult.OK, JSON.readTree(READY)));

        QaReportResponse response = service.getLatest(7L);

        assertThat(response.status()).isEqualTo(QaReportResponse.Status.READY);
        assertThat(response.report().practice()).isEqualTo(2);
        assertThat(response.report().summary().avgSeconds()).isEqualTo(21.4);
        assertThat(response.report().sets().getFirst().items().getFirst().evidence()).hasSize(1);
        assertThat(response.report().comingBack().next().getFirst().fromPractice()).isEqualTo(3);
        verify(qaReportStore).saveReport(any(), any(), anyInt(), anyString());
        verify(qaReportStore).saveReviewState(7L, "abc123", "{\"practice\":2,\"items\":{}}");
    }

    @Test
    void 지정한_연습은_채점_중에_이전_READY를_읽지_않고_완성된_회차만_저장() {
        when(liveSessionService.ownsDoneTalk(7L, "abc123")).thenReturn(true);
        when(qaTalkClient.fetchReport("abc123", 2)).thenReturn(
                new QaReply(QaResult.OK, JSON.readTree("{\"talk_id\":\"abc123\",\"practice\":2,\"status\":\"grading\"}")),
                new QaReply(QaResult.OK, JSON.readTree(READY)));

        assertThat(service.getPractice(7L, "abc123", 2).status()).isEqualTo(QaReportResponse.Status.GRADING);
        assertThat(service.getPractice(7L, "abc123", 2).report().practice()).isEqualTo(2);
        verify(qaReportStore, never()).findLatestReport(anyLong());
        verify(qaReportStore).saveReviewState(7L, "abc123", "{\"practice\":2,\"items\":{}}");
    }

    @Test
    void 지정한_회차가_메모리에_없으면_같은_발표와_번호로_저장된_결과만_복원() {
        when(liveSessionService.ownsDoneTalk(7L, "abc123")).thenReturn(true);
        when(qaTalkClient.fetchReport("abc123", 2)).thenReturn(new QaReply(QaResult.NO_REPORT, null));
        when(qaReportStore.findReport(7L, "abc123", 2)).thenReturn(Optional.empty(), Optional.of(READY));

        assertThat(service.getPractice(7L, "abc123", 2).status()).isEqualTo(QaReportResponse.Status.NONE);
        assertThat(service.getPractice(7L, "abc123", 2).report().practice()).isEqualTo(2);
        verify(qaReportStore, never()).findLatestReport(anyLong());
    }

    @Test
    void 다른_제안의_발표는_엔진에_요청하지_않고_다른_번호_응답은_저장하지_않음() {
        assertThat(service.getPractice(8L, "abc123", 1).status()).isEqualTo(QaReportResponse.Status.NONE);
        verify(qaTalkClient, never()).fetchReport(anyString(), anyInt());

        when(liveSessionService.ownsDoneTalk(7L, "abc123")).thenReturn(true);
        when(qaTalkClient.fetchReport("abc123", 1)).thenReturn(new QaReply(QaResult.OK, JSON.readTree(READY)));
        assertThatThrownBy(() -> service.getPractice(7L, "abc123", 1))
                .isInstanceOf(BusinessException.class).extracting("errorCode").isEqualTo(ErrorCode.QA_UNAVAILABLE);
        verify(qaReportStore, never()).saveReport(anyLong(), anyString(), anyInt(), anyString());
    }

    @Test
    void 발표를_재분석하는_동안에는_자기_제안의_저장본만_복원() {
        when(qaReportStore.findReport(7L, "abc123", 2)).thenReturn(Optional.of(READY));
        assertThat(service.getPractice(7L, "abc123", 2).report().practice()).isEqualTo(2);
        verify(qaTalkClient, never()).fetchReport(anyString(), anyInt());
    }

    @Test
    void 이전_발표를_열어도_현재_발표의_다시_출제_목록을_덮지_않음() {
        when(liveSessionService.ownsDoneTalk(7L, "abc123")).thenReturn(true);
        when(liveSessionService.findCurrentTalk(7L)).thenReturn(Optional.of(
                new LiveSessionService.QaTalkSource(4L, "other", "{}")));
        when(qaTalkClient.fetchReport("abc123", 2)).thenReturn(new QaReply(QaResult.OK, JSON.readTree(READY)));

        assertThat(service.getPractice(7L, "abc123", 2).report().practice()).isEqualTo(2);
        verify(qaReportStore, never()).saveReviewState(anyLong(), anyString(), anyString());
    }

    @Test
    void 연습_날짜와_대화_시간_번호를_화면_이름으로_넘김() { // Q&A #196
        String withDates = """
                {"practice": 2, "status": "ready",
                 "practiced_at": "2026-12-02T03:10:00+00:00", "practice_dates": {"1": "2026-12-01T09:00:00+00:00", "2": "2026-12-02T03:10:00+00:00"},
                 "evaluators": [{"key": "security", "name": "보안·법규 평가위원", "looks_at": "정보보안, 개인정보"}],
                 "sets": [{"n": 3, "evaluator": "security", "talk_seconds": 168.0, "items": [
                   {"n": 5, "ref": "3", "kind": "question", "question": "개인정보는요?", "verdict": "부분 맞음"},
                   {"n": 6, "ref": "3-1", "kind": "followup", "question": "보관 기간은요?", "verdict": "모름"}]}],
                 "unanswered": [{"question": "보관 기간은요?", "kind": "followup", "reason": "답 못함", "ref": "3-1", "evaluator": "security"}]}
                """;
        when(qaTalkClient.fetchReport("abc123")).thenReturn(new QaReply(QaResult.OK, JSON.readTree(withDates)));

        var report = service.getLatest(7L).report();

        assertThat(report.practicedAt()).isEqualTo("2026-12-02T03:10:00+00:00");
        assertThat(report.practiceDates()).containsEntry("1", "2026-12-01T09:00:00+00:00").hasSize(2);
        assertThat(report.evaluators().getFirst().looksAt()).isEqualTo("정보보안, 개인정보");
        assertThat(report.sets().getFirst().talkSeconds()).isEqualTo(168.0);
        assertThat(report.sets().getFirst().items()).extracting("ref").containsExactly("3", "3-1");
        assertThat(report.unanswered().getFirst())
                .extracting("reason", "ref", "evaluator").containsExactly("답 못함", "3-1", "security");
    }

    @Test
    void 새_항목이_없는_예전_리포트도_읽힘() { // #196 전에 저장한 리포트 → 새 칸은 null
        when(qaTalkClient.fetchReport("abc123")).thenReturn(new QaReply(QaResult.UNKNOWN_TALK, null));
        when(qaReportStore.findLatestReport(7L)).thenReturn(Optional.of(READY));

        var report = service.getLatest(7L).report();

        assertThat(report.practicedAt()).isNull();
        assertThat(report.practiceDates()).isNull();
        assertThat(report.sets().getFirst().talkSeconds()).isNull();
        assertThat(report.sets().getFirst().items().getFirst().ref()).isNull();
    }

    @Test
    void 채점_중이면_저장하지_않고_GRADING() { // 화면이 1~2초 뒤 다시 부름
        when(qaTalkClient.fetchReport("abc123"))
                .thenReturn(new QaReply(QaResult.OK, JSON.readTree("{\"practice\": 3, \"status\": \"grading\"}")));

        assertThat(service.getLatest(7L).status()).isEqualTo(QaReportResponse.Status.GRADING);
        verify(qaReportStore, never()).saveReport(anyLong(), anyString(), anyInt(), anyString());
    }

    @Test
    void Q_A가_발표를_잊었으면_저장해_둔_마지막_리포트() { // 다시 켜짐·끝난 연습 없음·연결 실패
        when(qaTalkClient.fetchReport("abc123")).thenReturn(new QaReply(QaResult.UNKNOWN_TALK, null));
        when(qaReportStore.findLatestReport(7L)).thenReturn(Optional.of(READY));

        QaReportResponse response = service.getLatest(7L);

        assertThat(response.status()).isEqualTo(QaReportResponse.Status.READY);
        assertThat(response.report().evaluators()).extracting("name").containsExactly("기술 평가위원");
    }

    @Test
    void 끝난_연습도_저장한_리포트도_없으면_NONE() {
        when(qaTalkClient.fetchReport("abc123")).thenReturn(new QaReply(QaResult.NO_REPORT, null));

        assertThat(service.getLatest(7L)).isEqualTo(QaReportResponse.of(QaReportResponse.Status.NONE));
    }

    @Test
    void 다음_연습_질문을_고르면_기록을_저장하고_다시_나올_질문을_돌려줌() {
        when(qaTalkClient.nextRound("abc123", List.of("일정은요?"), List.of())).thenReturn(new QaReply(QaResult.OK,
                JSON.readTree("{\"coming_back\": {\"next\": [{\"question\": \"일정은요?\"}]}, \"review_state\": {\"practice\": 2}}")));

        when(qaReportStore.saveReviewState(7L, "abc123", "{\"practice\":2}")).thenReturn(true);

        var comingBack = service.nextRound(7L, new QaNextRoundRequest(List.of("일정은요?"), null));

        assertThat(comingBack.next()).extracting("question").containsExactly("일정은요?");
        verify(qaReportStore).saveReviewState(7L, "abc123", "{\"practice\":2}");
    }

    @Test
    void 다음_질문_요청의_응답_전에_발표가_바뀌면_충돌로_알림() {
        when(qaTalkClient.nextRound("abc123", List.of("일정은요?"), List.of())).thenReturn(new QaReply(
                QaResult.OK, JSON.readTree("{\"review_state\":{\"practice\":2}}")));
        when(qaReportStore.saveReviewState(7L, "abc123", "{\"practice\":2}")).thenReturn(false);

        assertThatThrownBy(() -> service.nextRound(7L, new QaNextRoundRequest(List.of("일정은요?"), null)))
                .isInstanceOf(BusinessException.class)
                .extracting(e -> ((BusinessException) e).getErrorCode())
                .isEqualTo(ErrorCode.QA_TALK_CHANGED);
    }

    @Test
    void 다음_연습_질문을_고를_때_Q_A가_발표를_잊었으면_QA_TALK_GONE() {
        when(qaTalkClient.nextRound(anyString(), any(), any())).thenReturn(new QaReply(QaResult.UNKNOWN_TALK, null));

        assertThatThrownBy(() -> service.nextRound(7L, new QaNextRoundRequest(List.of("일정은요?"), List.of())))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.QA_TALK_GONE);
    }

    @Test
    void 새_발표_전에_지난_기록을_받다_실패해도_저장된_기록을_넘김() { // 녹화는 계속
        when(qaTalkClient.fetchReport("abc123")).thenThrow(new IllegalStateException("연결 실패"));
        when(qaReportStore.findReviewState(7L)).thenReturn(Optional.of("{\"practice\": 1}"));

        assertThat(service.reviewStateFor(7L)).get()
                .extracting(state -> state.path("practice").asInt()).isEqualTo(1);
    }

    // ── 지난 연습 고르기 (수정사항 #10 · #31) ──

    @Test
    void 연습_목록은_리포트의_끝난_시각을_한국_시간으로_없으면_저장한_시각으로() {
        QaReport withTime = new QaReport(null, "abc123", 2, "{\"practiced_at\": \"2026-12-02T07:21:03+00:00\"}");
        org.springframework.test.util.ReflectionTestUtils.setField(withTime, "id", 11L);
        QaReport old = new QaReport(null, "abc123", 1, "{\"practice\": 1}"); // #196 전에 저장한 리포트
        org.springframework.test.util.ReflectionTestUtils.setField(old, "id", 10L);
        org.springframework.test.util.ReflectionTestUtils.setField(old, "createdAt", java.time.LocalDateTime.of(2026, 12, 1, 18, 0));
        when(qaReportStore.findRecentReports(7L)).thenReturn(List.of(withTime, old));
        when(qaReportStore.countReports(7L)).thenReturn(2L);

        assertThat(service.history(7L)).containsExactly(
                new com.captainq.coach.live.dto.QaReportHistoryItem(11L, 2, java.time.LocalDateTime.of(2026, 12, 2, 16, 21, 3), 2, "abc123"),
                new com.captainq.coach.live.dto.QaReportHistoryItem(10L, 1, java.time.LocalDateTime.of(2026, 12, 1, 18, 0), 1, "abc123"));
    }

    @Test
    void 연습_목록의_회차는_전체_연습_수에서_거꾸로_셈_목록이_30개로_잘려도_맨_위가_전체_수() { // 12/3 피드백 'N회차'
        QaReport latest = new QaReport(null, "t2", 1, "{\"practiced_at\": \"2026-12-03T08:24:00+00:00\"}");
        org.springframework.test.util.ReflectionTestUtils.setField(latest, "id", 40L);
        QaReport before = new QaReport(null, "t1", 3, "{\"practiced_at\": \"2026-12-02T08:24:00+00:00\"}");
        org.springframework.test.util.ReflectionTestUtils.setField(before, "id", 39L);
        when(qaReportStore.findRecentReports(7L)).thenReturn(List.of(latest, before));
        when(qaReportStore.countReports(7L)).thenReturn(35L); // 목록은 최근 것만 왔지만 모두 35번 연습함

        assertThat(service.history(7L)).extracting(com.captainq.coach.live.dto.QaReportHistoryItem::round)
                .containsExactly(35, 34);
        assertThat(service.history(7L)).extracting(com.captainq.coach.live.dto.QaReportHistoryItem::talkId)
                .containsExactly("t2", "t1");
    }

    @Test
    void 고른_지난_연습은_저장한_리포트를_그대로_돌려줌_다른_제안의_번호면_404() {
        when(qaReportStore.findReport(7L, 11L)).thenReturn(Optional.of(READY));
        when(qaReportStore.findReport(7L, 99L)).thenReturn(Optional.empty());

        QaReportResponse saved = service.getSaved(7L, 11L);

        assertThat(saved.status()).isEqualTo(QaReportResponse.Status.READY);
        assertThat(saved.report().practice()).isEqualTo(2);
        assertThatThrownBy(() -> service.getSaved(7L, 99L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.QA_REPORT_NOT_FOUND);
        verify(qaTalkClient, never()).fetchReport(anyString()); // 지난 연습은 Q&A 서버에 묻지 않음
    }
}
