package com.captainq.coach.live;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.live.QaTalkClient.QaResult;
import com.captainq.coach.live.QaTalkClient.QaTicket;
import com.captainq.coach.live.dto.QaTicketResponse;
import com.captainq.coach.script.ScriptService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.util.Optional;

/**
 * 질의응답(음성 문답) 화면의 일회용 접속권 (12/1 지원 님). 화면은 제안 단위라 talk_id를 모름 →
 * 마지막으로 분석이 끝난 회차의 발표를 골라 Q&A POST /api/talk/{talk_id}/ticket을 대신 부름 (서버 토큰은 백엔드에만).
 * 발표(talk_id): 녹화로 한 회차면 실시간 받아쓰기 세션 번호(liveId), 영상을 올린 회차면 "attempt-{회차 id}".
 * Q&A가 발표를 모르면(409 unknown_talk — 다시 켜짐·6시간 지남·올린 영상이라 처음부터 없음) 리포트로 다시 만듦:
 * start(RFP·제안서) → 문서 재료 → end(리포트 전사) → 리포트 재료(질문 재료·발표 미흡 지적) → 접속권 다시. 엔진·Q&A 호출이라 트랜잭션 밖
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class QaTicketService {

    private final LiveSessionService liveSessionService;
    private final LiveQaRelay liveQaRelay;
    private final QaTalkClient qaTalkClient;
    private final JsonMapper jsonMapper;
    private final ScriptService scriptService; // 분석 중에 Q&A 발표를 발표 대본으로 만들 때

    public QaTicketResponse issue(Long proposalId) {
        liveSessionService.checkProposal(proposalId);
        if (!qaTalkClient.isEnabled()) {
            throw new BusinessException(ErrorCode.QA_UNAVAILABLE);
        }
        Optional<LiveSessionService.QaTalkSource> done = liveSessionService.findLatestDoneTalk(proposalId);
        if (done.isEmpty()) {
            return issueWhileAnalyzing(proposalId); // 첫 리허설을 분석하는 중 (12/3)
        }
        LiveSessionService.QaTalkSource source = done.get();

        QaTicket ticket = qaTalkClient.requestTicket(source.talkId());
        if (ticket.result() == QaResult.UNKNOWN_TALK) {
            rebuildTalk(proposalId, source);
            ticket = qaTalkClient.requestTicket(source.talkId());
        } else if (ticket.result() == QaResult.OK) {
            ensureEnded(source);
        }
        if (ticket.result() != QaResult.OK) {
            throw new BusinessException(ErrorCode.QA_UNAVAILABLE);
        }
        return new QaTicketResponse(ticket.ticket(), ticket.expiresIn());
    }

    /**
     * 끝난 회차가 없고 첫 리허설을 분석하는 중일 때 (12/3 인서 님: 리포트를 만드는 동안에도 질의응답을 열어 둠).
     * - 실시간 발표: 녹화하면서 Q&A가 이미 발표(받아쓰기 조각·끝)를 받아서 그 발표로 접속권만 받음
     * - 영상 올리기 · Q&A가 발표를 모름: 아직 받아쓴 글이 없으니 발표 대본(스크립트)을 최종 전사로 넘겨 발표를 만듦.
     *   대본도 없으면 예전처럼 QA_TALK_NOT_READY (분석이 끝나야 함)
     * ※ 이렇게 대본으로 만든 발표는 분석이 끝난 뒤에도 그대로라(Q&A는 끝난 발표의 전사를 바꾸지 않음) 그 회차의 질문은 대본 기준.
     *   다음 회차부터는 리포트 전사로 만듦
     */
    private QaTicketResponse issueWhileAnalyzing(Long proposalId) {
        LiveSessionService.QaTalkSource source = liveSessionService.findLatestAnalyzingTalk(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.QA_TALK_NOT_READY));
        QaTicket ticket = qaTalkClient.requestTicket(source.talkId());
        if (ticket.result() == QaResult.UNKNOWN_TALK) {
            String script = scriptService.findForEngine(proposalId).filter(text -> !text.isBlank())
                    .orElseThrow(() -> new BusinessException(ErrorCode.QA_TALK_NOT_READY));
            QaResult started = liveQaRelay.startTalk(proposalId, source.talkId());
            if (started == QaResult.NO_PROPOSAL) {
                throw new BusinessException(ErrorCode.QA_NEEDS_PROPOSAL);
            }
            if (started != QaResult.OK) {
                throw new BusinessException(ErrorCode.QA_UNAVAILABLE);
            }
            QaResult ended = qaTalkClient.sendEnd(source.talkId(), script, 0, 0, 2);
            if (ended != QaResult.OK && ended != QaResult.REJECTED) {
                throw new BusinessException(ErrorCode.QA_UNAVAILABLE);
            }
            log.info("분석 중이라 Q&A 발표를 발표 대본으로 만듦: proposalId={} attemptId={}", proposalId, source.attemptId());
            ticket = qaTalkClient.requestTicket(source.talkId());
        }
        if (ticket.result() != QaResult.OK) {
            throw new BusinessException(ErrorCode.QA_UNAVAILABLE);
        }
        return new QaTicketResponse(ticket.ticket(), ticket.expiresIn());
    }

    // Q&A에 이 발표가 없음 → 리포트로 다시 만듦. 제안서가 없으면 Q&A가 시작을 안 받아서 그 안내로 (QA_NEEDS_PROPOSAL)
    private void rebuildTalk(Long proposalId, LiveSessionService.QaTalkSource source) {
        QaResult started = liveQaRelay.startTalk(proposalId, source.talkId());
        if (started == QaResult.NO_PROPOSAL) {
            throw new BusinessException(ErrorCode.QA_NEEDS_PROPOSAL);
        }
        if (started != QaResult.OK) {
            throw new BusinessException(ErrorCode.QA_UNAVAILABLE);
        }
        QaResult ended = qaTalkClient.sendEnd(source.talkId(), reportTranscript(source.reportJson()), 0, 0, 2);
        if (ended != QaResult.OK && ended != QaResult.REJECTED) {
            throw new BusinessException(ErrorCode.QA_UNAVAILABLE);
        }
        liveQaRelay.sendReportMaterials(source.talkId(), source.reportJson());
        log.info("Q&A 발표를 리포트로 다시 만듦: proposalId={} attemptId={}", proposalId, source.attemptId());
    }

    /**
     * Q&A가 발표는 알지만 녹화 끝의 최종 전사가 끝내 안 갔을 수 있음(뒤에서 다시 보내다 그만둠) → 리포트 전사로 한 번 보내 둠.
     * 이미 끝난 발표면 Q&A가 같은 글은 무시하고 다른 글은 ended로 거절해서 부작용 없음 (#157 인서 님 1). 실패해도 접속권은 그대로 줌
     */
    private void ensureEnded(LiveSessionService.QaTalkSource source) {
        try {
            qaTalkClient.sendEnd(source.talkId(), reportTranscript(source.reportJson()), 0, 0, 1);
        } catch (RuntimeException e) {
            log.warn("접속권 전에 최종 전사를 보내지 못함: attemptId={} error={}", source.attemptId(), e.getClass().getSimpleName());
        }
        // 분석 뒤 보낸 발표 미흡 지적이 최종 전사보다 먼저 가서 문장을 못 찾았을 수 있음 → 한 번 더 (Q&A가 이미 받은 지적은 거름, #300)
        try {
            liveQaRelay.sendFindings(source.talkId(), source.reportJson());
        } catch (RuntimeException e) {
            log.warn("접속권 전에 발표 미흡 지적을 보내지 못함: attemptId={} error={}", source.attemptId(), e.getClass().getSimpleName());
        }
    }

    // 리포트 전사(transcript[] = 문장마다 {start, end, text})를 글 한 덩어리로
    private String reportTranscript(String reportJson) {
        StringBuilder text = new StringBuilder();
        for (JsonNode sentence : jsonMapper.readTree(reportJson).path("transcript")) {
            String piece = sentence.path("text").asString("").strip();
            if (piece.isEmpty()) {
                continue;
            }
            if (!text.isEmpty()) {
                text.append(' ');
            }
            text.append(piece);
        }
        return text.toString();
    }
}
