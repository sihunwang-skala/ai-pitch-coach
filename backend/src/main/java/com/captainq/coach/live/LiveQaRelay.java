package com.captainq.coach.live;

import com.captainq.coach.attempt.EngineProjectLinker;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineLiveText;
import com.captainq.coach.engine.dto.EngineLiveTranscript;
import com.captainq.coach.engine.dto.EngineProjectTexts;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.live.dto.LiveSessionResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.util.concurrent.Executor;
import java.util.concurrent.Executors;

/**
 * 녹화 중 실시간 받아쓰기를 Q&A로 이어 줌 (12/1 시훈 님): 화면(음성 조각) → 백엔드 → 엔진 받아쓰기 → 백엔드 → Q&A
 * 겹친 2.5초 정리와 문장 확정은 엔진이 함 (#154): 조각을 넘긴 뒤 "since 뒤로 새로 확정된 문장"을 꺼내 Q&A로 넘김.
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
    // 녹화 시작 응답을 늦추지 않으려고 문서 질문 재료는 따로 보냄 (엔진 발표 건 맞추기에 자료 보내기가 끼면 몇 초 걸림)
    private static final Executor BACKGROUND = Executors.newVirtualThreadPerTaskExecutor();

    private final EngineClient engineClient;
    private final LiveSessionService liveSessionService;
    private final QaTalkClient qaTalkClient;
    private final EngineProjectLinker engineProjectLinker;
    private final JsonMapper jsonMapper;

    /**
     * 녹화 시작: 엔진 받아쓰기 세션을 열고 저장. 화면은 받은 liveId로 조각을 보내고, 분석 올릴 때 timeline.live_caption.live_id에 넣음.
     * Q&A에는 조각보다 먼저 시작(/api/talk/start, RFP·제안서 글)을 알리고 문서끼리 질문 재료(엔진 #150)를 보냄 —
     * 엔진 발표 건 맞추기(자료 보내기)에 몇 초 걸릴 수 있어 뒤에서 함. 첫 조각(15초 뒤)보다 늦으면 그 글은 시작 뒤 조각과 같이 감
     */
    public LiveSessionResponse open(Long proposalId) {
        liveSessionService.checkProposal(proposalId);
        String liveId = engineClient.openLiveSession();
        liveSessionService.open(proposalId, liveId);
        if (qaTalkClient.isEnabled()) {
            BACKGROUND.execute(() -> startQa(proposalId, liveId));
        }
        return new LiveSessionResponse(liveId);
    }

    /**
     * 음성 조각 하나: 엔진이 받아 적음 → (Q&A 시작을 알렸으면) 넘긴 위치 뒤로 새로 확정된 문장을 seq 번호로 Q&A에.
     * 받아 적기가 실패하면 실패 수를 남기고 오류를 그대로 줌 (화면은 다음 조각을 계속 보내면 됨 — 엔진 화면과 같음).
     * 글 꺼내기·Q&A 보내기가 실패하면 넘긴 위치·번호를 그대로 둠 → 다음 조각 때 같은 번호로 그 글까지 다시 보냄
     */
    public void receiveChunk(Long proposalId, String liveId, double offset, byte[] pcm) {
        if (pcm == null || pcm.length < MIN_BYTES || pcm.length > MAX_BYTES || pcm.length % 2 != 0
                || offset < 0 || offset > 3600) {
            throw new BusinessException(ErrorCode.LIVE_AUDIO_INVALID);
        }
        LiveSessionService.LiveState state = liveSessionService.checkOpen(proposalId, liveId);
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
        if (!qaTalkClient.isEnabled() || !state.qaStarted()) { // 시작 전이면 넘긴 위치가 그대로라 시작 뒤 조각에서 같이 감
            return;
        }
        EngineLiveText confirmed = fetchQuietly(liveId, state.nextSince());
        if (confirmed == null || confirmed.text() == null || confirmed.text().isBlank() || confirmed.nextSince() == null) {
            return;
        }
        if (qaTalkClient.sendChunk(liveId, state.nextSeq(), confirmed.text())) {
            liveSessionService.markSent(proposalId, liveId, state.nextSeq(), confirmed.nextSince());
        }
    }

    /**
     * 녹화 끝 (화면이 마지막 조각 응답까지 받은 뒤): 엔진에서 최종 전사 전체를 꺼내 Q&A로 바로 넘김 (영상 업로드·분석을 기다리지 않음).
     * skippedChunks = 화면이 밀려서 안 보낸 조각 수. 누락 확인(은주 님): missing이 비었는지, received_until이 녹화 길이와 맞는지 로그로 봄.
     * 꺼내기가 실패하면 끝내지 않고 오류를 줌 → 화면이 다시 부를 수 있음. 이미 끝낸 세션이면 다시 넘기지 않음
     */
    public void end(Long proposalId, String liveId, int skippedChunks) {
        long startedAt = System.currentTimeMillis();
        LiveSessionService.LiveState state = liveSessionService.checkOpen(proposalId, liveId);
        EngineLiveText transcript = engineClient.fetchLiveTranscript(liveId, 0, true);
        LiveSessionService.LiveEnd ended = liveSessionService.end(proposalId, liveId);
        if (ended.alreadyEnded()) { // 동시에 두 번 누름
            return;
        }
        if (qaTalkClient.isEnabled()) {
            boolean started = state.qaStarted() || startQaNow(proposalId, liveId); // 시작이 실패했었으면 끝 전에 한 번 더
            if (started) {
                qaTalkClient.sendEnd(liveId, transcript.text() == null ? "" : transcript.text());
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

    // 분석이 끝남: 리포트의 질문 재료(qa_materials, 형식 1.8)를 같은 발표 번호로 Q&A에 보냄. 실시간 받아쓰기 없이 올린 영상이면 안 보냄
    public void sendQaMaterials(Long attemptId, String reportJson) {
        if (!qaTalkClient.isEnabled()) {
            return;
        }
        try {
            liveSessionService.findLiveIdForAttempt(attemptId).ifPresent(liveId -> {
                JsonNode materials = jsonMapper.readTree(reportJson).path("qa_materials");
                if (materials.isArray() && !materials.isEmpty()) {
                    qaTalkClient.sendQaMaterials(liveId, materials);
                }
            });
        } catch (RuntimeException e) { // 리포트 저장은 이미 끝남 — 여기서 실패해도 분석 결과에 영향 없게
            log.warn("질문 재료를 Q&A로 보내지 못함: attemptId={} error={}", attemptId, e.getClass().getSimpleName());
        }
    }

    // 뒤에서: Q&A 시작 → 문서끼리 질문 재료. 실패해도 녹화는 계속 (로그만)
    void startQa(Long proposalId, String liveId) {
        if (startQaNow(proposalId, liveId)) {
            sendDocumentQaMaterials(proposalId, liveId);
        }
    }

    // Q&A 시작: 엔진 발표 건을 최신 자료로 맞춘 뒤 RFP·제안서 글을 꺼내 /api/talk/start. 성공하면 세션에 표시
    private boolean startQaNow(Long proposalId, String liveId) {
        try {
            String engineProjectId = engineProjectLinker.ensureProject(proposalId);
            EngineProjectTexts texts = engineClient.fetchProjectTexts(engineProjectId);
            if (!qaTalkClient.start(liveId, texts.rfpText(), texts.proposalText())) {
                return false;
            }
            liveSessionService.markQaStarted(proposalId, liveId);
            return true;
        } catch (RuntimeException e) {
            log.warn("Q&A 시작을 알리지 못함: liveId={} error={}", liveId, e.getClass().getSimpleName());
            return false;
        }
    }

    // 발표 전 문서끼리 질문 재료 (엔진 #150, RFP·제안서가 둘 다 있어야 재료가 나옴). 엔진 발표 건은 startQaNow에서 이미 맞춤
    private void sendDocumentQaMaterials(Long proposalId, String liveId) {
        try {
            String engineProjectId = engineProjectLinker.ensureProject(proposalId); // 방금 맞춰서 엔진에 다시 보내는 자료는 없음
            JsonNode materials = engineClient.fetchDocumentQaMaterials(engineProjectId);
            if (materials != null && materials.isArray() && !materials.isEmpty()) {
                qaTalkClient.sendQaMaterials(liveId, materials);
            }
        } catch (RuntimeException e) {
            log.warn("문서 질문 재료를 Q&A로 보내지 못함: liveId={} error={}", liveId, e.getClass().getSimpleName());
        }
    }

    // 조각마다 새로 확정된 문장 꺼내기. 실패하면 null (조각 받아 적기는 성공했으니 다음 조각 때 이어서)
    private EngineLiveText fetchQuietly(String liveId, double since) {
        try {
            return engineClient.fetchLiveTranscript(liveId, since, false);
        } catch (BusinessException e) {
            log.warn("받아 적은 글을 꺼내지 못함 (다음 조각 때 이어서): liveId={} reason={}", liveId, e.getErrorCode());
            return null;
        }
    }
}
