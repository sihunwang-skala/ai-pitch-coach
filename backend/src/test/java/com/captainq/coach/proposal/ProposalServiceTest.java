package com.captainq.coach.proposal;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.attempt.AttemptStatus;
import com.captainq.coach.document.Document;
import com.captainq.coach.document.DocumentRepository;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.attempt.AnalysisProperties;
import java.time.Duration;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.KeyMessageRepository;
import com.captainq.coach.live.LiveSessionRepository;
import com.captainq.coach.live.QaReportRepository;
import com.captainq.coach.practice.PracticeRepository;
import com.captainq.coach.proposal.dto.ProposalCreateRequest;
import com.captainq.coach.proposal.dto.ProposalSummaryResponse;
import com.captainq.coach.proposal.dto.ProposalUpdateRequest;
import com.captainq.coach.qa.QaQuestionRepository;
import com.captainq.coach.script.ScriptSlideRepository;
import com.captainq.coach.video.Video;
import com.captainq.coach.video.VideoRepository;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.mockito.InOrder;

import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.tuple;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class ProposalServiceTest {

    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final AttemptRepository attemptRepository = mock(AttemptRepository.class);
    private final DocumentRepository documentRepository = mock(DocumentRepository.class);
    private final VideoRepository videoRepository = mock(VideoRepository.class);
    private final QaQuestionRepository qaQuestionRepository = mock(QaQuestionRepository.class);
    private final KeyMessageRepository keyMessageRepository = mock(KeyMessageRepository.class);
    private final ScriptSlideRepository scriptSlideRepository = mock(ScriptSlideRepository.class);
    private final ProposalCleanup proposalCleanup = mock(ProposalCleanup.class);
    private final LiveSessionRepository liveSessionRepository = mock(LiveSessionRepository.class);
    private final QaReportRepository qaReportRepository = mock(QaReportRepository.class);
    private final AnalysisProperties limits = new AnalysisProperties(Duration.ofHours(2), 2, 1, Duration.ofMinutes(5));
    private final PracticeRepository practiceRepository = mock(PracticeRepository.class);
    private final ProposalService service = new ProposalService(proposalRepository, attemptRepository,
            documentRepository, videoRepository, qaQuestionRepository, keyMessageRepository, scriptSlideRepository,
            liveSessionRepository, qaReportRepository, practiceRepository, proposalCleanup, limits,
            mock(ProposalAccess.class));

    @Test
    void 내_제안_목록은_단계_점수를_계산하고_발표일이_지난_제안만_지난_발표() {
        ProposalAccess access = mock(ProposalAccess.class);
        when(access.currentUserId()).thenReturn(Optional.of(3L));
        ProposalService listing = new ProposalService(proposalRepository, attemptRepository, documentRepository,
                videoRepository, qaQuestionRepository, keyMessageRepository, scriptSlideRepository,
                liveSessionRepository, qaReportRepository, practiceRepository, proposalCleanup, limits, access);
        LocalDate today = LocalDate.now(ZoneId.of("Asia/Seoul"));
        Proposal rehearsed = mock(Proposal.class); // 자료 올림 + 리허설 끝, 발표는 오늘 → 아직 진행 중
        when(rehearsed.getId()).thenReturn(1L);
        when(rehearsed.getStatus()).thenReturn(ProposalStatus.IN_PROGRESS);
        when(rehearsed.getPresentationDate()).thenReturn(today);
        Proposal past = mock(Proposal.class); // 아무것도 안 함, 발표는 어제 → 지난 발표
        when(past.getId()).thenReturn(2L);
        when(past.getStatus()).thenReturn(ProposalStatus.IN_PROGRESS);
        when(past.getPresentationDate()).thenReturn(today.minusDays(1));
        when(proposalRepository.findAllByOwnerIdOrderByUpdatedAtDesc(3L)).thenReturn(List.of(rehearsed, past));
        when(documentRepository.findByProposalIdAndType(1L, DocumentType.SLIDES)).thenReturn(Optional.of(mock(Document.class)));
        when(documentRepository.findByProposalIdAndType(2L, DocumentType.SLIDES)).thenReturn(Optional.empty());
        Attempt done = Attempt.imported(Proposal.builder().title("t").build(), 1, "e-1", "0.9", 4.0, 300.0,
                LocalDateTime.now(), "{}");
        Attempt uploading = Attempt.uploaded(Proposal.builder().title("t").build(), 2); // 분석 전 회차는 점수에 안 씀
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(1L)).thenReturn(List.of(done, uploading));
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(2L)).thenReturn(List.of());
        when(qaReportRepository.existsByProposalId(1L)).thenReturn(true); // 질의응답 연습까지 함 → 카드 ④ ✓

        List<ProposalSummaryResponse> list = listing.getProposals();

        assertThat(list).extracting("currentStep", "latestScore", "status", "qaPracticed").containsExactly(
                tuple(4, 75, ProposalStatus.IN_PROGRESS, true),
                tuple(1, null, ProposalStatus.COMPLETED, false));
    }

    @Test
    void 제안을_지우면_딸린_영상_회차_문서_질문_메시지를_먼저_지운다() {
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));

        service.deleteProposal(7L);

        InOrder order = inOrder(videoRepository, attemptRepository, documentRepository, qaQuestionRepository,
                keyMessageRepository, scriptSlideRepository, proposalRepository);
        order.verify(videoRepository).deleteAll(List.of());
        order.verify(attemptRepository).deleteAllByProposalId(7L);
        order.verify(documentRepository).deleteAllByProposalId(7L);
        order.verify(qaQuestionRepository).deleteAllByProposalId(7L);
        order.verify(keyMessageRepository).deleteAllByProposalId(7L); // 빠지면 메시지가 있는 제안은 FK에 걸려 못 지움
        order.verify(scriptSlideRepository).deleteAllByProposalId(7L); // 스크립트도 같은 이유
        order.verify(proposalRepository).delete(proposal);
    }

    @Test
    void 없는_제안을_지우려_하면_PROPOSAL_NOT_FOUND() {
        when(proposalRepository.findById(9L)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.deleteProposal(9L))
                .isInstanceOf(BusinessException.class)
                .extracting(error -> ((BusinessException) error).getErrorCode())
                .isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);

        verify(attemptRepository, never()).deleteAllByProposalId(anyLong());
        verify(proposalRepository, never()).delete(any(Proposal.class));
    }

    @Test
    void 분석_중인_회차가_있으면_지우지_않고_409() {
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        Attempt analyzing = Attempt.uploaded(null, 1);
        analyzing.markAnalyzing("engine-1"); // UPLOADING → ANALYZING
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of(analyzing));

        assertThatThrownBy(() -> service.deleteProposal(7L))
                .isInstanceOf(BusinessException.class)
                .extracting(error -> ((BusinessException) error).getErrorCode())
                .isEqualTo(ErrorCode.PROPOSAL_ANALYZING);

        verify(attemptRepository, never()).deleteAllByProposalId(anyLong());
        verify(proposalRepository, never()).delete(any(Proposal.class));
    }

    @Test
    void 제안을_지우면_영상과_문서_파일도_지운다() {
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        Video analyzed = video("videos/3/12/original.mp4", "videos/3/12/timeline.json");
        Video notAnalyzed = video("videos/3/13/original.webm", null); // 분석 전이라 timeline이 없는 영상
        when(videoRepository.findAllByAttemptProposalId(7L)).thenReturn(List.of(analyzed, notAnalyzed));
        Document document = mock(Document.class);
        when(document.getStorageKey()).thenReturn("proposals/7/RFP/v1.pdf");
        Document slides = mock(Document.class); // 장표 그림 2장을 만들어 둔 발표 자료 (문서 5번 v3)
        when(slides.getStorageKey()).thenReturn("proposals/7/SLIDES/v3.pptx");
        when(slides.getId()).thenReturn(5L);
        when(slides.getVersion()).thenReturn(3);
        when(slides.getPreviewPages()).thenReturn(2);
        when(documentRepository.findAllByProposalId(7L)).thenReturn(List.of(document, slides));

        service.deleteProposal(7L);

        verify(videoRepository).deleteAll(List.of(analyzed, notAnalyzed));
        // 없는 timeline 키(null), 그림이 없는 문서로는 작업을 만들지 않음
        assertThat(scheduled(ProposalCleanupKind.OBJECT_KEY)).containsExactly(
                "videos/3/12/original.mp4", "videos/3/12/timeline.json", "videos/3/13/original.webm",
                "slides/7/5-v3/1.jpg", "slides/7/5-v3/2.jpg");
        assertThat(scheduled(ProposalCleanupKind.DOCUMENT_KEY))
                .containsExactly("proposals/7/RFP/v1.pdf", "proposals/7/SLIDES/v3.pptx");
    }

    @Test
    void 분석_중이라_막히면_파일도_지우지_않는다() {
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        Attempt analyzing = Attempt.uploaded(null, 1);
        analyzing.markAnalyzing("engine-1");
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of(analyzing));

        assertThatThrownBy(() -> service.deleteProposal(7L)).isInstanceOf(BusinessException.class);

        verify(proposalCleanup, never()).schedule(any());
        verify(proposalCleanup, never()).scheduleLater(any());
    }

    @Test
    void 제안을_지우면_우리_앱에서_분석한_회차의_엔진_리포트만_지운다() { // #63 인서님 리뷰
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        Attempt analyzed = Attempt.uploaded(null, 1);
        analyzed.markAnalyzing("r1");
        analyzed.markDone("r1", "0.8", 3.2, 28.7, "{}");
        Attempt imported = Attempt.imported(null, 2, "engine-1", "0.8", 4.1, 300.0, LocalDateTime.now(), "{}");
        Attempt uploading = Attempt.uploaded(null, 3); // 분석 전이라 엔진 리포트가 없음
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L))
                .thenReturn(List.of(analyzed, imported, uploading));

        service.deleteProposal(7L);

        assertThat(scheduled(ProposalCleanupKind.ENGINE_REPORT)).containsExactly("r1");
    }

    @Test
    void 제안을_지우면_엔진_발표_건도_지운다() { // 안건 6 A — 첫 분석 때 연결된 정답지
        Proposal proposal = mock(Proposal.class);
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));

        service.deleteProposal(7L);

        assertThat(scheduled(ProposalCleanupKind.ENGINE_PROJECT)).containsExactly("p1");
    }

    @Test
    void 연결된_엔진_발표_건이_없으면_지우지_않는다() { // 분석을 한 번도 안 한 제안
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));

        service.deleteProposal(7L);

        assertThat(scheduled(ProposalCleanupKind.ENGINE_PROJECT)).isEmpty();
    }

    @Test
    void 제안을_지우면_키가_안_남은_파일까지_제안_폴더째_지운다() { // 보안 점검표 3번 — 옛 버전 문서·장표 그림, 끝내지 않은 업로드
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        Attempt first = mock(Attempt.class);
        when(first.getId()).thenReturn(3L);
        when(first.getStatus()).thenReturn(AttemptStatus.DONE);
        Attempt second = mock(Attempt.class);
        when(second.getId()).thenReturn(4L);
        when(second.getStatus()).thenReturn(AttemptStatus.UPLOADING);
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of(first, second));

        service.deleteProposal(7L);

        assertThat(scheduled(ProposalCleanupKind.OBJECT_FOLDER)).containsExactly(
                "proposals/7/", "proposals/staging/7/", "slides/7/", "videos/3/", "practices/3/", "videos/4/", "practices/4/");
    }

    @Test
    void 제안을_지우면_Q와A_서버의_발표도_한_번씩_지운다() { // 받아쓰기 세션 번호 = talk_id, 리포트 쪽 번호와 겹치면 한 번만
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        when(liveSessionRepository.findEngineLiveIdsByProposalId(7L)).thenReturn(List.of("live-1", "live-2"));
        when(qaReportRepository.findTalkIdsByProposalId(7L)).thenReturn(List.of("live-2", "talk-9"));

        service.deleteProposal(7L);

        assertThat(scheduled(ProposalCleanupKind.QA_TALK)).containsExactly("live-1", "live-2", "talk-9");
        // 엔진 받아쓰기 세션은 세션 줄의 번호만 (리포트 쪽 talk_id·attempt-{id}는 엔진 번호가 아님)
        assertThat(scheduled(ProposalCleanupKind.ENGINE_LIVE_SESSION)).containsExactly("live-1", "live-2");
    }

    @Test
    void 영상을_올린_회차로_Q와A를_시작하고_리포트를_안_열었어도_그_발표를_지운다() { // #256 지원 님 P2 — talk_id "attempt-{회차 id}"
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        Attempt uploadedDone = mock(Attempt.class); // 영상을 올려 분석이 끝난 회차 — 받아쓰기 세션도 저장한 리포트도 없음
        when(uploadedDone.getId()).thenReturn(3L);
        when(uploadedDone.getStatus()).thenReturn(AttemptStatus.DONE);
        Attempt notAnalyzed = mock(Attempt.class); // 분석 전이면 Q&A를 시작할 수 없음
        when(notAnalyzed.getId()).thenReturn(4L);
        when(notAnalyzed.getStatus()).thenReturn(AttemptStatus.UPLOADING);
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of(uploadedDone, notAnalyzed));
        when(liveSessionRepository.findEngineLiveIdsByProposalId(7L)).thenReturn(List.of());
        when(qaReportRepository.findTalkIdsByProposalId(7L)).thenReturn(List.of());

        service.deleteProposal(7L);

        assertThat(scheduled(ProposalCleanupKind.QA_TALK)).containsExactly("attempt-3");
        assertThat(scheduled(ProposalCleanupKind.ENGINE_LIVE_SESSION)).isEmpty();
    }

    @Test
    void 제안을_지우면_올리는_중이던_부분_연습_녹음_폴더도_늦은_정리를_따로_남긴다() { // W-B5 C6
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        LocalDateTime since = LocalDateTime.now().minusMinutes(15);
        when(proposalCleanup.uploadUrlLiveSince()).thenReturn(since);
        when(practiceRepository.findAttemptIdsWithLiveUpload(7L, since)).thenReturn(List.of(3L));
        List<ProposalCleanupTask> late = List.of(ProposalCleanupTask.notBefore(7L, ProposalCleanupKind.OBJECT_FOLDER,
                "practices/3/", LocalDateTime.now().plusHours(3)));
        when(proposalCleanup.latePracticeFolderTasks(7L, List.of(3L))).thenReturn(late);

        service.deleteProposal(7L);

        verify(proposalCleanup).scheduleLater(late);
    }

    @Test
    void 제안을_지우면_업로드_중이던_영상의_늦은_폴더_정리를_따로_남긴다() { // #256 지원 님 승인 코멘트
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        Video pending = video("videos/3/12/original.webm", null);
        when(videoRepository.findAllByAttemptProposalId(7L)).thenReturn(List.of(pending));
        List<ProposalCleanupTask> late = List.of(ProposalCleanupTask.notBefore(7L, ProposalCleanupKind.OBJECT_FOLDER,
                "videos/3/", LocalDateTime.now().plusHours(3)));
        when(proposalCleanup.lateVideoFolderTasks(7L, List.of(pending))).thenReturn(late);

        service.deleteProposal(7L);

        verify(proposalCleanup).scheduleLater(late); // 바로 하는 정리(schedule)와 따로
    }

    @Test
    void 분석_중이라_막히면_폴더와_Q와A_발표도_지우지_않는다() {
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        Attempt analyzing = Attempt.uploaded(null, 1);
        analyzing.markAnalyzing("engine-1");
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of(analyzing));
        when(liveSessionRepository.findEngineLiveIdsByProposalId(7L)).thenReturn(List.of("live-1"));

        assertThatThrownBy(() -> service.deleteProposal(7L)).isInstanceOf(BusinessException.class);

        verify(proposalCleanup, never()).schedule(any());
    }

    @Test
    void 분석_중이라_막히면_엔진_리포트도_지우지_않는다() {
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        Attempt analyzing = Attempt.uploaded(null, 1);
        analyzing.markAnalyzing("engine-1");
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of(analyzing));

        assertThatThrownBy(() -> service.deleteProposal(7L)).isInstanceOf(BusinessException.class);

        verify(proposalCleanup, never()).schedule(any());
    }

    @Test
    void 엔진에_보내는_중인_회차도_제안_삭제를_막는다() {
        Proposal proposal = mock(Proposal.class);
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal));
        Attempt uploading = Attempt.uploaded(proposal, 1);
        uploading.claimAnalysis(LocalDateTime.now(), "claim");
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of(uploading));
        assertThatThrownBy(() -> service.deleteProposal(7L)).isInstanceOf(BusinessException.class);
        verify(proposalCleanup, never()).schedule(any());
    }

    // 제안 삭제가 정리 작업으로 넘긴 대상 (그 종류만, 넘긴 순서대로)
    @SuppressWarnings("unchecked")
    private List<String> scheduled(ProposalCleanupKind kind) {
        ArgumentCaptor<List<ProposalCleanupTask>> captor = ArgumentCaptor.forClass(List.class);
        verify(proposalCleanup).schedule(captor.capture());
        assertThat(captor.getValue()).allSatisfy(task -> assertThat(task.getProposalId()).isEqualTo(7L));
        return captor.getValue().stream().filter(task -> task.getKind() == kind).map(ProposalCleanupTask::getTarget).toList();
    }

    // 키만 정해 둔 가짜 영상
    private Video video(String storageKey, String timelineKey) {
        Video video = mock(Video.class);
        when(video.getStorageKey()).thenReturn(storageKey);
        when(video.getTimelineKey()).thenReturn(timelineKey);
        return video;
    }

    // 제안 전략 (#304): 만들기 요청 → 엔티티, 고치기 → 상세 응답까지 값이 그대로 오가는지 (#305 리포트가 이 값을 씀)
    @Test
    void 제안_전략은_만들기_고치기_상세에서_그대로_오감() {
        Proposal proposal = new ProposalCreateRequest("전략 시험", null, null, null, 20, 10,
                PresentationStrategy.PERSUASIVE).toEntity();
        assertThat(proposal.getPresentationStrategy()).isEqualTo(PresentationStrategy.PERSUASIVE);

        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        service.updateProposal(7L, new ProposalUpdateRequest("전략 시험", null, null, null, 20, 10,
                PresentationStrategy.CORPORATE));
        assertThat(service.getProposal(7L).presentationStrategy()).isEqualTo(PresentationStrategy.CORPORATE);

        // PATCH는 폼 값 전체라 null을 보내면 '안 고름'으로 바뀜
        service.updateProposal(7L, new ProposalUpdateRequest("전략 시험", null, null, null, 20, 10, null));
        assertThat(service.getProposal(7L).presentationStrategy()).isNull();
    }
}
