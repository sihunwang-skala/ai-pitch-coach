package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.AttemptStatusResponse;
import com.captainq.coach.coachingplan.CoachingPlanSnapshot;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineJob;
import com.captainq.coach.engine.dto.EngineReportHeader;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.live.LiveQaRelay;
import com.captainq.coach.proposal.PresentationStrategy;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.video.Video;
import com.captainq.coach.video.VideoRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.util.ReflectionTestUtils;
import tools.jackson.databind.json.JsonMapper;

import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

// 상태 확인(화면 5초 + 서버 주기 확인)이 엔진 상태에 따라 맞는 일을 하는지
class AttemptAnalysisServiceTest {

    private static final String DONE_REPORT = """
            {"schemaVersion": "1.2", "status": "DONE", "id": "r1", "rubric_version": "0.8", "total": 4.1, "duration": 300.0}
            """;
    private static final String EXPIRED_REPORT = """
            {"schemaVersion": "1.2", "status": "FAILED", "id": "r1", "error": {"code": "MediaUrlExpired", "message": "만료"}}
            """;
    private static final String TOO_LONG_REPORT = """
            {"schemaVersion": "1.2", "status": "FAILED", "id": "r1", "error": {"code": "VideoTooLong", "message": "길이"}}
            """;
    private static final String FAILED_REPORT = """
            {"schemaVersion": "1.2", "status": "FAILED", "id": "r1", "error": {"code": "ValueError", "message": "영상 없음"}}
            """;

    private final AttemptRepository attemptRepository = mock(AttemptRepository.class);
    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final VideoRepository videoRepository = mock(VideoRepository.class);
    private final AttemptService attemptService = mock(AttemptService.class);
    private final EngineClient engineClient = mock(EngineClient.class);
    private final ObjectStorage objectStorage = mock(ObjectStorage.class);
    private final EngineProjectLinker engineProjectLinker = mock(EngineProjectLinker.class);
    private final LiveQaRelay liveQaRelay = mock(LiveQaRelay.class);
    private final CoachingPlanSnapshot coachingPlanSnapshot = mock(CoachingPlanSnapshot.class);
    private final AttemptAnalysisService service = new AttemptAnalysisService(attemptRepository, proposalRepository,
            videoRepository, attemptService, engineClient, objectStorage, JsonMapper.builder().build(),
            new AnalysisProperties(Duration.ofHours(2), 2, 1, Duration.ofMinutes(5)), engineProjectLinker, liveQaRelay,
            coachingPlanSnapshot);

    private final Proposal proposal = mock(Proposal.class);
    private Attempt attempt;

    @BeforeEach
    void setUp() {
        when(proposal.getId()).thenReturn(7L);
        when(proposal.getTitle()).thenReturn("신사업 제안");
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        attempt = Attempt.uploaded(proposal, 2);
        ReflectionTestUtils.setField(attempt, "id", 3L);
        attempt.markAnalyzing("r1");
        when(attemptRepository.findById(3L)).thenReturn(Optional.of(attempt));
    }

    @Test
    void 아직_분석_중이면_아무것도_저장하지_않음() {
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("running", "전사 중", "TRANSCRIBING"));

        service.refreshStatus(7L, 3L);

        verify(engineClient, never()).fetchReport(anyString());
        verifyNoInteractions(attemptService);
    }

    @Test
    void 끝났으면_리포트를_받아_저장() {
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("done", "완료", null));
        when(engineClient.fetchReport("r1")).thenReturn(DONE_REPORT);

        service.refreshStatus(7L, 3L);

        verify(attemptService).saveAnalysisDone(eq(3L), any(EngineReportHeader.class), eq(DONE_REPORT));
        verify(liveQaRelay).sendQaMaterials(3L, DONE_REPORT); // 저장한 뒤 질문 재료를 Q&A로 (실시간 받아쓰기한 회차만 실제로 보냄)
    }

    @Test
    void 다른_회차나_다른_제안의_리포트가_오면_저장하지_않고_실패로_끝냄() { // 보안 점검 #34
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("done", "완료", null));
        String otherAttempt = """
                {"schemaVersion": "1.2", "status": "DONE", "id": "r1", "attemptId": "99", "total": 4.1}
                """;
        when(engineClient.fetchReport("r1")).thenReturn(otherAttempt);

        service.refreshStatus(7L, 3L);

        verify(attemptService, never()).saveAnalysisDone(anyLong(), any(), anyString());
        verify(attemptService).saveAnalysisFailed(3L, AttemptFailReason.ANALYSIS_FAILED);
    }

    @Test
    void 다른_제안의_엔진_발표_건_리포트면_저장하지_않음() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("done", "완료", null));
        String otherProject = """
                {"schemaVersion": "1.2", "status": "DONE", "id": "r1", "attemptId": "3", "project_id": "p2", "total": 4.1}
                """;
        when(engineClient.fetchReport("r1")).thenReturn(otherProject);

        service.refreshStatus(7L, 3L);

        verify(attemptService, never()).saveAnalysisDone(anyLong(), any(), anyString());
        verify(attemptService).saveAnalysisFailed(3L, AttemptFailReason.ANALYSIS_FAILED);
    }

    @Test
    void 회차와_발표_건이_맞으면_저장() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("done", "완료", null));
        String mine = """
                {"schemaVersion": "1.2", "status": "DONE", "id": "r1", "attemptId": "3", "project_id": "p1", "total": 4.1}
                """;
        when(engineClient.fetchReport("r1")).thenReturn(mine);

        service.refreshStatus(7L, 3L);

        verify(attemptService).saveAnalysisDone(eq(3L), any(EngineReportHeader.class), eq(mine));
    }

    @Test
    void 영상_주소가_만료되면_새_주소로_한_번_다시_요청() {
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("error", "MediaUrlExpired", null));
        when(engineClient.fetchReport("r1")).thenReturn(EXPIRED_REPORT);
        Video video = Video.requested(attempt, "video/mp4", 100);
        video.assignStorageKey("videos/3/12/original.mp4");
        video.assignTimelineKey("videos/3/12/timeline.json");
        org.springframework.test.util.ReflectionTestUtils.setField(video, "id", 12L);
        when(videoRepository.findTopByAttemptIdAndTimelineKeyIsNotNullOrderByIdDesc(3L)).thenReturn(Optional.of(video));
        when(objectStorage.get("videos/3/12/timeline.json")).thenReturn("{}".getBytes(StandardCharsets.UTF_8));
        when(objectStorage.createDownloadUrl("videos/3/12/original.mp4")).thenReturn("https://s3/new-url");
        when(engineClient.requestAnalysis(eq("https://s3/new-url"), eq("{}"), anyString(), eq(3L), eq("proposal-7-attempt-3-video-12-0-2"))).thenReturn("r2");

        service.refreshStatus(7L, 3L);

        verify(attemptService).saveReanalysis(3L, "r1", "r2"); // 바꾸기 전 id도 넘겨서 겹친 다시 요청을 거름
        verify(attemptService, never()).saveAnalysisFailed(anyLong(), any());
    }

    @Test
    void 다시_요청한_것도_만료되면_VIDEO_URL_EXPIRED로_실패() {
        attempt.markReanalyzing("r2"); // 이미 한 번 다시 요청함
        when(engineClient.fetchJob("r2")).thenReturn(new EngineJob("error", "MediaUrlExpired", null));
        when(engineClient.fetchReport("r2")).thenReturn(EXPIRED_REPORT);

        service.refreshStatus(7L, 3L);

        verify(attemptService).saveAnalysisFailed(3L, AttemptFailReason.VIDEO_URL_EXPIRED);
        verify(engineClient, never()).requestAnalysis(anyString(), anyString(), anyString(), anyLong(), anyString());
    }

    @Test
    void 그_밖의_실패는_ANALYSIS_FAILED() {
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("error", "영상 없음", null));
        when(engineClient.fetchReport("r1")).thenReturn(FAILED_REPORT);

        service.refreshStatus(7L, 3L);

        verify(attemptService).saveAnalysisFailed(3L, AttemptFailReason.ANALYSIS_FAILED);
    }

    @Test
    void 영상이_너무_길면_다시_요청하지_않고_VIDEO_TOO_LONG() { // 엔진 #118
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("error", "영상이 20분을 넘음", null));
        when(engineClient.fetchReport("r1")).thenReturn(TOO_LONG_REPORT);

        service.refreshStatus(7L, 3L);

        verify(attemptService).saveAnalysisFailed(3L, AttemptFailReason.VIDEO_TOO_LONG);
        verify(engineClient, never()).requestAnalysis(anyString(), anyString(), anyString(), anyLong(), anyString());
    }

    @Test
    void 엔진_실패_코드를_화면_이유로() {
        assertThat(AttemptFailReason.fromEngineCode("VideoTooLong")).isEqualTo(AttemptFailReason.VIDEO_TOO_LONG);
        assertThat(AttemptFailReason.fromEngineCode("VideoLengthUnknown")).isEqualTo(AttemptFailReason.VIDEO_UNREADABLE);
        assertThat(AttemptFailReason.fromEngineCode("ValueError")).isEqualTo(AttemptFailReason.ANALYSIS_FAILED);
        assertThat(AttemptFailReason.fromEngineCode(null)).isEqualTo(AttemptFailReason.ANALYSIS_FAILED);
    }

    @Test
    void 엔진이_작업을_모르면_실패로_끝냄() {
        when(engineClient.fetchJob("r1")).thenThrow(new BusinessException(ErrorCode.ENGINE_REPORT_NOT_FOUND));

        service.refreshStatus(7L, 3L);

        verify(attemptService).saveAnalysisFailed(3L, AttemptFailReason.ANALYSIS_FAILED);
    }

    @Test
    void 엔진이_잠깐_안_닿으면_그대로_두고_다음에_다시() {
        when(engineClient.fetchJob("r1")).thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        service.refreshStatus(7L, 3L);

        verifyNoInteractions(attemptService);
    }

    @Test
    void 끝났는데_리포트_받기가_잠깐_안_되면_그대로_두고_다음에_다시() { // 인서님 리뷰 1: 화면에 502가 가지 않게
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("done", "완료", null));
        when(engineClient.fetchReport("r1")).thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        service.refreshStatus(7L, 3L);

        verifyNoInteractions(attemptService);
    }

    @Test
    void 다시_요청하려는데_저장소가_잠깐_안_되면_그대로_두고_다음에_다시() {
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("error", "MediaUrlExpired", null));
        when(engineClient.fetchReport("r1")).thenReturn(EXPIRED_REPORT);
        Video video = Video.requested(attempt, "video/mp4", 100);
        video.assignStorageKey("videos/3/12/original.mp4");
        video.assignTimelineKey("videos/3/12/timeline.json");
        when(videoRepository.findTopByAttemptIdAndTimelineKeyIsNotNullOrderByIdDesc(3L)).thenReturn(Optional.of(video));
        when(objectStorage.get("videos/3/12/timeline.json"))
                .thenThrow(new BusinessException(ErrorCode.STORAGE_UNAVAILABLE));

        service.refreshStatus(7L, 3L);

        verifyNoInteractions(attemptService);
    }

    @Test
    void 리포트를_읽을_수_없으면_실패로_끝냄() {
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("done", "완료", null));
        when(engineClient.fetchReport("r1")).thenReturn("리포트 아님");

        service.refreshStatus(7L, 3L);

        verify(attemptService).saveAnalysisFailed(3L, AttemptFailReason.ANALYSIS_FAILED);
    }

    @Test
    void 제한_시간이_지나도_진행_중이면_실패로_끝냄() { // 인서님 리뷰 3
        ReflectionTestUtils.setField(attempt, "analysisStartedAt", LocalDateTime.now().minusHours(3));
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("running", "전사 중", "TRANSCRIBING"));

        service.refreshStatus(7L, 3L);

        verify(attemptService).saveAnalysisFailed(3L, AttemptFailReason.ANALYSIS_FAILED);
    }

    @Test
    void 제한_시간이_지나도_엔진이_계속_안_닿으면_실패로_끝냄() {
        ReflectionTestUtils.setField(attempt, "analysisStartedAt", LocalDateTime.now().minusHours(3));
        when(engineClient.fetchJob("r1")).thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        service.refreshStatus(7L, 3L);

        verify(attemptService).saveAnalysisFailed(3L, AttemptFailReason.ANALYSIS_FAILED);
    }

    @Test
    void 제한_시간이_지났어도_끝난_분석은_저장() {
        ReflectionTestUtils.setField(attempt, "analysisStartedAt", LocalDateTime.now().minusHours(3));
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("done", "완료", null));
        when(engineClient.fetchReport("r1")).thenReturn(DONE_REPORT);

        service.refreshStatus(7L, 3L);

        verify(attemptService).saveAnalysisDone(eq(3L), any(EngineReportHeader.class), eq(DONE_REPORT));
        verify(attemptService, never()).saveAnalysisFailed(anyLong(), any());
    }

    @Test
    void 분석_중이면_엔진이_알려_준_단계를_실어_보냄() { // 분석 중 모달의 단계 표시 (엔진 #66)
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("running", "음성 특징 계산 중", "MEASURING"));

        assertThat(service.refreshStatus(7L, 3L).stage()).isEqualTo("MEASURING");
    }

    @Test
    void 엔진이_잠깐_안_닿으면_단계는_비움() {
        when(engineClient.fetchJob("r1")).thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        assertThat(service.refreshStatus(7L, 3L).stage()).isNull();
    }

    @Test
    void 분석을_시작하면_timeline에_엔진_발표_건_번호를_넣어_보내고_저장함() { // 안건 6 A
        Attempt uploading = Attempt.uploaded(proposal, 4);
        ReflectionTestUtils.setField(uploading, "id", 5L);
        when(attemptRepository.findById(5L)).thenReturn(Optional.of(uploading));
        Video video = Video.requested(uploading, "video/mp4", 100);
        ReflectionTestUtils.setField(video, "id", 12L);
        video.assignStorageKey("videos/5/12/original.mp4");
        video.markUploaded(100);
        when(videoRepository.findById(12L)).thenReturn(Optional.of(video));
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(objectStorage.createDownloadUrl("videos/5/12/original.mp4")).thenReturn("https://s3/get");
        when(engineClient.requestAnalysis(anyString(), anyString(), anyString(), eq(5L), anyString())).thenReturn("r9");
        when(attemptService.claimAnalysis(5L)).thenReturn(AnalysisClaim.acquired("t1"));
        // 브라우저가 다른 project_id를 보내도 서버가 아는 번호로 덮어씀
        MockMultipartFile timeline = new MockMultipartFile("timeline", "timeline.json", "application/json",
                "{\"fps\": 10, \"project_id\": \"engine-ui\"}".getBytes(StandardCharsets.UTF_8));

        service.startAnalysis(7L, 5L, 12L, timeline);

        ArgumentCaptor<String> sent = ArgumentCaptor.forClass(String.class);
        verify(engineClient).requestAnalysis(eq("https://s3/get"), sent.capture(), anyString(), eq(5L), eq("proposal-7-attempt-5-video-12-0-1"));
        assertThat(sent.getValue()).contains("\"project_id\":\"p1\"").contains("\"fps\":10")
                .contains("\"coaching_plans\":[]"); // 고른 사전 코칭이 없는 회차
        ArgumentCaptor<byte[]> stored = ArgumentCaptor.forClass(byte[].class);
        verify(objectStorage).put(eq("videos/5/12/timeline.json"), stored.capture(), eq("application/json"));
        assertThat(new String(stored.getValue(), StandardCharsets.UTF_8)).isEqualTo(sent.getValue()); // 다시 요청할 때도 같은 발표 건
        verify(liveQaRelay).linkAttempt(eq(7L), any(), eq(5L)); // 실시간 받아쓰기 세션이 있으면 이 회차와 이어 둠
    }

    // ── 발표 유형 → timeline.context (W-B2, 계약 C1·C3) ──

    // 분석을 시작하고 엔진에 보낸 timeline 글자를 돌려줌 (저장소에 넣은 글자와 같은지도 확인)
    private String startWith(PresentationStrategy strategy, String timelineJson) {
        uploadedAttemptWithVideo();
        when(proposal.getPresentationStrategy()).thenReturn(strategy);
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(objectStorage.createDownloadUrl("videos/5/12/original.mp4")).thenReturn("https://s3/get");
        when(engineClient.requestAnalysis(anyString(), anyString(), anyString(), eq(5L), anyString())).thenReturn("r9");
        when(attemptService.claimAnalysis(5L)).thenReturn(AnalysisClaim.acquired("t1"));

        service.startAnalysis(7L, 5L, 12L, new MockMultipartFile("timeline", "timeline.json", "application/json",
                timelineJson.getBytes(StandardCharsets.UTF_8)));

        ArgumentCaptor<String> sent = ArgumentCaptor.forClass(String.class);
        verify(engineClient).requestAnalysis(anyString(), sent.capture(), anyString(), eq(5L), anyString());
        ArgumentCaptor<byte[]> stored = ArgumentCaptor.forClass(byte[].class);
        verify(objectStorage).put(eq("videos/5/12/timeline.json"), stored.capture(), eq("application/json"));
        assertThat(new String(stored.getValue(), StandardCharsets.UTF_8)).isEqualTo(sent.getValue());
        return sent.getValue();
    }

    @Test
    void 설득형이면_context는_request() {
        assertThat(startWith(PresentationStrategy.PERSUASIVE, "{}")).contains("\"context\":[\"request\"]");
    }

    @Test
    void 청중_참여형이면_context는_engagement() {
        assertThat(startWith(PresentationStrategy.ENGAGEMENT, "{}")).contains("\"context\":[\"engagement\"]");
    }

    @Test
    void 기업_발표예전_값이면_context는_빈_목록() {
        assertThat(startWith(PresentationStrategy.CORPORATE, "{}")).contains("\"context\":[]");
    }

    @Test
    void 유형을_안_골랐으면_context는_빈_목록() {
        assertThat(startWith(null, "{}")).contains("\"context\":[]");
    }

    @Test
    void 브라우저가_보낸_context는_무시하고_서버의_유형으로_덮어씀() { // project_id와 같은 방식
        String sent = startWith(PresentationStrategy.ENGAGEMENT, "{\"fps\": 10, \"context\": [\"apology\", \"request\"]}");

        assertThat(sent).contains("\"context\":[\"engagement\"]").contains("\"fps\":10").doesNotContain("apology");
    }

    @Test
    void 유형이_없을_때_브라우저가_보낸_context도_지움() {
        assertThat(startWith(null, "{\"context\": [\"apology\"]}")).contains("\"context\":[]").doesNotContain("apology");
    }

    @Test
    void 다시_요청은_저장된_timeline의_context를_그대로_씀() { // 회차별 기준 보존 — 그 뒤에 유형을 바꿔도 이 회차는 처음 값
        when(proposal.getPresentationStrategy()).thenReturn(PresentationStrategy.ENGAGEMENT);
        when(engineClient.fetchJob("r1")).thenReturn(new EngineJob("error", "MediaUrlExpired", null));
        when(engineClient.fetchReport("r1")).thenReturn(EXPIRED_REPORT);
        Video video = Video.requested(attempt, "video/mp4", 100);
        video.assignStorageKey("videos/3/12/original.mp4");
        video.assignTimelineKey("videos/3/12/timeline.json");
        ReflectionTestUtils.setField(video, "id", 12L);
        when(videoRepository.findTopByAttemptIdAndTimelineKeyIsNotNullOrderByIdDesc(3L)).thenReturn(Optional.of(video));
        String storedTimeline = "{\"project_id\":\"p1\",\"context\":[\"request\"]}";
        when(objectStorage.get("videos/3/12/timeline.json")).thenReturn(storedTimeline.getBytes(StandardCharsets.UTF_8));
        when(objectStorage.createDownloadUrl("videos/3/12/original.mp4")).thenReturn("https://s3/new-url");
        when(engineClient.requestAnalysis(anyString(), anyString(), anyString(), eq(3L), anyString())).thenReturn("r2");

        service.refreshStatus(7L, 3L);

        verify(engineClient).requestAnalysis(eq("https://s3/new-url"), eq(storedTimeline), anyString(), eq(3L), anyString());
    }

    @Test
    void 분석을_시작하면_회차에_고정한_사전_코칭을_timeline_coaching_plans로_보냄() { // W-B8 C9
        Attempt uploading = Attempt.uploaded(proposal, 4);
        ReflectionTestUtils.setField(uploading, "id", 5L);
        when(attemptRepository.findById(5L)).thenReturn(Optional.of(uploading));
        Video video = Video.requested(uploading, "video/mp4", 100);
        ReflectionTestUtils.setField(video, "id", 12L);
        video.assignStorageKey("videos/5/12/original.mp4");
        video.markUploaded(100);
        when(videoRepository.findById(12L)).thenReturn(Optional.of(video));
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(objectStorage.createDownloadUrl("videos/5/12/original.mp4")).thenReturn("https://s3/get");
        when(engineClient.requestAnalysis(anyString(), anyString(), anyString(), eq(5L), anyString())).thenReturn("r9");
        when(attemptService.claimAnalysis(5L)).thenReturn(AnalysisClaim.acquired("t1"));
        when(coachingPlanSnapshot.timelinePlans(5L)).thenReturn(List.of(Map.of(
                "message_id", "M4", "kind", "PAUSE", "anchor_text", "무중단 전환")));
        // 브라우저가 보낸 coaching_plans는 믿지 않고 서버가 고정한 값으로 덮어씀
        MockMultipartFile timeline = new MockMultipartFile("timeline", "timeline.json", "application/json",
                "{\"fps\": 10, \"coaching_plans\": [{\"message_id\": \"M9\"}]}".getBytes(StandardCharsets.UTF_8));

        service.startAnalysis(7L, 5L, 12L, timeline);

        ArgumentCaptor<String> sent = ArgumentCaptor.forClass(String.class);
        verify(engineClient).requestAnalysis(eq("https://s3/get"), sent.capture(), anyString(), eq(5L), anyString());
        assertThat(sent.getValue()).contains("\"message_id\":\"M4\"").contains("\"kind\":\"PAUSE\"")
                .doesNotContain("M9");
        ArgumentCaptor<byte[]> stored = ArgumentCaptor.forClass(byte[].class);
        verify(objectStorage).put(eq("videos/5/12/timeline.json"), stored.capture(), eq("application/json"));
        assertThat(new String(stored.getValue(), StandardCharsets.UTF_8)).isEqualTo(sent.getValue()); // 재분석도 같은 목표
    }

    @Test
    void timeline이_JSON_객체가_아니면_엔진에_보내지_않고_400() {
        Attempt uploading = Attempt.uploaded(proposal, 4);
        ReflectionTestUtils.setField(uploading, "id", 5L);
        when(attemptRepository.findById(5L)).thenReturn(Optional.of(uploading));
        Video video = Video.requested(uploading, "video/mp4", 100);
        video.markUploaded(100);
        when(videoRepository.findById(12L)).thenReturn(Optional.of(video));
        MockMultipartFile timeline = new MockMultipartFile("timeline", "timeline.json", "application/json",
                "[1, 2]".getBytes(StandardCharsets.UTF_8));

        org.assertj.core.api.Assertions.assertThatThrownBy(() -> service.startAnalysis(7L, 5L, 12L, timeline))
                .isInstanceOf(BusinessException.class);
        verifyNoInteractions(engineProjectLinker); // 잘못된 요청에 엔진 발표 건을 만들지 않음
        verify(engineClient, never()).requestAnalysis(anyString(), anyString(), anyString(), anyLong(), anyString());
    }

    @Test
    void 분석_중이_아니면_엔진에_묻지_않음() {
        Attempt uploading = Attempt.uploaded(proposal, 4);
        when(attemptRepository.findById(5L)).thenReturn(Optional.of(uploading));

        service.refreshStatus(7L, 5L);

        verifyNoInteractions(engineClient);
    }

    // ── 분석 시작 선점 ──

    private Attempt uploadedAttemptWithVideo() {
        Attempt uploading = Attempt.uploaded(proposal, 4);
        ReflectionTestUtils.setField(uploading, "id", 5L);
        when(attemptRepository.findById(5L)).thenReturn(Optional.of(uploading));
        Video video = Video.requested(uploading, "video/mp4", 100);
        ReflectionTestUtils.setField(video, "id", 12L);
        video.assignStorageKey("videos/5/12/original.mp4");
        video.markUploaded(100);
        when(videoRepository.findById(12L)).thenReturn(Optional.of(video));
        return uploading;
    }

    @Test
    void 이_제안_회차의_세션으로_확인_안_된_받아쓰기_번호는_엔진에_보내지_않음() { // 보안 점검 #34
        uploadedAttemptWithVideo();
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(objectStorage.createDownloadUrl("videos/5/12/original.mp4")).thenReturn("https://s3/get");
        when(engineClient.requestAnalysis(anyString(), anyString(), anyString(), eq(5L), anyString())).thenReturn("r9");
        when(attemptService.claimAnalysis(5L)).thenReturn(AnalysisClaim.acquired("t1"));
        when(liveQaRelay.linkAttempt(eq(7L), any(), eq(5L))).thenReturn(false); // 남의 제안 세션이거나 이미 다른 회차에 이어짐
        MockMultipartFile withLive = new MockMultipartFile("timeline", "timeline.json", "application/json",
                "{\"fps\": 10, \"live_caption\": {\"live_id\": \"other-live\"}}".getBytes(StandardCharsets.UTF_8));

        service.startAnalysis(7L, 5L, 12L, withLive);

        ArgumentCaptor<String> sent = ArgumentCaptor.forClass(String.class);
        verify(engineClient).requestAnalysis(anyString(), sent.capture(), anyString(), eq(5L), anyString());
        assertThat(sent.getValue()).doesNotContain("live_caption").doesNotContain("other-live").contains("\"fps\":10");
    }

    @Test
    void 확인된_받아쓰기_번호는_그대로_보냄() {
        uploadedAttemptWithVideo();
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(objectStorage.createDownloadUrl("videos/5/12/original.mp4")).thenReturn("https://s3/get");
        when(engineClient.requestAnalysis(anyString(), anyString(), anyString(), eq(5L), anyString())).thenReturn("r9");
        when(attemptService.claimAnalysis(5L)).thenReturn(AnalysisClaim.acquired("t1"));
        when(liveQaRelay.linkAttempt(eq(7L), any(), eq(5L))).thenReturn(true);
        MockMultipartFile withLive = new MockMultipartFile("timeline", "timeline.json", "application/json",
                "{\"live_caption\": {\"live_id\": \"my-live\"}}".getBytes(StandardCharsets.UTF_8));

        service.startAnalysis(7L, 5L, 12L, withLive);

        ArgumentCaptor<String> sent = ArgumentCaptor.forClass(String.class);
        verify(engineClient).requestAnalysis(anyString(), sent.capture(), anyString(), eq(5L), anyString());
        assertThat(sent.getValue()).contains("my-live");
    }

    @Test
    void 보관한_영상은_엔진_호출_없이_저장하고_같은_회차로_나중에_분석() {
        Attempt attempt = uploadedAttemptWithVideo();
        when(attemptRepository.findByIdForUpdate(5L)).thenReturn(Optional.of(attempt));
        assertThat(service.saveRecording(7L, 5L, 12L, timeline()).status()).isEqualTo(AttemptStatus.UPLOADING);
        String key = "videos/5/12/timeline.json";
        verify(objectStorage).put(eq(key), any(), eq("application/json"));
        verifyNoInteractions(engineProjectLinker, engineClient, liveQaRelay);
        when(objectStorage.get(key)).thenReturn("{\"fps\":10}".getBytes(StandardCharsets.UTF_8));
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(objectStorage.createDownloadUrl(anyString())).thenReturn("https://storage.example/video");
        when(attemptService.claimAnalysis(5L)).thenReturn(AnalysisClaim.acquired("token"));
        service.startAnalysis(7L, 5L, 12L, null);
        verify(engineClient).requestAnalysis(anyString(), anyString(), anyString(), eq(5L), anyString());
    }

    @Test
    void 기기_지표_없이_이미_올라간_구형_영상도_회차_그대로_분석() {
        uploadedAttemptWithVideo();
        when(objectStorage.createDownloadUrl(anyString())).thenReturn("https://storage.example/video");
        when(attemptService.claimAnalysis(5L)).thenReturn(AnalysisClaim.acquired("token"));
        service.startAnalysis(7L, 5L, 12L, null);
        var timeline = ArgumentCaptor.forClass(String.class);
        verify(engineClient).requestAnalysis(anyString(), timeline.capture(), anyString(), eq(5L), anyString());
        assertThat(timeline.getValue()).contains("\"frames\":[]");
    }

    private static MockMultipartFile timeline() {
        return new MockMultipartFile("timeline", "timeline.json", "application/json",
                "{\"fps\": 10}".getBytes(StandardCharsets.UTF_8));
    }

    @Test
    void 이미_시작된_회차를_또_시작하면_엔진을_부르지_않고_지금_상태() { // 지원 님: 중복 요청에는 기존 상태
        Attempt analyzing = Attempt.uploaded(proposal, 4);
        analyzing.markAnalyzing("r1");
        when(attemptRepository.findById(5L)).thenReturn(Optional.of(analyzing));

        assertThat(service.startAnalysis(7L, 5L, 12L, timeline()).status()).isEqualTo(AttemptStatus.ANALYZING);
        verifyNoInteractions(engineClient);
        verify(attemptService, never()).claimAnalysis(anyLong());
    }

    @Test
    void 다른_요청이_먼저_선점했으면_엔진을_부르지_않음() { // 같은 회차 요청이 동시에 옴 → 늦은 쪽
        Attempt uploading = uploadedAttemptWithVideo();
        AttemptStatusResponse current = AttemptStatusResponse.from(uploading);
        when(attemptService.claimAnalysis(5L)).thenReturn(AnalysisClaim.alreadyStarted(current));

        assertThat(service.startAnalysis(7L, 5L, 12L, timeline())).isSameAs(current);
        verifyNoInteractions(engineProjectLinker);
        verify(engineClient, never()).requestAnalysis(anyString(), anyString(), anyString(), anyLong(), anyString());
    }

    @Test
    void 엔진_요청이_실패하면_선점을_풀고_오류를_그대로() {
        uploadedAttemptWithVideo();
        when(attemptService.claimAnalysis(5L)).thenReturn(AnalysisClaim.acquired("t1"));
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(objectStorage.createDownloadUrl(anyString())).thenReturn("https://s3/get");
        when(engineClient.requestAnalysis(anyString(), anyString(), anyString(), eq(5L), anyString()))
                .thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        org.assertj.core.api.Assertions.assertThatThrownBy(() -> service.startAnalysis(7L, 5L, 12L, timeline()))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
        verify(attemptService).releaseAnalysisClaim(5L, "t1");
        verify(attemptService, never()).saveAnalysisStarted(anyLong(), anyString(), anyLong(), anyString(), anyString());
    }

    @Test
    void 엔진이_접수하고_응답만_사라져도_다시_시작하면_같은_멱등_키로_보내_첫_작업_id를_저장() { // #133 지원 님 P1
        uploadedAttemptWithVideo();
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(objectStorage.createDownloadUrl(anyString())).thenReturn("https://s3/get");
        when(attemptService.claimAnalysis(5L)).thenReturn(AnalysisClaim.acquired("t1"), AnalysisClaim.acquired("t2"));
        // 1번째: 엔진은 접수했지만 응답이 사라짐(연결 끊김) → 2번째: 같은 키라 엔진이 처음 작업 id r1을 돌려줌
        when(engineClient.requestAnalysis(anyString(), anyString(), anyString(), eq(5L), anyString()))
                .thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE))
                .thenReturn("r1");

        org.assertj.core.api.Assertions.assertThatThrownBy(() -> service.startAnalysis(7L, 5L, 12L, timeline()))
                .isInstanceOf(BusinessException.class);
        verify(attemptService).releaseAnalysisClaim(5L, "t1"); // 다시 시작할 수 있게 풀기
        service.startAnalysis(7L, 5L, 12L, timeline());

        ArgumentCaptor<String> keys = ArgumentCaptor.forClass(String.class);
        verify(engineClient, org.mockito.Mockito.times(2))
                .requestAnalysis(anyString(), anyString(), anyString(), eq(5L), keys.capture());
        assertThat(keys.getAllValues()).containsExactly("proposal-7-attempt-5-video-12-0-1", "proposal-7-attempt-5-video-12-0-1"); // 같은 접수 = 같은 키
        verify(attemptService).saveAnalysisStarted(eq(5L), eq("t2"), eq(12L), anyString(), eq("r1"));
    }

    @Test
    void 저장이_막히면_내_선점만_풀고_오류를_그대로() { // 선점이 만료돼 다른 요청이 넘겨받은 경우
        uploadedAttemptWithVideo();
        when(engineProjectLinker.ensureProject(7L)).thenReturn("p1");
        when(objectStorage.createDownloadUrl(anyString())).thenReturn("https://s3/get");
        when(attemptService.claimAnalysis(5L)).thenReturn(AnalysisClaim.acquired("A"));
        when(engineClient.requestAnalysis(anyString(), anyString(), anyString(), eq(5L), anyString())).thenReturn("r1");
        when(attemptService.saveAnalysisStarted(eq(5L), eq("A"), anyLong(), anyString(), anyString()))
                .thenThrow(new BusinessException(ErrorCode.ANALYSIS_START_RETRY));

        org.assertj.core.api.Assertions.assertThatThrownBy(() -> service.startAnalysis(7L, 5L, 12L, timeline()))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ANALYSIS_START_RETRY);
        verify(attemptService).releaseAnalysisClaim(5L, "A"); // A 표시로만 → 넘겨받은 B의 선점은 그대로 (AttemptServiceTest)
    }
}
