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
import com.captainq.coach.live.QaTalkClient.QaResult;
import com.captainq.coach.live.dto.LiveSessionResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.Executor;
import java.util.concurrent.Executors;

/**
 * 녹화 중 실시간 받아쓰기를 꼬리질문(Q&A)으로 이어 줌 (12/1 시훈 님, ai/qa-lab/docs/QA_SERVICE_API.md).
 * 화면(음성 조각) → 백엔드 → 엔진 받아쓰기 → 백엔드 → Q&A. 겹친 2.5초 정리와 문장 확정은 엔진이 함 (#154).
 * Q&A 순서: 녹화 시작 직후 /api/talk/start(RFP·제안서 글) → 조각마다 새로 확정된 글 /api/talk/chunk → 녹화 끝 /api/talk/end.
 * 엔진·Q&A 호출은 트랜잭션 밖 (컨벤션 6절), 저장은 LiveSessionService의 짧은 트랜잭션.
 * 음성·전사 글은 저장하지 않고 로그에도 안 남김 (보안 가이드 7절). 숫자(조각 수·걸린 시간)만 로그
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class LiveQaRelay {

    private static final int BYTES_PER_SECOND = 16_000 * 2;     // 16kHz 모노 PCM16 (엔진과 같은 모양)
    private static final int MIN_BYTES = 6_400;                 // 0.2초 (엔진 하한)
    private static final int MAX_BYTES = 34 * BYTES_PER_SECOND; // 34초 = 조각 30초 + 겹침 2.5초 + 여유 (엔진 상한)
    // 보내기 시도 횟수: 시작·끝은 꼭 가야 해서 여러 번, 조각은 발표 중 응답을 늦추지 않게 한 번 더만 (못 보낸 글은 다음 조각 때 같이 감)
    private static final int START_ATTEMPTS = 4;
    private static final int END_ATTEMPTS = 3;
    private static final int CHUNK_ATTEMPTS = 2;
    private static final int MATERIALS_ATTEMPTS = 2;
    // Q&A 보내기는 뒤에서: 녹화 시작(엔진 발표 건 맞추기에 몇 초)·조각 응답을 늦추지 않게.
    // 조각 응답이 늦으면 화면 대기열이 밀려 조각을 건너뜀 (엔진 화면 규칙: 대기 6개 넘으면 건너뜀, #157 인서 님 7)
    private static final Executor BACKGROUND = Executors.newVirtualThreadPerTaskExecutor();

    private final EngineClient engineClient;
    private final LiveSessionService liveSessionService;
    private final QaTalkClient qaTalkClient;
    private final EngineProjectLinker engineProjectLinker;
    private final KeyMessageService keyMessageService;
    private final JsonMapper jsonMapper;

    Executor background = BACKGROUND; // 시험에서는 바로 실행으로 바꿈
    // 같은 발표의 조각 글 보내기는 한 줄로: 앞 보내기가 넘긴 위치를 앞으로 옮긴 뒤에 다음 보내기가 그 위치를 읽게 (글이 두 번 안 가게)
    private final Map<String, Object> sendLocks = new ConcurrentHashMap<>();

    /**
     * 녹화 시작: 엔진 받아쓰기 세션을 열고 저장. 화면은 받은 liveId로 조각을 보내고, 분석 올릴 때 timeline.live_caption.live_id에 넣음.
     * 그 직후 뒤에서 Q&A 시작을 알림 (조각보다 먼저여야 함 — 시작 전 조각의 글은 넘긴 위치가 그대로라 시작 뒤 조각에서 같이 감)
     */
    public LiveSessionResponse open(Long proposalId) {
        liveSessionService.checkProposal(proposalId);
        String liveId = engineClient.openLiveSession();
        liveSessionService.open(proposalId, liveId);
        if (qaTalkClient.isEnabled()) {
            background.execute(() -> startQa(proposalId, liveId));
        }
        return new LiveSessionResponse(liveId);
    }

    /**
     * 음성 조각 하나: 엔진이 받아 적음 → 응답은 바로 하고, 새로 확정된 문장을 Q&A로 보내는 건 뒤에서 (sendConfirmedText).
     * 받아 적기가 실패하면 실패 수를 남기고 오류를 그대로 줌 (화면은 다음 조각을 계속 보내면 됨 — 엔진 화면과 같음)
     */
    public void receiveChunk(Long proposalId, String liveId, double offset, byte[] pcm) {
        if (pcm == null || pcm.length < MIN_BYTES || pcm.length > MAX_BYTES || pcm.length % 2 != 0
                || offset < 0 || offset > 3600) {
            throw new BusinessException(ErrorCode.LIVE_AUDIO_INVALID);
        }
        liveSessionService.checkOpen(proposalId, liveId);
        double end = offset + (double) pcm.length / BYTES_PER_SECOND;

        EngineLiveTranscript transcribed;
        try {
            transcribed = engineClient.transcribeLive(liveId, offset, pcm);
        } catch (BusinessException e) {
            liveSessionService.recordFailure(proposalId, liveId);
            throw e;
        }
        liveSessionService.recordChunk(proposalId, liveId, end);
        log.info("실시간 받아쓰기 조각: liveId={} offset={} sec={} engineMs={}", liveId, Math.round(offset),
                Math.round(end - offset), transcribed.ms());
        if (qaTalkClient.isEnabled()) {
            background.execute(() -> sendConfirmedText(proposalId, liveId));
        }
    }

    /**
     * 녹화 끝 (화면이 마지막 조각 응답까지 받은 뒤): 엔진에서 최종 전사 전체를 꺼내 Q&A로 바로 넘김 (영상 업로드·분석을 기다리지 않음).
     * skippedChunks = 화면이 밀려서 안 보낸 조각 수. 실패·건너뛴 조각이 있으면 Q&A는 "발표에서 빠뜨렸다" 질문을 안 만듦.
     * 누락 확인(은주 님): missing이 비었는지, received_until이 녹화 길이와 맞는지 로그로 봄.
     * 꺼내기가 실패하면 끝내지 않고 오류를 줌 → 화면이 다시 부를 수 있음. 이미 끝낸 세션이면 다시 넘기지 않음
     */
    public void end(Long proposalId, String liveId, int skippedChunks) {
        long startedAt = System.currentTimeMillis();
        LiveSessionService.LiveState state = liveSessionService.checkOpen(proposalId, liveId);
        EngineLiveText transcript = engineClient.fetchLiveTranscript(liveId, 0, true);
        LiveSessionService.LiveEnd ended = liveSessionService.end(proposalId, liveId);
        sendLocks.remove(liveId); // 이 발표의 조각 보내기는 끝 (늦게 도는 보내기는 Q&A가 "이미 끝남"으로 거절)
        if (ended.alreadyEnded()) { // 동시에 두 번 누름
            return;
        }
        if (qaTalkClient.isEnabled() && (state.qaStarted() || startQaNow(proposalId, liveId))) { // 시작을 못 했으면 끝 전에 한 번 더
            String text = transcript.text() == null ? "" : transcript.text();
            QaResult result = qaTalkClient.sendEnd(liveId, text, ended.failedCount(), skippedChunks, END_ATTEMPTS);
            if (result == QaResult.UNKNOWN_TALK && startQaNow(proposalId, liveId)) { // Q&A가 다시 켜져 발표를 잊음
                qaTalkClient.sendEnd(liveId, text, ended.failedCount(), skippedChunks, END_ATTEMPTS);
            }
        }
        log.info("실시간 받아쓰기 끝: liveId={} chunks={} failed={} skipped={} recordedSec={} receivedUntil={}"
                        + " missing={} quiet={} lastChunkMs={} endMs={}", liveId, ended.chunkCount(), ended.failedCount(),
                skippedChunks, ended.recordedSec(), transcript.receivedUntil(),
                transcript.missing() == null ? 0 : transcript.missing().size(),
                transcript.quiet() == null ? 0 : transcript.quiet().size(), transcript.lastChunkMs(),
                System.currentTimeMillis() - startedAt);
    }

    // 분석 시작 때: timeline의 live_caption.live_id가 있으면 그 세션을 회차와 이어 둠 (리포트의 질문 재료를 같은 발표로 보내려고)
    public void linkAttempt(Long proposalId, JsonNode timeline, Long attemptId) {
        JsonNode liveId = timeline.path("live_caption").path("live_id");
        if (!liveId.isString() || liveId.asString().isBlank()) {
            return;
        }
        try {
            liveSessionService.linkAttempt(proposalId, liveId.asString(), attemptId);
        } catch (RuntimeException e) { // Q&A 연동은 부가 기능 — 분석 시작을 막지 않음
            log.warn("받아쓰기 세션을 회차와 잇지 못함: attemptId={} error={}", attemptId, e.getClass().getSimpleName());
        }
    }

    // 분석이 끝남: 리포트의 질문 재료(qa_materials, 형식 1.8)를 같은 발표로 Q&A에 보냄. 실시간 받아쓰기 없이 올린 영상이면 안 보냄
    public void sendQaMaterials(Long attemptId, String reportJson) {
        if (!qaTalkClient.isEnabled()) {
            return;
        }
        try {
            liveSessionService.findLiveIdForAttempt(attemptId).ifPresent(liveId -> {
                JsonNode materials = jsonMapper.readTree(reportJson).path("qa_materials");
                if (materials.isArray() && !materials.isEmpty()) {
                    qaTalkClient.sendQaMaterials(liveId, materials, MATERIALS_ATTEMPTS);
                }
            });
        } catch (RuntimeException e) { // 리포트 저장은 이미 끝남 — 여기서 실패해도 분석 결과에 영향 없게
            log.warn("질문 재료를 Q&A로 보내지 못함: attemptId={} error={}", attemptId, e.getClass().getSimpleName());
        }
    }

    // 뒤에서: Q&A 시작 → 문서끼리 질문 재료 (엔진 #150). 실패해도 녹화는 계속 (로그만)
    void startQa(Long proposalId, String liveId) {
        if (startQaNow(proposalId, liveId)) {
            sendDocumentQaMaterials(proposalId, liveId);
        }
    }

    /**
     * Q&A 시작: 엔진 발표 건을 최신 자료로 맞춘 뒤 RFP·제안서 글과 꼭 전달할 메시지로 /api/talk/start. 성공하면 세션에 표시.
     * 제안서 글이 없으면(Q&A 필수) 시작하지 않음 → 이 발표는 Q&A로 안 넘김
     */
    private boolean startQaNow(Long proposalId, String liveId) {
        try {
            String engineProjectId = engineProjectLinker.ensureProject(proposalId);
            EngineProjectTexts texts = engineClient.fetchProjectTexts(engineProjectId);
            var messages = keyMessageService.findForEngine(proposalId).stream().map(KeyMessage::getText).toList();
            QaResult result = qaTalkClient.start(liveId, texts.rfpText(), texts.proposalText(), messages, START_ATTEMPTS);
            if (result == QaResult.NO_PROPOSAL) {
                log.info("제안서 글이 없어 Q&A를 시작하지 않음: liveId={}", liveId);
            }
            if (result != QaResult.OK) {
                return false;
            }
            liveSessionService.markQaStarted(proposalId, liveId);
            return true;
        } catch (RuntimeException e) {
            log.warn("Q&A 시작을 알리지 못함: liveId={} error={}", liveId, e.getClass().getSimpleName());
            return false;
        }
    }

    // 발표 전 문서끼리 질문 재료 (RFP·제안서가 둘 다 있어야 재료가 나옴). 엔진 발표 건은 startQaNow에서 이미 맞춤
    private void sendDocumentQaMaterials(Long proposalId, String liveId) {
        try {
            String engineProjectId = engineProjectLinker.ensureProject(proposalId); // 방금 맞춰서 엔진에 다시 보내는 자료는 없음
            JsonNode materials = engineClient.fetchDocumentQaMaterials(engineProjectId);
            if (materials != null && materials.isArray() && !materials.isEmpty()) {
                qaTalkClient.sendQaMaterials(liveId, materials, MATERIALS_ATTEMPTS);
            }
        } catch (RuntimeException e) {
            log.warn("문서 질문 재료를 Q&A로 보내지 못함: liveId={} error={}", liveId, e.getClass().getSimpleName());
        }
    }

    /**
     * 뒤에서: 넘긴 위치(since) 뒤로 새로 확정된 문장을 꺼내 since~next_since 구간으로 Q&A에. 성공하면 넘긴 위치를 앞으로.
     * Q&A 시작 전이면 안 보냄 (위치가 그대로라 시작 뒤 조각에서 같이 감). 실패하면 그대로 → 다음 조각 때 그 글까지 붙여
     * (since가 같고 끝이 늘어난 구간으로) 보냄. Q&A가 다시 켜져 발표를 잊었으면(unknown_talk) 시작부터 다시 알리고 한 번 더.
     * 같은 발표는 한 줄로 (sendLocks): 위치를 읽고 옮기는 사이에 다른 보내기가 끼면 같은 글이 두 번 감
     */
    void sendConfirmedText(Long proposalId, String liveId) {
        synchronized (sendLocks.computeIfAbsent(liveId, key -> new Object())) {
            try {
                LiveSessionService.LiveState state = liveSessionService.currentState(proposalId, liveId);
                if (!state.qaStarted()) {
                    return;
                }
                double since = state.nextSince();
                EngineLiveText confirmed = engineClient.fetchLiveTranscript(liveId, since, false);
                if (confirmed.text() == null || confirmed.text().isBlank() || confirmed.nextSince() == null) {
                    return;
                }
                QaResult result = qaTalkClient.sendChunk(liveId, confirmed.text(), since, confirmed.nextSince(), CHUNK_ATTEMPTS);
                if (result == QaResult.UNKNOWN_TALK && startQaNow(proposalId, liveId)) {
                    result = qaTalkClient.sendChunk(liveId, confirmed.text(), since, confirmed.nextSince(), CHUNK_ATTEMPTS);
                }
                // REJECTED(같은 구간이 다른 글·이미 끝남 등)는 다시 보내도 같아서 넘긴 것으로 침 — 같은 글을 끝없이 다시 보내지 않게
                if (result == QaResult.OK || result == QaResult.REJECTED) {
                    liveSessionService.markSent(proposalId, liveId, confirmed.nextSince());
                }
            } catch (RuntimeException e) { // 뒤에서 도는 일이라 던질 곳이 없음 — 다음 조각 때 이어서
                log.warn("조각 글을 Q&A로 보내지 못함 (다음 조각 때 이어서): liveId={} error={}", liveId,
                        e instanceof BusinessException be ? be.getErrorCode() : e.getClass().getSimpleName());
            }
        }
    }
}
