package com.captainq.coach.live;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.live.QaTalkClient.QaReply;
import com.captainq.coach.live.QaTalkClient.QaResult;
import com.captainq.coach.live.dto.QaNextRoundRequest;
import com.captainq.coach.live.dto.QaReportHistoryItem;
import com.captainq.coach.live.dto.QaReportResponse;
import com.captainq.coach.live.dto.QaReportView;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.time.LocalDateTime;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

/**
 * 질의응답 리포트 (Q&A 서버 #188 중계). 화면은 제안 단위라 talk_id를 모름 → 접속권(QaTicketService)과 같은 발표를 고름:
 * 마지막으로 분석이 끝난 회차의 발표. Q&A 서버는 리포트·다시 출제 기록(review_state)을 메모리에만 둬서
 * 받을 때마다 DB에 남기고(QaReportStore), 새 발표를 시작할 때 기록을 돌려줌(LiveQaRelay.startTalk → reviewStateFor).
 * Q&A 호출이라 트랜잭션 밖. 리포트·질문 글은 로그에 안 남김
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class QaReportService {

    private static final ZoneId SEOUL = ZoneId.of("Asia/Seoul");

    private final LiveSessionService liveSessionService;
    private final QaTalkClient qaTalkClient;
    private final QaReportStore qaReportStore;
    private final JsonMapper jsonMapper;

    /**
     * 리포트 탭: Q&A 서버의 마지막 연습 리포트. 다 만들었으면 저장하고 그대로, 채점 중이면 GRADING(화면이 1~2초 뒤 다시).
     * Q&A 서버가 리포트를 모르면(다시 켜짐·끝난 연습 없음·연결 실패) 저장해 둔 마지막 리포트, 그것도 없으면 NONE
     */
    public QaReportResponse getLatest(Long proposalId) {
        liveSessionService.checkProposal(proposalId);
        Optional<QaReportResponse> live = fetchAndSave(proposalId);
        if (live.isPresent()) {
            return live.get();
        }
        return qaReportStore.findLatestReport(proposalId)
                .map(json -> QaReportResponse.ready(parse(json)))
                .orElseGet(() -> QaReportResponse.of(QaReportResponse.Status.NONE));
    }

    public QaReportResponse getPractice(Long proposalId, String talkId, int practice) {
        liveSessionService.checkProposal(proposalId);
        if (!talkId.matches("[a-zA-Z0-9_-]{1,64}") || practice < 1) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        if (!liveSessionService.ownsDoneTalk(proposalId, talkId)) {
            // 발표를 다시 분석 중이어도 이 제안에 이미 저장한 해당 회차는 열 수 있다.
            return savedPractice(proposalId, talkId, practice)
                    .orElseGet(() -> QaReportResponse.of(QaReportResponse.Status.NONE));
        }

        QaReply reply = qaTalkClient.fetchReport(talkId, practice);
        if (reply.result() == QaResult.OK) {
            JsonNode body = reply.body();
            if (body.path("practice").asInt(0) != practice || !talkId.equals(body.path("talk_id").asString(""))) {
                throw new BusinessException(ErrorCode.QA_UNAVAILABLE);
            }
            return readReport(proposalId, talkId, body, true);
        }
        Optional<QaReportResponse> saved = savedPractice(proposalId, talkId, practice);
        if (saved.isPresent()) return saved.get();
        if (reply.result() == QaResult.NO_REPORT || reply.result() == QaResult.UNKNOWN_TALK) {
            return QaReportResponse.of(QaReportResponse.Status.NONE);
        }
        throw new BusinessException(ErrorCode.QA_UNAVAILABLE);
    }

    private Optional<QaReportResponse> savedPractice(Long proposalId, String talkId, int practice) {
        return qaReportStore.findReport(proposalId, talkId, practice)
                .map(json -> QaReportResponse.ready(parse(json)));
    }

    /**
     * 리포트 탭의 연습 고르기: 저장해 둔 연습 리포트들 (최근 것부터, 30개까지). 날짜는 연습이 끝난 시각(한국 시간).
     * 마지막 연습은 리포트 탭을 열 때(getLatest) 저장되니, 화면은 getLatest를 받은 뒤 이 목록을 받음
     */
    public List<QaReportHistoryItem> history(Long proposalId) {
        liveSessionService.checkProposal(proposalId);
        List<QaReport> recent = qaReportStore.findRecentReports(proposalId); // 최근 것부터, 최대 30개
        // 몇 회차인지: 전체 연습 수에서 거꾸로 셈 (목록이 30개로 잘려도 맨 위가 전체 수와 같게)
        long total = qaReportStore.countReports(proposalId);
        List<QaReportHistoryItem> items = new ArrayList<>();
        for (int i = 0; i < recent.size(); i++) {
            QaReport report = recent.get(i);
            int round = (int) Math.max(total - i, recent.size() - i);
            items.add(new QaReportHistoryItem(report.getId(), report.getPractice(), practicedAt(report), round,
                    report.getTalkId()));
        }
        return items;
    }

    // 고른 지난 연습의 리포트 (저장해 둔 것 그대로). 다른 제안의 번호면 없는 것처럼 404
    public QaReportResponse getSaved(Long proposalId, Long reportId) {
        liveSessionService.checkProposal(proposalId);
        String json = qaReportStore.findReport(proposalId, reportId)
                .orElseThrow(() -> new BusinessException(ErrorCode.QA_REPORT_NOT_FOUND));
        return QaReportResponse.ready(parse(json));
    }

    // 리포트의 practiced_at(UTC, 예 "2026-12-02T07:21:03+00:00") → 한국 시간. 없거나 못 읽으면 저장한 시각
    private LocalDateTime practicedAt(QaReport report) {
        try {
            JsonNode root = jsonMapper.readTree(report.getReportJson());
            JsonNode at = root.hasNonNull("practiced_at") ? root.get("practiced_at") : root.path("practicedAt");
            if (at.isString()) {
                return OffsetDateTime.parse(at.asString()).atZoneSameInstant(SEOUL).toLocalDateTime();
            }
        } catch (JacksonException | DateTimeParseException e) {
            log.info("질의응답 리포트의 연습 시각을 읽지 못해 저장 시각으로: reportId={}", report.getId());
        }
        return report.getCreatedAt();
    }

    /**
     * 리포트의 + 버튼: 다음 연습에 질문 넣기·빼기. 바뀐 다시 출제 기록도 저장 (안 하면 다시 켜질 때 고른 게 사라짐).
     * Q&A 서버가 발표를 잊었으면(다시 켜짐) 고를 곳이 없음 → 연습을 다시 시작하면 발표가 다시 만들어지며 기록이 돌아감
     */
    public QaReportView.ComingBack nextRound(Long proposalId, QaNextRoundRequest request) {
        liveSessionService.checkProposal(proposalId);
        LiveSessionService.QaTalkSource source = liveSessionService.findCurrentTalk(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.QA_TALK_NOT_READY));
        QaReply reply = qaTalkClient.nextRound(source.talkId(), request.addOrEmpty(), request.removeOrEmpty());
        if (reply.result() == QaResult.UNKNOWN_TALK) {
            throw new BusinessException(ErrorCode.QA_TALK_GONE);
        }
        if (reply.result() != QaResult.OK) {
            throw new BusinessException(ErrorCode.QA_UNAVAILABLE);
        }
        if (!saveReviewState(proposalId, source.talkId(), reply.body().path("review_state"))) {
            throw new BusinessException(ErrorCode.QA_TALK_CHANGED);
        }
        return jsonMapper.treeToValue(reply.body().path("coming_back"), QaReportView.ComingBack.class);
    }

    /**
     * 새 발표를 Q&A에 시작할 때 넘길 다시 출제 기록 (LiveQaRelay.startTalk). 먼저 지난 발표의 최신 기록을 받아 둠 —
     * 연습 뒤 리포트를 안 열고 새로 녹화했으면 마지막 연습 기록이 아직 DB에 없어서. 받기가 실패해도 저장된 기록으로 (녹화는 계속)
     */
    public Optional<JsonNode> reviewStateFor(Long proposalId) {
        try {
            fetchAndSave(proposalId);
        } catch (RuntimeException e) {
            log.warn("새 발표 전에 지난 연습 기록을 받지 못함 (저장된 기록으로): proposalId={} error={}",
                    proposalId, e.getClass().getSimpleName());
        }
        return qaReportStore.findReviewState(proposalId).map(jsonMapper::readTree);
    }

    // 마지막 발표의 리포트를 받아 봄. 다 만든 것이면 리포트·기록을 저장. Q&A가 줄 게 없으면 빈 Optional (→ 저장해 둔 것으로)
    private Optional<QaReportResponse> fetchAndSave(Long proposalId) {
        Optional<LiveSessionService.QaTalkSource> source = liveSessionService.findCurrentTalk(proposalId);
        if (source.isEmpty()) {
            return Optional.empty();
        }
        String talkId = source.get().talkId();
        QaReply reply = qaTalkClient.fetchReport(talkId);
        if (reply.result() != QaResult.OK) { // NO_REPORT · UNKNOWN_TALK · FAILED · DISABLED → 저장해 둔 것
            return Optional.empty();
        }
        return Optional.of(readReport(proposalId, talkId, reply.body(), false));
    }

    private QaReportResponse readReport(Long proposalId, String talkId, JsonNode body, boolean checkCurrentTalk) {
        String status = body.path("status").isString() ? body.path("status").asString() : "";
        if ("grading".equals(status) || "finalizing".equals(status)) {
            return QaReportResponse.of(QaReportResponse.Status.GRADING);
        }
        if (!"ready".equals(status)) {
            log.info("Q&A가 마지막 연습 리포트를 만들지 못함: proposalId={} talkId={} status={}", proposalId, talkId, status);
            return QaReportResponse.of(QaReportResponse.Status.FAILED);
        }
        int practice = body.path("practice").asInt(0);
        saveReport(proposalId, talkId, practice, body);
        // 과거 발표의 리포트를 열어도 현재 발표의 다시 출제 목록을 덮지 않는다.
        if (!checkCurrentTalk || liveSessionService.findCurrentTalk(proposalId)
                .map(source -> talkId.equals(source.talkId())).orElse(false)) {
            saveReviewState(proposalId, talkId, body.path("review_state"));
        }
        return QaReportResponse.ready(jsonMapper.treeToValue(body, QaReportView.class));
    }

    private void saveReport(Long proposalId, String talkId, int practice, JsonNode body) {
        try {
            qaReportStore.saveReport(proposalId, talkId, practice, jsonMapper.writeValueAsString(body));
        } catch (DataIntegrityViolationException e) { // 같은 리포트를 동시에 처음 저장 → 다른 요청이 이미 저장함
            log.info("같은 질의응답 리포트를 다른 요청이 먼저 저장함: proposalId={} practice={}", proposalId, practice);
        }
    }

    private boolean saveReviewState(Long proposalId, String talkId, JsonNode state) {
        if (state == null || !state.isObject()) { // 이 칸이 없으면 지난 기록을 지우지 않음
            return true;
        }
        try {
            return qaReportStore.saveReviewState(proposalId, talkId, jsonMapper.writeValueAsString(state));
        } catch (DataIntegrityViolationException e) {
            log.info("다시 출제 기록을 다른 요청이 먼저 저장함: proposalId={}", proposalId);
            return true;
        }
    }

    private QaReportView parse(String json) {
        try {
            return jsonMapper.readValue(json, QaReportView.class);
        } catch (JacksonException e) {
            log.warn("저장한 질의응답 리포트를 읽지 못함: error={}", e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.QA_UNAVAILABLE);
        }
    }
}
