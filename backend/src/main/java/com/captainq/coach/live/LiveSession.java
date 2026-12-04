package com.captainq.coach.live;

import com.captainq.coach.global.entity.BaseTimeEntity;
import com.captainq.coach.proposal.Proposal;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.Table;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.ColumnDefault;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;

import java.time.LocalDateTime;

/**
 * 녹화 중 실시간 받아쓰기 한 번 (Q&A 연동, 12/1 시훈 님). 화면 → 백엔드 → 엔진 받아쓰기 → 백엔드 → Q&A.
 * 받아 적은 글은 엔진 세션에 쌓이고(겹침 정리도 엔진, #154) 백엔드는 "어디까지 Q&A로 넘겼나"(nextSince)와 숫자만 남김.
 * 왜 DB에: 조각 요청이 서버 여러 대로 나뉘어 가도 넘긴 위치를 이어서 쓰려고. 전사 글은 저장하지 않음 (보안 가이드)
 */
@Entity
@Table(indexes = @Index(name = "idx_live_proposal_consented", columnList = "proposal_id, external_ai_consented_at"))
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class LiveSession extends BaseTimeEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false, unique = true, length = 64)
    private String engineLiveId; // 엔진 /api/live/sessions가 준 번호. 화면도 이 값을 timeline.live_caption.live_id에 넣음

    // 제안을 지우면 DB가 같이 지움 (ON DELETE CASCADE) — 받아쓰기 세션은 다른 데서 안 씀
    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "proposal_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private Proposal proposal;

    private Long attemptId; // 녹화가 끝나 분석을 시작하면 그 회차 (리포트의 질문 재료를 같은 발표로 보내려고)

    private LocalDateTime externalAiConsentedAt;
    @Column(nullable = false)
    @ColumnDefault("false")
    private boolean engineReady;

    void markEngineReady() {
        engineReady = true;
    }

    private boolean qaStarted; // Q&A에 발표 시작(/api/talk/start)을 알렸는지 — 조각 글은 그 뒤에만 보냄 (Q&A 쪽 순서)

    private double nextSince; // Q&A로 넘긴 글의 끝(초). 엔진에 "이 뒤로 새로 확정된 문장"을 물을 때 씀

    private Double lastChunkEnd; // 마지막 조각이 끝난 시각(초) = 녹화 길이 어림

    private Double admittedChunkEnd;
    private LocalDateTime chunkLeaseUntil;
    @Column(nullable = false)
    @ColumnDefault("0")
    private long admittedBytes;
    @Column(nullable = false)
    @ColumnDefault("0")
    private int admittedChunks;

    boolean admitChunk(double offset, double end, int bytes, LocalDateTime now) {
        Double previous = admittedChunkEnd == null ? lastChunkEnd : admittedChunkEnd;
        // The recorder deliberately repeats up to 2.5 seconds at chunk boundaries.
        if ((chunkLeaseUntil != null && chunkLeaseUntil.isAfter(now))
                || (previous != null && (end <= previous || offset < previous - 2.51))
                || end > 3634 || admittedChunks >= 1800 || admittedBytes + bytes > 4500L * 32000) {
            return false;
        }
        admittedChunkEnd = end;
        admittedBytes += bytes;
        admittedChunks++;
        chunkLeaseUntil = now.plusMinutes(2);
        return true;
    }

    void finishChunk(double end) {
        if (admittedChunkEnd != null && Double.compare(admittedChunkEnd, end) == 0) chunkLeaseUntil = null;
    }

    private int chunkCount;  // 엔진이 받아 적은 조각 수
    private int failedCount; // 엔진 받아쓰기가 실패한 조각 수 (Q&A 쪽 "누락 여부" 확인용)

    private LocalDateTime endedAt; // 녹화가 끝나 최종 전사를 넘긴 시각

    private LiveSession(Proposal proposal, String engineLiveId) {
        this.proposal = proposal;
        this.engineLiveId = engineLiveId;
        this.externalAiConsentedAt = LocalDateTime.now();
    }

    // 녹화 시작: 엔진 받아쓰기 세션을 연 뒤
    public static LiveSession opened(Proposal proposal, String engineLiveId) {
        return new LiveSession(proposal, engineLiveId);
    }

    public boolean isEnded() {
        return endedAt != null;
    }

    // 조각 하나를 받아 적음
    void recordChunk(double chunkEnd) {
        this.lastChunkEnd = lastChunkEnd == null ? chunkEnd : Math.max(lastChunkEnd, chunkEnd);
        this.chunkCount++;
    }

    void markQaStarted() {
        this.qaStarted = true;
    }

    // 조각 글을 Q&A에 넘김 → 넘긴 위치를 앞으로 (늦게 끝난 요청이 뒤로 되돌리지 않게)
    void markSent(double sentUntil) {
        this.nextSince = Math.max(this.nextSince, sentUntil);
    }

    void recordFailure() {
        this.failedCount++;
    }

    void end(LocalDateTime now) {
        this.endedAt = now;
    }

    void linkAttempt(Long attemptId) {
        this.attemptId = attemptId;
    }
}
