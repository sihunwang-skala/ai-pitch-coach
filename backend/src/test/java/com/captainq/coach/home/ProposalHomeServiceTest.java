package com.captainq.coach.home;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.attempt.ReportDigest;
import com.captainq.coach.attempt.ReportDigestReader;
import com.captainq.coach.document.Document;
import com.captainq.coach.document.DocumentRepository;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.home.dto.ProposalHomeView;
import com.captainq.coach.live.QaReportRepository;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.Test;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.tuple;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 제안 홈 — 끝난 회차만 숫자로, 분석 중 여부, 발표 자료 여부
class ProposalHomeServiceTest {

    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final AttemptRepository attemptRepository = mock(AttemptRepository.class);
    private final DocumentRepository documentRepository = mock(DocumentRepository.class); // 기본: 발표 자료 없음
    private final ReportDigestReader reportDigestReader = mock(ReportDigestReader.class);
    private final QaReportRepository qaReportRepository = mock(QaReportRepository.class); // 기본: 질의응답 연습 안 함
    private final ProposalHomeService service = new ProposalHomeService(proposalRepository, attemptRepository,
            documentRepository, reportDigestReader, qaReportRepository);

    private final Proposal proposal = Proposal.builder().title("신사업 제안").presentationMinutes(15).build();

    @Test
    void 끝난_회차만_숫자로_싣고_분석_중인_회차가_있으면_알려_줌() {
        Attempt done = Attempt.imported(proposal, 1, "engine-1", "0.9", 4.0, 300.0, LocalDateTime.now(), "{}");
        Attempt analyzing = Attempt.uploaded(proposal, 2);
        analyzing.markAnalyzing("engine-2"); // 업로드 끝 → 분석 중
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of(done, analyzing));
        when(reportDigestReader.read(done))
                .thenReturn(new ReportDigest(1L, 1, 300.0, 4, 5, "보안 인증 확보", 14, false));

        ProposalHomeView home = service.getHome(7L);

        assertThat(home.presentationMinutes()).isEqualTo(15);
        assertThat(home.analyzing()).isTrue();
        assertThat(home.slidesUploaded()).isFalse();
        assertThat(home.slidePageCount()).isNull();
        assertThat(home.attempts()).extracting("attemptNo", "messagesDelivered", "fillerCount")
                .containsExactly(tuple(1, 4, 14));
        verify(reportDigestReader, never()).read(analyzing); // 리포트가 없는 회차는 읽지 않음
    }

    @Test
    void 질의응답_리포트가_있으면_연습한_것으로_보고_할_일에서_뺌() {
        Attempt done = Attempt.imported(proposal, 1, "engine-1", "0.9", 4.0, 300.0, LocalDateTime.now(), "{}");
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of(done));
        when(reportDigestReader.read(done)).thenReturn(new ReportDigest(1L, 1, 300.0, 5, 5, null, 0, true));
        when(qaReportRepository.existsByProposalId(7L)).thenReturn(true);

        ProposalHomeView home = service.getHome(7L);

        assertThat(home.qaPracticed()).isTrue();
        assertThat(home.todos()).extracting("target").doesNotContain(HomeTodoTarget.QA);
    }

    @Test
    void 없는_제안이면_PROPOSAL_NOT_FOUND() {
        when(proposalRepository.findById(9L)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.getHome(9L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);
        verify(documentRepository, never()).findByProposalIdAndType(9L, DocumentType.SLIDES);
    }

    @Test
    void 영상을_올리는_중이어도_분석_중으로_봐서_첫_리허설을_권하지_않음() { // #115 리뷰 1
        Attempt uploading = Attempt.uploaded(proposal, 1); // 방금 만든 회차, 아직 UPLOADING
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of(uploading));

        ProposalHomeView home = service.getHome(7L);

        assertThat(home.analyzing()).isTrue();
        assertThat(home.todos()).extracting("title").doesNotContain("첫 리허설 하기");
    }

    @Test
    void 오래전에_올리다_그만둔_회차는_올리는_중이_아님() { // 탭을 닫으면 UPLOADING이 그대로 남음
        Attempt abandoned = Attempt.uploaded(proposal, 1);
        LocalDateTime later = LocalDateTime.now().plus(ProposalHomeService.UPLOAD_IN_PROGRESS).plusMinutes(1);

        assertThat(abandoned.isUploadInProgress(ProposalHomeService.UPLOAD_IN_PROGRESS, LocalDateTime.now())).isTrue();
        assertThat(abandoned.isUploadInProgress(ProposalHomeService.UPLOAD_IN_PROGRESS, later)).isFalse();
    }

    @Test
    void 발표_자료를_올렸는데_장_수를_모르면_장_수는_null() { // #115 리뷰 2: 0을 "모름"으로 쓰지 않음
        Document slides = mock(Document.class);
        // 장 수 추출 전 = null. 직접 정해야 함: mock은 Integer 같은 숫자 감싼 타입에 null이 아니라 0을 돌려줌
        when(slides.getPageCount()).thenReturn(null);
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(7L)).thenReturn(List.of());
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slides));

        ProposalHomeView home = service.getHome(7L);

        assertThat(home.slidesUploaded()).isTrue();
        assertThat(home.slidePageCount()).isNull();
    }
}
