package com.captainq.coach.home;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.attempt.ReportDigest;
import com.captainq.coach.attempt.ReportDigestReader;
import com.captainq.coach.document.DocumentRepository;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.home.dto.ProposalHomeView;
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
    private final ProposalHomeService service =
            new ProposalHomeService(proposalRepository, attemptRepository, documentRepository, reportDigestReader);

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
    void 없는_제안이면_PROPOSAL_NOT_FOUND() {
        when(proposalRepository.findById(9L)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.getHome(9L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);
        verify(documentRepository, never()).findByProposalIdAndType(9L, DocumentType.SLIDES);
    }
}
