package com.captainq.coach.attempt;

import com.captainq.coach.global.entity.BaseTimeEntity;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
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
import org.hibernate.annotations.ColumnDefault;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

import java.time.Duration;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.util.List;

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

    private Double durationSec; // 영상 길이(초)

    // 엔진에 분석을 요청한 횟수 (영상 주소 만료로 다시 요청하면 2)
    // 기본값 0: 이미 회차가 있는 DB에 칸을 새로 붙일 때 기존 줄을 0으로 채움 (없으면 NOT NULL 칸 추가가 실패)
    @ColumnDefault("0")
    @Column(nullable = false)
    private int analysisRequestCount;

    // 분석 시작을 맡은 요청이 엔진을 부르기 직전에 적는 시각 (선점). 같은 회차를 두 요청이 같이 시작해 엔진이 두 번 돌지 않게
    // (AttemptService.claimAnalysis). 엔진을 부르다 서버가 꺼지면 남을 수 있어서, 오래된 선점은 없는 것으로 봄
    private LocalDateTime analysisClaimedAt;
    // 선점한 요청의 표시(UUID). 선점이 만료돼 다른 요청이 넘겨받은 뒤, 예전 요청이 늦게 끝나 남의 선점을 풀거나 저장하지 않게 (#133 지원 님 P2)
    private String analysisClaimToken;

    @Enumerated(EnumType.STRING)
    private AttemptFailReason failReason; // FAILED일 때만. 실패 화면의 이유 문구용 (다시 하기는 회차를 지우고 새로 올림)

    // 엔진에 분석을 처음 요청한 시각 (한국 시간). 너무 오래 안 끝나면 실패로 끝내는 기준 — 다시 요청해도 바꾸지 않음
    private LocalDateTime analysisStartedAt;

    // 실제로 연습한 시각 (한국 시간). createdAt은 "우리 DB에 저장된 시각"이라 가져오기를 하면 연습 시각과 달라짐
    private LocalDateTime rehearsedAt;

    // 엔진 report.json 원본 — 리포트 화면이 통째로 읽음
    @JdbcTypeCode(SqlTypes.JSON)   // PostgreSQL jsonb로 저장
    @Column(columnDefinition = "jsonb")
    private String reportJson;

    private Attempt(Proposal proposal, int attemptNo, VideoSource videoSource) {
        this.proposal = proposal;
        this.attemptNo = attemptNo;
        this.videoSource = videoSource;
        this.status = AttemptStatus.UPLOADING;
        this.rehearsedAt = LocalDateTime.now(); // 우리 앱에서 만든 회차는 만든 때가 곧 연습한 때
    }

    // 파일을 올려서 만든 회차: 업로드 중 상태로 시작
    public static Attempt uploaded(Proposal proposal, int attemptNo) {
        return new Attempt(proposal, attemptNo, VideoSource.UPLOAD);
    }

    // 앱에서 바로 녹화해서 만든 회차: 녹화본 업로드 중 상태로 시작
    public static Attempt recorded(Proposal proposal, int attemptNo) {
        return new Attempt(proposal, attemptNo, VideoSource.RECORDING);
    }

    // 엔진 화면에서 분석을 끝내고 가져온 회차: 처음부터 분석 완료(DONE) 상태
    public static Attempt imported(Proposal proposal, int attemptNo, String engineReportId, String rubricVersion,
                                   Double totalScore, Double durationSec, LocalDateTime rehearsedAt, String reportJson) {
        // markDone()은 ANALYZING에서만 되는 가드가 있어서 쓰지 않음 — 가져온 회차는 업로드·분석 단계를 거치지 않음
        Attempt attempt = new Attempt(proposal, attemptNo, VideoSource.ENGINE);
        attempt.engineReportId = engineReportId;
        attempt.rubricVersion = rubricVersion;
        attempt.totalScore = totalScore;
        attempt.durationSec = durationSec;
        attempt.rehearsedAt = rehearsedAt;
        attempt.reportJson = reportJson;
        attempt.status = AttemptStatus.DONE;
        return attempt;
    }

    // 분석 완료 — 엔진 결과 저장 (분석 중일 때만)
    public void markDone(String engineReportId, String rubricVersion, Double totalScore, Double durationSec,
                         String reportJson) {
        requireStatus(AttemptStatus.ANALYZING);
        this.engineReportId = engineReportId;
        this.rubricVersion = rubricVersion;
        this.totalScore = totalScore;
        this.durationSec = durationSec;
        this.reportJson = reportJson;
        this.status = AttemptStatus.DONE;
    }

    // 업로드 끝, 엔진에 분석 요청 (업로드 중일 때만). 엔진이 준 id가 곧 리포트 id
    public void markAnalyzing(String engineReportId) {
        requireStatus(AttemptStatus.UPLOADING);
        this.analysisClaimedAt = null; // 선점은 분석 중이 되면 끝
        this.analysisClaimToken = null;
        this.engineReportId = engineReportId;
        this.analysisRequestCount = 1;
        this.analysisStartedAt = LocalDateTime.now();
        this.status = AttemptStatus.ANALYZING;
    }

    // 영상 주소가 만료돼 엔진에 다시 요청함 (분석 중일 때만). 새 요청은 새 리포트 id를 받음
    public void markReanalyzing(String engineReportId) {
        requireStatus(AttemptStatus.ANALYZING);
        this.engineReportId = engineReportId;
        this.analysisRequestCount += 1;
    }

    // 업로드·분석 실패 (끝나지 않은 회차만). 이유를 같이 남김
    public void markFailed(AttemptFailReason reason) {
        requireStatus(AttemptStatus.UPLOADING, AttemptStatus.ANALYZING);
        this.status = AttemptStatus.FAILED;
        this.failReason = reason;
    }

    // 분석을 처음 요청한 뒤 maxDuration이 지났는지 (엔진이 계속 안 닿거나 작업이 멈춘 회차를 끝내려고)
    // 이 칸이 생기기 전에 분석 중이 된 회차는 시각이 없어서 마지막 수정 시각으로 대신 봄
    public boolean isAnalysisOverdue(Duration maxDuration, LocalDateTime now) {
        LocalDateTime startedAt = analysisStartedAt != null ? analysisStartedAt : getUpdatedAt();
        return startedAt != null && startedAt.plus(maxDuration).isBefore(now);
    }

    // 다른 요청이 분석 시작을 선점하고 엔진을 부르는 중인지. claimTimeout보다 오래된 선점은 버려진 것으로 봄
    public boolean isAnalysisClaimed(Duration claimTimeout, LocalDateTime now) {
        return analysisClaimedAt != null && analysisClaimedAt.plus(claimTimeout).isAfter(now);
    }

    // 분석 시작 선점 (올리는 중인 회차만). 이 요청이 엔진을 부름. token = 이 요청의 표시
    public void claimAnalysis(LocalDateTime now, String token) {
        requireStatus(AttemptStatus.UPLOADING);
        this.analysisClaimedAt = now;
        this.analysisClaimToken = token;
    }

    // 지금 선점이 이 표시의 것인지 (만료됐어도 아무도 넘겨받지 않았으면 그대로 내 것)
    public boolean isAnalysisClaimedBy(String token) {
        return status == AttemptStatus.UPLOADING && token != null && token.equals(analysisClaimToken);
    }

    // 엔진 요청이 실패해서 선점을 풀어 줌 → 같은 회차를 다시 시작할 수 있음. 내 선점일 때만 (넘겨받은 요청의 선점은 그대로)
    public void releaseAnalysisClaim(String token) {
        if (isAnalysisClaimedBy(token)) {
            this.analysisClaimedAt = null;
            this.analysisClaimToken = null;
        }
    }

    /**
     * 엔진 분석 접수의 멱등 키 = "attempt-{회차 id}-video-{영상 id}-{접수 번호}" (#133 지원 님 P1).
     * 같은 접수를 다시 보내면(엔진은 접수했는데 응답만 사라짐 → 사용자가 다시 시작) 같은 키라 엔진이 기존 작업 id를 돌려줌.
     * 영상 주소 만료로 새로 접수할 때는 접수 번호가 하나 늘어 새 키 → 새 작업 (analysisRequestCount: 처음 0 → 접수 뒤 1 → 다시 접수 뒤 2)
     * 영상 id도 넣는 이유: 올리는 중인 회차에는 영상을 또 올릴 수 있어서, 응답이 사라진 뒤 다른 영상으로 다시 시작하면
     * 회차·번호만으로는 같은 키가 돼 엔진이 예전 영상의 작업을 돌려줌 (#133 인서 님)
     * 제안 id와 회차를 만든 시각(초)도 넣는 이유: 엔진은 키 글자만 비교해서, DB를 새로 만들어 회차 id가 다시 1부터 시작하거나
     * 다른 환경(로컬·운영)이 같은 엔진을 쓰면 다른 제안의 회차가 같은 키가 돼 남의 작업을 돌려받음 (보안 점검 #34)
     */
    public String nextAnalysisRequestKey(Long videoId) {
        Long proposalId = proposal == null ? null : proposal.getId();
        long created = getCreatedAt() == null ? 0 : getCreatedAt().toEpochSecond(ZoneOffset.UTC);
        return "proposal-" + proposalId + "-attempt-" + id + "-video-" + videoId + "-" + created
                + "-" + (analysisRequestCount + 1);
    }

    // 영상을 올리는 중인지 (제안 홈 "분석 중" 표시). 올리다 탭을 닫으면 지워 줄 곳이 없어 UPLOADING이 그대로 남음
    // → 만든 지 maxDuration이 지난 UPLOADING은 그만둔 것으로 봄. 우리 앱 회차는 rehearsedAt = 만든 시각
    public boolean isUploadInProgress(Duration maxDuration, LocalDateTime now) {
        return status == AttemptStatus.UPLOADING && rehearsedAt != null && rehearsedAt.plus(maxDuration).isAfter(now);
    }

    // 취소(삭제)할 수 있는 회차인지 — 영상을 올리다 그만뒀거나 실패한 회차만. 분석 중·완료는 지우지 않음
    public boolean isCancellable() {
        return status == AttemptStatus.UPLOADING || status == AttemptStatus.FAILED;
    }

    // 상태 전이 가드: 지금 상태가 허용 목록에 없으면 409 (엔진 콜백이 중복·늦게 와도 DONE·FAILED가 뒤집히지 않게)
    private void requireStatus(AttemptStatus... allowedStatuses) {
        if (!List.of(allowedStatuses).contains(this.status)) {
            throw new BusinessException(ErrorCode.ATTEMPT_INVALID_STATUS);
        }
    }
}
