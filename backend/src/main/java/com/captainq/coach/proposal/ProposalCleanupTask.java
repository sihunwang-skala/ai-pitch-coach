package com.captainq.coach.proposal;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;

import java.time.Duration;
import java.time.LocalDateTime;

/**
 * 제안 삭제 뒤 정리 작업 한 줄 (표는 V5 마이그레이션). 성공하면 줄을 지우고, 실패하면 남아서 주기 작업이 다시 시도함.
 * 다시 시도 간격은 5분부터 두 배씩, 최대 6시간
 */
@Entity
@Table(name = "proposal_cleanup_task")
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class ProposalCleanupTask {

    // 커밋 뒤 바로 한 번 하므로, 주기 작업은 그 뒤 이만큼 지나서 집음 (바로 하는 것과 겹치지 않게)
    static final Duration FIRST_RETRY_DELAY = Duration.ofMinutes(5);
    private static final Duration MAX_RETRY_DELAY = Duration.ofHours(6);
    private static final int MAX_ERROR_LENGTH = 100;

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false)
    private Long proposalId;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private ProposalCleanupKind kind;

    @Column(nullable = false, length = 512)
    private String target;

    @Column(nullable = false)
    private int attempts;

    @Column(length = MAX_ERROR_LENGTH)
    private String lastError;

    @Column(nullable = false)
    private LocalDateTime nextAttemptAt;

    @Column(nullable = false, updatable = false)
    private LocalDateTime createdAt;

    private ProposalCleanupTask(Long proposalId, ProposalCleanupKind kind, String target, LocalDateTime now) {
        this.proposalId = proposalId;
        this.kind = kind;
        this.target = target;
        this.createdAt = now;
        this.nextAttemptAt = now.plus(FIRST_RETRY_DELAY);
    }

    public static ProposalCleanupTask of(Long proposalId, ProposalCleanupKind kind, String target) {
        return new ProposalCleanupTask(proposalId, kind, target, LocalDateTime.now());
    }

    // 이 시각 전에는 하지 않는 작업 (늦게 도착하는 영상 지우기). next_attempt_at이 곧 "이 시각 전에는 안 함"이라 칸을 더하지 않음
    public static ProposalCleanupTask notBefore(Long proposalId, ProposalCleanupKind kind, String target, LocalDateTime at) {
        ProposalCleanupTask task = new ProposalCleanupTask(proposalId, kind, target, LocalDateTime.now());
        task.nextAttemptAt = at;
        return task;
    }

    // 실패: 횟수 +1, 오류 종류 기록, 다음 시도 시각을 뒤로 (5분 → 10분 → … 최대 6시간)
    void recordFailure(String error, LocalDateTime now) {
        this.attempts++;
        this.lastError = error.length() <= MAX_ERROR_LENGTH ? error : error.substring(0, MAX_ERROR_LENGTH);
        Duration delay = FIRST_RETRY_DELAY.multipliedBy(1L << Math.min(attempts - 1, 10));
        this.nextAttemptAt = now.plus(delay.compareTo(MAX_RETRY_DELAY) > 0 ? MAX_RETRY_DELAY : delay);
    }
}
