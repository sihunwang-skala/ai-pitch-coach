package com.captainq.coach.attempt;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.time.LocalDateTime;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 리포트 조회의 문지기 검사: 주소의 제안과 회차가 맞는지, 리포트가 있는 상태인지
class AttemptServiceTest {

    private final AttemptRepository attemptRepository = mock(AttemptRepository.class);
    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final ReportAssembler reportAssembler = mock(ReportAssembler.class);
    private final AttemptService service = new AttemptService(attemptRepository, proposalRepository, reportAssembler);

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
        analyzing.markAnalyzing();
        when(attemptRepository.findById(3L)).thenReturn(Optional.of(analyzing));

        assertError(() -> service.getReport(7L, 3L), ErrorCode.REPORT_NOT_READY);
    }

    @Test
    void 분석에_실패했으면_409_다시_올리기() {
        Attempt failed = Attempt.uploaded(proposal, 1);
        failed.markFailed();
        when(attemptRepository.findById(3L)).thenReturn(Optional.of(failed));

        assertError(() -> service.getReport(7L, 3L), ErrorCode.ATTEMPT_ANALYSIS_FAILED);
    }

    private void assertError(Runnable call, ErrorCode expected) {
        assertThatThrownBy(call::run)
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode")
                .isEqualTo(expected);
    }
}
