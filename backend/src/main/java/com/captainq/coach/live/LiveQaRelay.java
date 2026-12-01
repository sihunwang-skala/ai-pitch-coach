package com.captainq.coach.live;

import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineLiveTranscript;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.live.dto.LiveSessionResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * 녹화 중 실시간 받아쓰기를 Q&A로 이어 줌 (12/1 시훈 님): 화면(음성 조각) → 백엔드 → 엔진 받아쓰기 → 백엔드 → Q&A
 * 엔진·Q&A 호출은 트랜잭션 밖 (컨벤션 6절), 저장은 LiveSessionService의 짧은 트랜잭션.
 * 음성은 저장하지 않고, 받아 적은 글·음성 내용은 로그에 안 남김 (보안 가이드 7절). 숫자(조각 수·걸린 시간)만 로그
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class LiveQaRelay {

    private static final int SAMPLE_RATE = 16_000; // 16kHz 모노 PCM16 = 1초에 32,000바이트 (엔진과 같은 모양)
    private static final int BYTES_PER_SECOND = SAMPLE_RATE * 2;
    private static final int MIN_BYTES = 6_400;                 // 0.2초 (엔진 하한)
    private static final int MAX_BYTES = 34 * BYTES_PER_SECOND; // 34초 = 조각 30초 + 겹침 2.5초 + 여유 (엔진 상한)

    private final EngineClient engineClient;
    private final LiveSessionService liveSessionService;
    private final QaTalkClient qaTalkClient;
    private final JsonMapper jsonMapper;

    // 녹화 시작: 엔진 받아쓰기 세션을 열고 저장. 화면은 받은 liveId로 조각을 보내고, 분석 올릴 때 timeline.live_caption.live_id에 넣음
    public LiveSessionResponse open(Long proposalId) {
        liveSessionService.checkProposal(proposalId);
        String liveId = engineClient.openLiveSession();
        liveSessionService.open(proposalId, liveId);
        return new LiveSessionResponse(liveId);
    }

    /**
     * 음성 조각 하나: 엔진이 받아 적음 → 겹친 곳을 정리해 새로 확정된 글만 Q&A로.
     * 엔진이 실패하면 실패 수를 남기고 오류를 그대로 줌 (화면은 다음 조각을 계속 보내면 됨 — 엔진 화면과 같음)
     */
    public void receiveChunk(Long proposalId, String liveId, double offset, byte[] pcm) {
        if (pcm == null || pcm.length < MIN_BYTES || pcm.length > MAX_BYTES || pcm.length % 2 != 0
                || offset < 0 || offset > 3600) {
            throw new BusinessException(ErrorCode.LIVE_AUDIO_INVALID);
        }
        liveSessionService.checkOpen(proposalId, liveId);
        double end = offset + (double) pcm.length / BYTES_PER_SECOND;

        EngineLiveTranscript transcript;
        try {
            transcript = engineClient.transcribeLive(liveId, offset, pcm);
        } catch (BusinessException e) {
            liveSessionService.recordFailure(proposalId, liveId);
            throw e;
        }
        String confirmed = liveSessionService.saveChunk(proposalId, liveId, transcript.words(), offset, end);
        log.info("실시간 받아쓰기 조각: liveId={} offset={} sec={} engineMs={}", liveId, Math.round(offset),
                Math.round(end - offset), transcript.ms());
        if (!confirmed.isEmpty()) {
            qaTalkClient.sendChunk(liveId, confirmed, offset, end);
        }
    }

    /**
     * 녹화 끝 (화면이 마지막 조각까지 보낸 뒤): 남은 글까지 확정해 최종 전사를 Q&A로 바로 넘김 (영상 업로드·분석을 기다리지 않음).
     * skippedChunks = 화면이 밀려서 안 보낸 조각 수 (엔진 화면은 대기 6개를 넘으면 건너뜀). Q&A 쪽 "누락 여부" 확인용
     */
    public void end(Long proposalId, String liveId, int skippedChunks) {
        long startedAt = System.currentTimeMillis();
        LiveSessionService.LiveEnd ended = liveSessionService.end(proposalId, liveId);
        if (ended.transcript() == null) { // 이미 끝낸 세션 (두 번 누름 등)
            return;
        }
        qaTalkClient.sendEnd(liveId, ended.transcript(), ended.chunkCount(), ended.failedCount(), skippedChunks);
        log.info("실시간 받아쓰기 끝: liveId={} chunks={} failed={} skipped={} recordedSec={} endMs={}", liveId,
                ended.chunkCount(), ended.failedCount(), skippedChunks,
                ended.recordedSec() == null ? null : Math.round(ended.recordedSec()),
                System.currentTimeMillis() - startedAt);
    }

    // 분석 시작 때: timeline의 live_caption.live_id가 있으면 그 세션을 회차와 이어 둠 (질문 재료를 같은 발표로 보내려고)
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
}
