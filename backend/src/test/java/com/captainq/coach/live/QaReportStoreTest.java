package com.captainq.coach.live;

import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.Test;

import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class QaReportStoreTest {
    @Test
    void delayedResponseFromTheOldTalkDoesNotOverwriteReviewState() {
        var reports = mock(QaReportRepository.class);
        var state = mock(QaReviewStateRepository.class);
        var proposals = mock(ProposalRepository.class);
        var sessions = mock(LiveSessionService.class);
        var store = new QaReportStore(reports, state, proposals, sessions);
        when(proposals.findByIdForUpdate(7L)).thenReturn(Optional.of(mock(Proposal.class)));
        when(sessions.findCurrentTalk(7L)).thenReturn(Optional.of(
                new LiveSessionService.QaTalkSource(10L, "current", "{}")));

        assertThat(store.saveReviewState(7L, "previous", "{}")).isFalse();

        verifyNoInteractions(state, reports);
    }
}
