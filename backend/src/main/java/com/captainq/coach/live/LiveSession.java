package com.captainq.coach.live;

import com.captainq.coach.global.entity.BaseTimeEntity;
import com.captainq.coach.proposal.Proposal;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;

import java.time.LocalDateTime;

/**
 * 녹화 중 실시간 받아쓰기 한 번 (Q&A 연동, 12/1 시훈 님). 화면 → 백엔드 → 엔진 받아쓰기 → 백엔드 → Q&A.
 * 왜 DB에: 조각 요청이 서버 여러 대로 나뉘어 가도 앞 조각의 대기 단어를 이어서 써야 해서.
 * 전사 글은 녹화가 끝나 Q&A로 넘기면 지움 (보안 가이드: 전사문을 남기지 않음). 숫자(조각 수·실패 수)만 남김
 */
@Entity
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

    private Long attemptId; // 녹화가 끝나 분석을 시작하면 그 회차 (qa_materials를 같은 발표로 보내려고)

    @Column(columnDefinition = "text")
    private String pendingWords; // 마지막 조각의 대기 단어(JSON). 다음 조각이 고칠 수 있음

    @Column(columnDefinition = "text")
    private String confirmedText; // 지금까지 확정된 글. 녹화가 끝나 Q&A로 넘기면 비움

    private Double lastChunkEnd; // 마지막 조각이 끝난 시각(초)

    private int chunkCount;  // 받아 적은 조각 수
    private int failedCount; // 엔진 받아쓰기가 실패한 조각 수 (Q&A 쪽 "누락 여부" 확인용)

    private LocalDateTime endedAt; // 녹화가 끝나 최종 전사를 넘긴 시각

    private LiveSession(Proposal proposal, String engineLiveId) {
        this.proposal = proposal;
        this.engineLiveId = engineLiveId;
    }

    // 녹화 시작: 엔진 받아쓰기 세션을 연 뒤
    public static LiveSession opened(Proposal proposal, String engineLiveId) {
        return new LiveSession(proposal, engineLiveId);
    }

    public boolean isEnded() {
        return endedAt != null;
    }

    // 조각 하나를 받아 적음: 확정 글에 더하고 대기 단어를 바꿈
    void recordChunk(String newlyConfirmed, String pendingWordsJson, double chunkEnd) {
        appendConfirmed(newlyConfirmed);
        this.pendingWords = pendingWordsJson;
        this.lastChunkEnd = lastChunkEnd == null ? chunkEnd : Math.max(lastChunkEnd, chunkEnd);
        this.chunkCount++;
    }

    void recordFailure() {
        this.failedCount++;
    }

    // 녹화 끝: 대기 단어까지 확정한 전체 글을 돌려주고, 글은 지움 (Q&A로 넘긴 뒤 남기지 않음)
    String end(String lastConfirmed, LocalDateTime now) {
        appendConfirmed(lastConfirmed);
        String transcript = confirmedText == null ? "" : confirmedText;
        this.confirmedText = null;
        this.pendingWords = null;
        this.endedAt = now;
        return transcript;
    }

    void linkAttempt(Long attemptId) {
        this.attemptId = attemptId;
    }

    private void appendConfirmed(String text) {
        if (text == null || text.isEmpty()) {
            return;
        }
        this.confirmedText = confirmedText == null || confirmedText.isEmpty() ? text : confirmedText + " " + text;
    }
}
