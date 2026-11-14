package com.captainq.coach.attempt;

import com.captainq.coach.global.entity.BaseTimeEntity;
import com.captainq.coach.proposal.Proposal;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.Table;
import jakarta.persistence.UniqueConstraint;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

// 회차 - 한 제안에서 발표 연습을 한 번 한 기록 (1회차, 2회차 ...)
@Entity
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
@Table(uniqueConstraints = @UniqueConstraint(columnNames = {"proposal_id", "attempt_no"}))
public class Attempt extends BaseTimeEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "proposal_id", nullable = false)
    private Proposal proposal;

    @Column(nullable = false)
    private int attemptNo;

    @Column(nullable = false)
    @Enumerated(EnumType.STRING)
    private AttemptStatus status;

    @Column(nullable = false)
    @Enumerated(EnumType.STRING)
    private VideoSource videoSource;

    // ↓ 엔진 분석이 끝나면 채워지는 칸들 (처음엔 null)
    @Column(unique = true)
    private String engineReportId; // 엔진 리포트 id (GET /api/reports/{id}의 id)

    private String rubricVersion; // 점수 비교는 같은 버전끼리만

    private Double totalScore; // 목록·비교에 쓰는 총점

    // 엔진 report.json 원본 — 리포트 화면이 통째로 읽음
    @JdbcTypeCode(SqlTypes.JSON)   // PostgreSQL jsonb로 저장
    @Column(columnDefinition = "jsonb")
    private String reportJson;

    private Attempt(Proposal proposal, int attemptNo, VideoSource videoSource) {
        this.proposal = proposal;
        this.attemptNo = attemptNo;
        this.videoSource = videoSource;
        this.status = AttemptStatus.UPLOADING;
    }

    // 앱에서 업로드·녹화한 회차: 업로드 중 상태로 시작
    public static Attempt recorded(Proposal proposal, int attemptNo, VideoSource videoSource) {
        return new Attempt(proposal, attemptNo, videoSource);
    }

    // 분석 완료 — 엔진 결과 저장
    public void markDone(String engineReportId, String rubricVersion, Double totalScore, String reportJson) {
        this.engineReportId = engineReportId;
        this.rubricVersion = rubricVersion;
        this.totalScore = totalScore;
        this.reportJson = reportJson;
        this.status = AttemptStatus.DONE;
    }

    // 업로드 끝, 엔진 분석 시작
    public void markAnalyzing() {
        this.status = AttemptStatus.ANALYZING;
    }

    // 분석 실패
    public void markFailed() {
        this.status = AttemptStatus.FAILED;
    }
}
