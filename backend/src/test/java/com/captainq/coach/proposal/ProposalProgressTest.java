package com.captainq.coach.proposal;

import com.captainq.coach.attempt.Attempt;
import org.junit.jupiter.api.Test;

import java.time.LocalDateTime;

import static org.assertj.core.api.Assertions.assertThat;

// 내 제안 카드의 준비 단계·최근 점수 — 제안 홈과 같은 규칙 (스크립트는 선택이라 지금 단계가 되지 않음)
class ProposalProgressTest {

    private final Proposal proposal = Proposal.builder().title("신사업 제안").build();

    @Test
    void 발표_자료가_없으면_1단계_리허설을_했어도() {
        Attempt done = Attempt.imported(proposal, 1, "engine-1", "0.9", 4.0, 300.0, LocalDateTime.now(), "{}");

        assertThat(ProposalProgress.of(false, null)).isEqualTo(new ProposalProgress(1, null));
        assertThat(ProposalProgress.of(false, done).currentStep()).isEqualTo(1);
    }

    @Test
    void 자료를_올렸고_리허설_전이면_3단계() {
        assertThat(ProposalProgress.of(true, null)).isEqualTo(new ProposalProgress(3, null));
    }

    @Test
    void 리허설을_끝냈으면_4단계와_100점_점수() {
        Attempt done = Attempt.imported(proposal, 1, "engine-1", "0.9", 4.0, 300.0, LocalDateTime.now(), "{}");

        assertThat(ProposalProgress.of(true, done)).isEqualTo(new ProposalProgress(4, 75)); // 5점 4.0 = 100점 75
    }
}
