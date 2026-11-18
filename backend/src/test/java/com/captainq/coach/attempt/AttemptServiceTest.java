package com.captainq.coach.attempt;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.video.Video;
import com.captainq.coach.video.VideoRepository;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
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
    private final ObjectStorage objectStorage = mock(ObjectStorage.class);
    private final AttemptService service = new AttemptService(
            attemptRepository, proposalRepository, reportAssembler, videoRepository, objectStorage);

    private final Proposal proposal = mock(Proposal.class);

    @BeforeEach
    void setUp() {
        when(proposal.getId()).thenReturn(7L);
        when(proposal.getTitle()).thenReturn("신사업 제안");
    }

    @Test
    void 분석이_끝난_회차면_리포트를_만듦() {
        Attempt done = Attempt.imported(proposal, 1, "engine-1", "0.8", 4.1, 300.0, LocalDateTime.now(), "{}");
        when(attemptRepository.findById(3L)).thenReturn(Optional.of(done));

        service.getReport(7L, 3L);

        verify(reportAssembler).assemble(done, "신사업 제안");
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
        verify(reportAssembler, never()).assemble(any(), any());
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
    void 업로드_중인_회차를_취소하면_영상_줄과_파일까지_지움() { // TODO(cancelAttempt)를 채우면 통과
        Attempt uploading = Attempt.uploaded(proposal, 4);
        Video video = Video.requested(uploading, "video/mp4", 100);
        video.assignStorageKey("videos/3/12/original.mp4");
        when(attemptRepository.findById(3L)).thenReturn(Optional.of(uploading));
        when(videoRepository.findAllByAttemptId(3L)).thenReturn(List.of(video));

        service.cancelAttempt(7L, 3L);

        verify(videoRepository).deleteAll(List.of(video));
        verify(attemptRepository).delete(uploading);
        verify(objectStorage).delete("videos/3/12/original.mp4");
    }

    @Test
    void 분석_중인_회차는_취소할_수_없음() { // TODO(cancelAttempt)를 채우면 통과
        Attempt analyzing = Attempt.uploaded(proposal, 4);
        analyzing.markAnalyzing("engine-1");
        when(attemptRepository.findById(3L)).thenReturn(Optional.of(analyzing));

        assertError(() -> service.cancelAttempt(7L, 3L), ErrorCode.ATTEMPT_INVALID_STATUS);
        verify(attemptRepository, never()).delete(any());
        verify(objectStorage, never()).delete(anyString());
    }

    private void assertError(Runnable call, ErrorCode expected) {
        assertThatThrownBy(call::run)
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode")
                .isEqualTo(expected);
    }
}
