package com.captainq.coach.live;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.live.QaTalkClient.QaResult;
import com.captainq.coach.live.QaTalkClient.QaTicket;
import com.captainq.coach.live.dto.QaTicketResponse;
import com.captainq.coach.script.ScriptService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.InOrder;
import tools.jackson.databind.json.JsonMapper;

import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;

// 질의응답 음성 접속권: 마지막으로 분석이 끝난 회차의 발표로 Q&A 접속권을 받고, Q&A가 발표를 모르면 리포트로 다시 만듦
class QaTicketServiceTest {

    private static final String REPORT = "{\"transcript\": [{\"start\": 0.5, \"end\": 3.0, \"text\": \"안녕하세요.\"},"
            + " {\"start\": 3.2, \"end\": 6.0, \"text\": \"발표를 시작하겠습니다.\"}], \"qa_materials\": [{\"key\": \"rfp-1\"}]}";

    private final LiveSessionService liveSessionService = mock(LiveSessionService.class);
    private final LiveQaRelay liveQaRelay = mock(LiveQaRelay.class);
    private final QaTalkClient qaTalkClient = mock(QaTalkClient.class);
    private final ScriptService scriptService = mock(ScriptService.class);
    private final QaTicketService service = new QaTicketService(liveSessionService, liveQaRelay, qaTalkClient,
            JsonMapper.builder().build(), scriptService);

    @BeforeEach
    void setUp() {
        when(qaTalkClient.isEnabled()).thenReturn(true);
        when(liveSessionService.findLatestDoneTalk(7L))
                .thenReturn(Optional.of(new LiveSessionService.QaTalkSource(5L, "abc123", REPORT)));
    }

    @Test
    void 마지막으로_분석이_끝난_회차의_발표로_접속권을_받아_그대로_넘김() {
        when(qaTalkClient.requestTicket("abc123")).thenReturn(new QaTicket(QaResult.OK, "t-1", 120));

        QaTicketResponse response = service.issue(7L);

        assertThat(response).isEqualTo(new QaTicketResponse("t-1", 120));
        verify(liveQaRelay, never()).startTalk(7L, "abc123");
        // 녹화 끝의 최종 전사가 안 갔을 수 있어 리포트 전사로 한 번 (이미 끝났으면 Q&A가 무시·거절, #157 인서 님 1)
        verify(qaTalkClient).sendEnd(eq("abc123"), eq("안녕하세요. 발표를 시작하겠습니다."), eq(0), eq(0), anyInt());
        // 분석 뒤 보낸 발표 미흡 지적이 최종 전사보다 먼저 가서 문장을 못 찾았을 수 있어 한 번 더 (#300)
        verify(liveQaRelay).sendFindings("abc123", REPORT);
    }

    @Test
    void 발표_미흡_지적_다시_보내기가_예외여도_접속권은_넘김() {
        when(qaTalkClient.requestTicket("abc123")).thenReturn(new QaTicket(QaResult.OK, "t-1", 120));
        doThrow(new IllegalStateException("깨진 리포트")).when(liveQaRelay).sendFindings(anyString(), anyString());

        assertThat(service.issue(7L)).isEqualTo(new QaTicketResponse("t-1", 120));
    }

    @Test
    void 최종_전사_한_번_더_보내기가_실패하거나_예외여도_접속권은_넘김() { // 녹화 끝 때 이미 갔을 수 있어 막지 않음 (#167 인서 님 3)
        when(qaTalkClient.requestTicket("abc123")).thenReturn(new QaTicket(QaResult.OK, "t-1", 120));
        when(qaTalkClient.sendEnd(anyString(), anyString(), anyInt(), anyInt(), anyInt()))
                .thenReturn(QaResult.FAILED)
                .thenThrow(new IllegalStateException("연결 끊김"));

        assertThat(service.issue(7L)).isEqualTo(new QaTicketResponse("t-1", 120));
        assertThat(service.issue(7L)).isEqualTo(new QaTicketResponse("t-1", 120));
    }

    @Test
    void Q_A가_발표를_모르면_리포트로_다시_만든_뒤_다시_받음() { // 다시 켜짐·6시간 지남·올린 영상
        when(qaTalkClient.requestTicket("abc123"))
                .thenReturn(new QaTicket(QaResult.UNKNOWN_TALK, null, null), new QaTicket(QaResult.OK, "t-2", 120));
        when(liveQaRelay.startTalk(7L, "abc123")).thenReturn(QaResult.OK);
        when(qaTalkClient.sendEnd(anyString(), anyString(), anyInt(), anyInt(), anyInt())).thenReturn(QaResult.OK);

        QaTicketResponse response = service.issue(7L);

        assertThat(response.ticket()).isEqualTo("t-2");
        InOrder order = inOrder(liveQaRelay, qaTalkClient);
        order.verify(liveQaRelay).startTalk(7L, "abc123"); // 시작 + 문서 재료
        order.verify(qaTalkClient).sendEnd(eq("abc123"), eq("안녕하세요. 발표를 시작하겠습니다."), eq(0), eq(0), anyInt());
        order.verify(liveQaRelay).sendReportMaterials("abc123", REPORT);
        order.verify(qaTalkClient).requestTicket("abc123");
    }

    @Test
    void 제안서가_없어_Q_A가_시작을_안_받으면_제안서를_올리라고_안내() {
        when(qaTalkClient.requestTicket("abc123")).thenReturn(new QaTicket(QaResult.UNKNOWN_TALK, null, null));
        when(liveQaRelay.startTalk(7L, "abc123")).thenReturn(QaResult.NO_PROPOSAL);

        assertThatThrownBy(() -> service.issue(7L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.QA_NEEDS_PROPOSAL);
    }

    @Test
    void 분석이_끝난_회차도_분석_중인_회차도_없으면_409() {
        when(liveSessionService.findLatestDoneTalk(7L)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.issue(7L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.QA_TALK_NOT_READY);
    }

    // ── 첫 리허설을 분석하는 중 (12/3) ──

    @Test
    void 분석_중인_실시간_발표는_녹화_때_만든_Q_A_발표로_접속권만() {
        when(liveSessionService.findLatestDoneTalk(7L)).thenReturn(Optional.empty());
        when(liveSessionService.findLatestAnalyzingTalk(7L))
                .thenReturn(Optional.of(new LiveSessionService.QaTalkSource(9L, "live-9", null)));
        when(qaTalkClient.requestTicket("live-9")).thenReturn(new QaTicket(QaResult.OK, "tk", 60));

        assertThat(service.issue(7L).ticket()).isEqualTo("tk");
        verify(liveQaRelay, never()).startTalk(any(), any());
    }

    @Test
    void 분석_중인_올린_영상은_발표_대본으로_Q_A_발표를_만들고_접속권() {
        when(liveSessionService.findLatestDoneTalk(7L)).thenReturn(Optional.empty());
        when(liveSessionService.findLatestAnalyzingTalk(7L))
                .thenReturn(Optional.of(new LiveSessionService.QaTalkSource(9L, "attempt-9", null)));
        when(qaTalkClient.requestTicket("attempt-9"))
                .thenReturn(new QaTicket(QaResult.UNKNOWN_TALK, null, null))
                .thenReturn(new QaTicket(QaResult.OK, "tk", 60));
        when(scriptService.findForEngine(7L)).thenReturn(Optional.of("[슬라이드 1]\n안녕하세요"));
        when(liveQaRelay.startTalk(7L, "attempt-9")).thenReturn(QaResult.OK);
        when(qaTalkClient.sendEnd("attempt-9", "[슬라이드 1]\n안녕하세요", 0, 0, 2)).thenReturn(QaResult.OK);

        assertThat(service.issue(7L).ticket()).isEqualTo("tk");
    }

    @Test
    void 분석_중인데_발표_대본도_없으면_409() {
        when(liveSessionService.findLatestDoneTalk(7L)).thenReturn(Optional.empty());
        when(liveSessionService.findLatestAnalyzingTalk(7L))
                .thenReturn(Optional.of(new LiveSessionService.QaTalkSource(9L, "attempt-9", null)));
        when(qaTalkClient.requestTicket("attempt-9")).thenReturn(new QaTicket(QaResult.UNKNOWN_TALK, null, null));
        when(scriptService.findForEngine(7L)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.issue(7L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.QA_TALK_NOT_READY);
        verify(liveQaRelay, never()).startTalk(any(), any());
    }

    @Test
    void Q_A_서버가_없거나_안_닿으면_503() {
        when(qaTalkClient.requestTicket("abc123")).thenReturn(new QaTicket(QaResult.FAILED, null, null));

        assertThatThrownBy(() -> service.issue(7L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.QA_UNAVAILABLE);

        when(qaTalkClient.isEnabled()).thenReturn(false);
        assertThatThrownBy(() -> service.issue(7L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.QA_UNAVAILABLE);
    }
}
