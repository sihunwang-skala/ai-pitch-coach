package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.AttemptSummaryResponse;
import com.captainq.coach.coachingplan.CoachingPlanSnapshot;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineReportHeader;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.ProposalCleanupKind;
import com.captainq.coach.proposal.ProposalCleanupTask;
import com.captainq.coach.global.usage.DailyUsageLimiter;
import com.captainq.coach.global.usage.UsageFeature;
import com.captainq.coach.video.Video;
import com.captainq.coach.video.VideoRepository;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.dao.DataIntegrityViolationException;

import java.time.Duration;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 리포트 조회의 문지기 검사: 주소의 제안과 회차가 맞는지, 리포트가 있는 상태인지
class AttemptServiceTest {

    private final AttemptRepository attemptRepository = mock(AttemptRepository.class);
    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final ReportAssembler reportAssembler = mock(ReportAssembler.class);
    private final VideoRepository videoRepository = mock(VideoRepository.class);
    private final com.captainq.coach.proposal.ProposalCleanup cleanup = mock(com.captainq.coach.proposal.ProposalCleanup.class);
    // 팀 전체 동시 분석 2건, 선점 유효 5분 (application.yaml과 같은 값)
    private final AnalysisProperties analysisProperties =
            new AnalysisProperties(Duration.ofHours(2), 2, 1, Duration.ofMinutes(5));
    private final DailyUsageLimiter dailyUsageLimiter = mock(DailyUsageLimiter.class);
    private final CoachingPlanSnapshot coachingPlanSnapshot = mock(CoachingPlanSnapshot.class);
    private final AttemptService service = new AttemptService(attemptRepository, proposalRepository, reportAssembler,
            videoRepository, cleanup, analysisProperties, dailyUsageLimiter, coachingPlanSnapshot);

    private final Proposal proposal = mock(Proposal.class);

    @BeforeEach
    void setUp() {
        when(proposal.getId()).thenReturn(7L);
        when(proposal.getTitle()).thenReturn("신사업 제안");
    }

    @Test
    void 회차를_만들면_고른_사전_코칭을_그_회차에_고정함() { // W-B8 C9 회차 스냅샷 — 업로드·실시간 녹화 둘 다
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(attemptRepository.save(any(Attempt.class))).thenAnswer(invocation -> invocation.getArgument(0));

        service.createAttempt(7L, VideoSource.RECORDING);

        ArgumentCaptor<Attempt> frozen = ArgumentCaptor.forClass(Attempt.class);
        verify(coachingPlanSnapshot).freeze(eq(7L), frozen.capture());
        assertThat(frozen.getValue().getVideoSource()).isEqualTo(VideoSource.RECORDING);
    }

    @Test
    void 회차_번호가_겹쳐_못_만들면_사전_코칭도_고정하지_않음() {
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(attemptRepository.save(any(Attempt.class))).thenThrow(new DataIntegrityViolationException("dup"));

        assertError(() -> service.createAttempt(7L, VideoSource.UPLOAD), ErrorCode.ATTEMPT_CREATE_CONFLICT);
        verify(coachingPlanSnapshot, never()).freeze(any(), any());
    }

    @Test
    void 저장_전에_발표_건이_바뀌면_가져오기를_거절한다() {
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        when(proposal.getEngineProjectId()).thenReturn("new-project");
        EngineReportHeader header = mock(EngineReportHeader.class);
        when(header.engineProjectId()).thenReturn("old-project");

        assertError(() -> service.saveImported(7L, "report", header, "{}"), ErrorCode.REPORT_PROJECT_MISMATCH);
        verify(attemptRepository, never()).save(any());
    }

    @Test
    void 분석이_끝난_회차면_리포트를_만듦() {
        Attempt done = Attempt.imported(proposal, 1, "engine-1", "0.8", 4.1, 300.0, LocalDateTime.now(), "{}");
        when(attemptRepository.findById(3L)).thenReturn(Optional.of(done));
        when(proposal.getPresentationMinutes()).thenReturn(15); // 가짜 제안은 정해 주지 않으면 null이 아니라 0을 돌려줌
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of(done));

        service.getReport(7L, 3L);

        // 제안의 발표 시간 그대로, 가져온 회차라 영상 없음, 회차별 점수용으로 같은 제안의 회차 전체
        verify(reportAssembler).assemble(done, "신사업 제안", 15, null, List.of(done));
    }

    @Test
    void 없는_회차는_404() {
        when(attemptRepository.findById(3L)).thenReturn(Optional.empty());

        assertError(() -> service.getReport(7L, 3L), ErrorCode.ATTEMPT_NOT_FOUND);
    }

    @Test
    void 다른_제안의_회차는_없는_것처럼_404() {
        Attempt done = Attempt.imported(proposal, 1, "engine-1", "0.8", 4.1, 300.0, LocalDateTime.now(), "{}");
        when(attemptRepository.findById(3L)).thenReturn(Optional.of(done));

        assertError(() -> service.getReport(8L, 3L), ErrorCode.ATTEMPT_NOT_FOUND); // 회차 3은 제안 7의 것
        verify(reportAssembler, never()).assemble(any(), any(), any(), any(), any());
    }

    @Test
    void 분석_중이면_409_기다리기() {
        Attempt analyzing = Attempt.uploaded(proposal, 1);
        analyzing.markAnalyzing("engine-1");
        when(attemptRepository.findById(3L)).thenReturn(Optional.of(analyzing));

        assertError(() -> service.getReport(7L, 3L), ErrorCode.REPORT_NOT_READY);
    }

    @Test
    void 분석에_실패했으면_409_다시_올리기() {
        Attempt failed = Attempt.uploaded(proposal, 1);
        failed.markFailed(AttemptFailReason.ANALYSIS_FAILED);
        when(attemptRepository.findById(3L)).thenReturn(Optional.of(failed));

        assertError(() -> service.getReport(7L, 3L), ErrorCode.ATTEMPT_ANALYSIS_FAILED);
    }

    @Test
    void 업로드_중인_회차를_취소하면_영상_줄과_파일까지_지움() {
        Attempt uploading = Attempt.uploaded(proposal, 4);
        Video video = Video.requested(uploading, "video/mp4", 100);
        video.assignStorageKey("videos/3/12/original.mp4");
        when(attemptRepository.findByIdForUpdate(3L)).thenReturn(Optional.of(uploading));
        when(videoRepository.findAllByAttemptId(3L)).thenReturn(List.of(video));
        var late = ProposalCleanupTask.of(7L, ProposalCleanupKind.OBJECT_FOLDER, "videos/3/");
        when(cleanup.lateVideoFolderTasks(7L, List.of(video))).thenReturn(List.of(late));

        service.cancelAttempt(7L, 3L);

        verify(videoRepository).deleteAll(List.of(video));
        verify(attemptRepository).delete(uploading);
        var tasks = ArgumentCaptor.<List<ProposalCleanupTask>>captor();
        verify(cleanup).schedule(tasks.capture());
        assertThat(tasks.getValue()).singleElement().satisfies(task -> {
            assertThat(task.getKind()).isEqualTo(ProposalCleanupKind.OBJECT_FOLDER);
            assertThat(task.getTarget()).isEqualTo("videos/3/");
        });
        verify(cleanup).scheduleLater(List.of(late));
        verify(cleanup, never()).engineReport(any(), anyString()); // 업로드 중이던 회차는 엔진 리포트가 없음
    }

    @Test
    void 실패한_회차를_취소하면_엔진의_실패_리포트도_지움() {
        Attempt failed = Attempt.uploaded(proposal, 4);
        failed.markAnalyzing("r1");
        failed.markFailed(AttemptFailReason.ANALYSIS_FAILED);
        when(attemptRepository.findByIdForUpdate(3L)).thenReturn(Optional.of(failed));
        when(videoRepository.findAllByAttemptId(3L)).thenReturn(List.of());

        service.cancelAttempt(7L, 3L);

        verify(attemptRepository).delete(failed);
        verify(cleanup).engineReport(7L, "r1");
    }

    @Test
    void 분석_중인_회차는_취소할_수_없음() {
        Attempt analyzing = Attempt.uploaded(proposal, 4);
        analyzing.markAnalyzing("engine-1");
        when(attemptRepository.findByIdForUpdate(3L)).thenReturn(Optional.of(analyzing));

        assertError(() -> service.cancelAttempt(7L, 3L), ErrorCode.ATTEMPT_INVALID_STATUS);
        verify(attemptRepository, never()).delete(any());
        verify(cleanup, never()).schedule(any());
    }

    @Test
    void 다른_확인이_먼저_다시_요청했으면_그쪽_것을_그대로_둠() { // 화면 확인과 서버 주기 확인이 겹친 경우
        Attempt analyzing = Attempt.uploaded(proposal, 1);
        analyzing.markAnalyzing("r1");
        analyzing.markReanalyzing("r2"); // 먼저 온 확인이 이미 r2로 바꿈
        when(attemptRepository.findByIdForUpdate(3L)).thenReturn(Optional.of(analyzing));

        service.saveReanalysis(3L, "r1", "r3"); // 늦은 확인도 r1을 보고 다시 요청했음

        assertThat(analyzing.getEngineReportId()).isEqualTo("r2");
        assertThat(analyzing.getAnalysisRequestCount()).isEqualTo(2);
        verify(cleanup).engineReport(proposal.getId(), "r3"); // 늦은 쪽이 만든 중복 요청은 정리
        verify(cleanup, never()).engineReport(proposal.getId(), "r2");
    }

    @Test
    void 다시_접수한_같은_리포트는_중복_응답이_와도_지우지_않는다() {
        Attempt analyzing = Attempt.uploaded(proposal, 1);
        analyzing.markAnalyzing("r2");
        when(attemptRepository.findByIdForUpdate(3L)).thenReturn(Optional.of(analyzing));
        service.saveReanalysis(3L, "r1", "r2");
        org.mockito.Mockito.verifyNoInteractions(cleanup);
    }

    @Test
    void 다시_요청이_반영되면_예전_엔진_리포트를_지움() { // 영상 주소 만료로 실패한 r1은 더 안 씀
        Attempt analyzing = Attempt.uploaded(proposal, 1);
        analyzing.markAnalyzing("r1");
        when(attemptRepository.findByIdForUpdate(3L)).thenReturn(Optional.of(analyzing));

        service.saveReanalysis(3L, "r1", "r2");

        assertThat(analyzing.getEngineReportId()).isEqualTo("r2");
        verify(cleanup).engineReport(proposal.getId(), "r1");
    }

    @Test
    void 분석_시작이_겹치면_늦은_쪽은_409() { // 인서님 리뷰: 분석 시작 두 번
        Attempt analyzing = Attempt.uploaded(proposal, 1);
        analyzing.markAnalyzing("r1");
        Video video = Video.requested(analyzing, "video/mp4", 100);
        when(attemptRepository.findByIdForUpdate(3L)).thenReturn(Optional.of(analyzing));
        when(videoRepository.findById(12L)).thenReturn(Optional.of(video));

        assertError(() -> service.saveAnalysisStarted(3L, "t1", 12L, "videos/3/12/timeline.json", "r9"),
                ErrorCode.ANALYSIS_START_RETRY);
        assertThat(analyzing.getEngineReportId()).isEqualTo("r1");
        verify(dailyUsageLimiter, never()).recordUsed(any());
    }

    // ── 회차 목록 ──

    @Test
    void 회차_목록은_회차_번호순으로_돌려줌() {
        Attempt first = Attempt.imported(proposal, 1, "engine-1", "0.8", 3.2, 28.7, LocalDateTime.now(), "{}");
        Attempt second = Attempt.uploaded(proposal, 2);
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(proposalRepository.existsById(7L)).thenReturn(true);
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of(first, second));
        when(reportAssembler.totalItems(first)).thenReturn(List.of("speech_rate", "delivery"));
        when(reportAssembler.totalItems(second)).thenReturn(List.of());

        List<AttemptSummaryResponse> attempts = service.getAttempts(7L);

        assertThat(attempts).extracting(AttemptSummaryResponse::attemptNo).containsExactly(1, 2);
        assertThat(attempts).extracting(AttemptSummaryResponse::status)
                .containsExactly(AttemptStatus.DONE, AttemptStatus.UPLOADING);
        assertThat(attempts.get(0).totalItems()).containsExactly("speech_rate", "delivery");
        assertThat(attempts.get(1).totalItems()).isEmpty();
    }

    @Test
    void 회차_목록에_분석에_쓴_영상을_같이_줌_제안_홈_썸네일() {
        Attempt done = Attempt.imported(proposal, 1, "engine-1", "0.8", 3.2, 28.7, LocalDateTime.now(), "{}");
        org.springframework.test.util.ReflectionTestUtils.setField(done, "id", 11L);
        Attempt uploading = Attempt.uploaded(proposal, 2);
        org.springframework.test.util.ReflectionTestUtils.setField(uploading, "id", 12L);
        when(proposalRepository.existsById(7L)).thenReturn(true);
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of(done, uploading));
        VideoRepository.SavedRecording row = mock(VideoRepository.SavedRecording.class);
        when(row.getAttemptId()).thenReturn(11L);
        when(row.getVideoId()).thenReturn(31L);
        when(videoRepository.analyzedVideos(7L)).thenReturn(List.of(row));

        List<AttemptSummaryResponse> attempts = service.getAttempts(7L);

        assertThat(attempts).extracting(AttemptSummaryResponse::videoId).containsExactly(31L, null);
    }

    @Test
    void 회차가_없는_제안은_빈_목록() {
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(proposalRepository.existsById(7L)).thenReturn(true);
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of());

        assertThat(service.getAttempts(7L)).isEmpty();
    }

    @Test
    void 없는_제안의_회차_목록은_404() {
        when(proposalRepository.findById(9L)).thenReturn(Optional.empty());
        when(proposalRepository.existsById(9L)).thenReturn(false);

        assertError(() -> service.getAttempts(9L), ErrorCode.PROPOSAL_NOT_FOUND);
    }

    private void assertError(Runnable call, ErrorCode expected) {
        assertThatThrownBy(call::run)
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode")
                .isEqualTo(expected);
    }

    // ── 분석 시작 선점 (같은 회차 중복 막기 + 팀 전체 동시 분석 수) ──

    @Test
    void 올리는_중인_회차는_선점하고_진행_중_분석이_한도_밑이면_엔진을_부르게_함() {
        Attempt uploading = Attempt.uploaded(proposal, 1);
        when(attemptRepository.findByIdForUpdate(5L)).thenReturn(Optional.of(uploading));
        when(attemptRepository.countAnalysesInFlight(any(), any(), any())).thenReturn(1L); // 1건 진행 중 → 1건 더 됨

        AnalysisClaim claim = service.claimAnalysis(5L);

        assertThat(claim.claimed()).isTrue();
        assertThat(uploading.isAnalysisClaimed(Duration.ofMinutes(5), LocalDateTime.now())).isTrue();
        verify(attemptRepository).lockAnalysisStart(AttemptService.ANALYSIS_START_LOCK); // 세고 선점하는 동안 한 줄로
    }

    @Test
    void 같은_사용자의_분석이_이미_진행_중이면_429_다른_사용자_자리는_남김() { // 보안 점검 #37
        when(proposal.getOwnerId()).thenReturn(3L);
        Attempt uploading = Attempt.uploaded(proposal, 1);
        when(attemptRepository.findByIdForUpdate(5L)).thenReturn(Optional.of(uploading));
        when(attemptRepository.countAnalysesInFlight(any(), any(), any())).thenReturn(1L); // 팀 자리는 남음
        when(attemptRepository.countAnalysesInFlightByOwner(eq(3L), any(), any(), any())).thenReturn(1L);

        assertThatThrownBy(() -> service.claimAnalysis(5L))
                .isInstanceOf(BusinessException.class)
                .satisfies(e -> {
                    // 옛 화면도 회차를 지우지 않고 다시 시작하게 화면이 아는 코드로, 안내만 다르게 (#291 리뷰)
                    assertThat(((BusinessException) e).getErrorCode()).isEqualTo(ErrorCode.ANALYSIS_QUEUE_FULL);
                    assertThat(e.getMessage()).isEqualTo(AttemptService.USER_BUSY_MESSAGE);
                });
        assertThat(uploading.isAnalysisClaimed(Duration.ofMinutes(5), LocalDateTime.now())).isFalse();
    }

    @Test
    void 진행_중_분석이_한도면_429() {
        Attempt uploading = Attempt.uploaded(proposal, 1);
        when(attemptRepository.findByIdForUpdate(5L)).thenReturn(Optional.of(uploading));
        when(attemptRepository.countAnalysesInFlight(any(), any(), any())).thenReturn(2L);

        assertThatThrownBy(() -> service.claimAnalysis(5L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ANALYSIS_QUEUE_FULL);
        assertThat(uploading.isAnalysisClaimed(Duration.ofMinutes(5), LocalDateTime.now())).isFalse();
    }

    @Test
    void 같은_회차가_이미_분석_중이면_지금_상태만_돌려주고_한도에서_세지_않음() {
        Attempt analyzing = Attempt.uploaded(proposal, 1);
        analyzing.markAnalyzing("r1");
        when(attemptRepository.findByIdForUpdate(5L)).thenReturn(Optional.of(analyzing));

        AnalysisClaim claim = service.claimAnalysis(5L);

        assertThat(claim.claimed()).isFalse();
        assertThat(claim.current().status()).isEqualTo(AttemptStatus.ANALYZING);
        verify(attemptRepository, never()).countAnalysesInFlight(any(), any(), any());
        verify(dailyUsageLimiter, never()).checkAnalysis(anyLong());
    }

    @Test
    void 오늘_분석_한도를_다_썼으면_ANALYSIS_DAILY_LIMIT이고_선점하지_않음() { // "잠시 뒤"가 아니라 "오늘 소진"
        Attempt uploading = Attempt.uploaded(proposal, 1);
        when(attemptRepository.findByIdForUpdate(5L)).thenReturn(Optional.of(uploading));
        doThrow(new BusinessException(ErrorCode.ANALYSIS_DAILY_LIMIT)).when(dailyUsageLimiter).checkAnalysis(anyLong());

        assertError(() -> service.claimAnalysis(5L), ErrorCode.ANALYSIS_DAILY_LIMIT);
        assertThat(uploading.isAnalysisClaimed(Duration.ofMinutes(5), LocalDateTime.now())).isFalse();
        verify(attemptRepository, never()).countAnalysesInFlight(any(), any(), any());
    }

    @Test
    void 선점이_만료된_뒤에는_같은_요청의_늦은_성공도_저장하지_않음() { // #139 지원 님 P1: 만료된 자리는 다른 회차가 가져갔을 수 있음
        Attempt uploading = Attempt.uploaded(proposal, 1);
        uploading.claimAnalysis(LocalDateTime.now().minusMinutes(6), "A"); // 아무도 넘겨받지 않았지만 5분이 지남
        when(attemptRepository.findByIdForUpdate(5L)).thenReturn(Optional.of(uploading));

        assertError(() -> service.saveAnalysisStarted(5L, "A", 12L, "videos/5/12/timeline.json", "r1"),
                ErrorCode.ANALYSIS_START_RETRY);
        assertThat(uploading.getStatus()).isEqualTo(AttemptStatus.UPLOADING);
        verify(dailyUsageLimiter, never()).recordUsed(any());
    }

    @Test
    void 회차를_만들기_전_한도_확인은_없는_제안이면_404가_먼저() { // #139 인서 님 1·3
        when(proposalRepository.existsById(9L)).thenReturn(false);

        assertError(() -> service.checkAnalysisRoom(9L), ErrorCode.PROPOSAL_NOT_FOUND);
        verify(dailyUsageLimiter, never()).checkAnalysis(anyLong());
    }

    @Test
    void 회차를_만들기_전_한도_확인은_분석_시작과_같은_잠금_안에서_선점_중인_수까지_셈() {
        when(proposalRepository.existsById(7L)).thenReturn(true);
        when(attemptRepository.countFreshClaims(any(), any())).thenReturn(1L);

        service.checkAnalysisRoom(7L);

        verify(attemptRepository).lockAnalysisStart(AttemptService.ANALYSIS_START_LOCK);
        verify(dailyUsageLimiter).checkAnalysis(1L);
    }

    @Test
    void 오늘_한도는_지금_선점_중인_수까지_더해서_봄() { // 접수 전이라 아직 안 셌지만 곧 접수될 요청
        Attempt uploading = Attempt.uploaded(proposal, 1);
        when(attemptRepository.findByIdForUpdate(5L)).thenReturn(Optional.of(uploading));
        when(attemptRepository.countFreshClaims(any(), any())).thenReturn(1L);

        service.claimAnalysis(5L);

        verify(dailyUsageLimiter).checkAnalysis(1L);
    }

    @Test
    void 다른_요청이_선점_중이면_지금_상태만_돌려줌() { // 같은 회차 요청 두 개가 동시에 옴 → 늦은 쪽
        Attempt uploading = Attempt.uploaded(proposal, 1);
        uploading.claimAnalysis(LocalDateTime.now().minusSeconds(10), "other");
        when(attemptRepository.findByIdForUpdate(5L)).thenReturn(Optional.of(uploading));

        AnalysisClaim claim = service.claimAnalysis(5L);

        assertThat(claim.claimed()).isFalse();
        assertThat(claim.current().status()).isEqualTo(AttemptStatus.UPLOADING);
        verify(attemptRepository, never()).countAnalysesInFlight(any(), any(), any());
    }

    @Test
    void 오래된_선점은_버려진_것으로_보고_다시_선점함() { // 엔진을 부르다 서버가 꺼져 남은 선점
        Attempt uploading = Attempt.uploaded(proposal, 1);
        uploading.claimAnalysis(LocalDateTime.now().minusMinutes(10), "old");
        when(attemptRepository.findByIdForUpdate(5L)).thenReturn(Optional.of(uploading));
        when(attemptRepository.countAnalysesInFlight(any(), any(), any())).thenReturn(0L);

        assertThat(service.claimAnalysis(5L).claimed()).isTrue();
    }

    @Test
    void 엔진_요청이_실패하면_선점을_풀어_다시_시작할_수_있게() {
        Attempt uploading = Attempt.uploaded(proposal, 1);
        uploading.claimAnalysis(LocalDateTime.now(), "t1");
        when(attemptRepository.findByIdForUpdate(5L)).thenReturn(Optional.of(uploading));

        service.releaseAnalysisClaim(5L, "t1");

        assertThat(uploading.isAnalysisClaimed(Duration.ofMinutes(5), LocalDateTime.now())).isFalse();
    }

    @Test
    void 선점이_만료돼_B가_넘겨받으면_A의_늦은_실패도_성공도_B의_선점을_건드리지_않음() { // #133 지원 님 P2
        Attempt uploading = Attempt.uploaded(proposal, 1);
        uploading.claimAnalysis(LocalDateTime.now().minusMinutes(10), "A"); // A가 선점했는데 5분이 지남
        when(attemptRepository.findByIdForUpdate(5L)).thenReturn(Optional.of(uploading));
        when(attemptRepository.countAnalysesInFlight(any(), any(), any())).thenReturn(0L);
        Video video = Video.requested(uploading, "video/mp4", 100);
        when(videoRepository.findById(12L)).thenReturn(Optional.of(video));

        AnalysisClaim b = service.claimAnalysis(5L); // B가 넘겨받음
        assertThat(b.claimed()).isTrue();

        service.releaseAnalysisClaim(5L, "A"); // A가 늦게 실패 → A 표시로는 B의 선점을 못 풂
        assertThat(uploading.isAnalysisClaimedBy(b.token())).isTrue();
        assertThat(service.claimAnalysis(5L).claimed()).isFalse(); // C는 새로 접수하지 못함

        assertError(() -> service.saveAnalysisStarted(5L, "A", 12L, "videos/5/12/timeline.json", "r1"),
                ErrorCode.ANALYSIS_START_RETRY); // A가 늦게 성공해도 저장 안 함
        assertThat(uploading.getStatus()).isEqualTo(AttemptStatus.UPLOADING);

        service.saveAnalysisStarted(5L, b.token(), 12L, "videos/5/12/timeline.json", "r1"); // B만 저장
        verify(attemptRepository, org.mockito.Mockito.atLeastOnce()).lockAnalysisStart(AttemptService.ANALYSIS_START_LOCK);
        assertThat(uploading.getStatus()).isEqualTo(AttemptStatus.ANALYZING);
        assertThat(uploading.getEngineReportId()).isEqualTo("r1");
        verify(dailyUsageLimiter).recordUsed(UsageFeature.ANALYSIS); // 오늘 사용량은 B의 접수 한 번만
    }

    @Test
    void 멱등_키는_처음_접수는_1_주소_만료로_다시_접수하면_2() {
        Attempt attempt = Attempt.uploaded(proposal, 1);
        org.springframework.test.util.ReflectionTestUtils.setField(attempt, "id", 5L);
        org.springframework.test.util.ReflectionTestUtils.setField(attempt, "createdAt", LocalDateTime.of(2026, 12, 2, 0, 0));
        // 1796169600 = 2026-12-02 00:00 (UTC로 센 초) — 회차를 만든 시각이 달라지면 키도 달라짐
        assertThat(attempt.nextAnalysisRequestKey(12L)).isEqualTo("proposal-7-attempt-5-video-12-1796169600-1");
        assertThat(attempt.nextAnalysisRequestKey(13L)).isEqualTo("proposal-7-attempt-5-video-13-1796169600-1"); // 다른 영상이면 다른 키 (#133 인서 님)
        attempt.markAnalyzing("r1");
        assertThat(attempt.nextAnalysisRequestKey(12L)).isEqualTo("proposal-7-attempt-5-video-12-1796169600-2");
    }

    // ── AI 코치가 물을 리포트 (리포트 화면과 같은 규칙) ──

    @Test
    void AI_코치는_끝난_회차의_엔진_리포트_id로_묻고_분석_중이거나_실패면_막음() {
        Attempt done = Attempt.imported(proposal, 1, "engine-1", "0.9", 4.0, 300.0, LocalDateTime.now(), "{}");
        Attempt analyzing = Attempt.uploaded(proposal, 2);
        analyzing.markAnalyzing("engine-2");
        Attempt failed = Attempt.uploaded(proposal, 3);
        failed.markFailed(AttemptFailReason.ANALYSIS_FAILED);
        when(attemptRepository.findById(1L)).thenReturn(Optional.of(done));
        when(attemptRepository.findById(2L)).thenReturn(Optional.of(analyzing));
        when(attemptRepository.findById(3L)).thenReturn(Optional.of(failed));

        assertThat(service.getReportEngineId(7L, 1L)).isEqualTo("engine-1");
        assertThatThrownBy(() -> service.getReportEngineId(7L, 2L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.REPORT_NOT_READY);
        assertThatThrownBy(() -> service.getReportEngineId(7L, 3L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ATTEMPT_ANALYSIS_FAILED);
    }
}
