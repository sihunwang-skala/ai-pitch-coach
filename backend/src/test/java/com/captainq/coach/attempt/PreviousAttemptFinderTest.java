package com.captainq.coach.attempt;

import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;

class PreviousAttemptFinderTest {

    private final PreviousAttemptFinder finder = new PreviousAttemptFinder();

    @Test
    void 앞_회차가_없으면_빈값() {
        Attempt first = attempt(1, AttemptStatus.DONE, "v1", 3.2);

        Optional<Attempt> result = finder.findPreviousComparable(first, List.of(first));

        assertThat(result).isEmpty();
    }

    @Test
    void 바로_앞_회차를_고름() {
        Attempt first = attempt(1, AttemptStatus.DONE, "v1", 3.2);
        Attempt second = attempt(2, AttemptStatus.DONE, "v1", 3.5);
        Attempt third = attempt(3, AttemptStatus.DONE, "v1", 3.9);

        Optional<Attempt> result = finder.findPreviousComparable(third, List.of(first, second, third));

        assertThat(result).contains(second);
    }

    @Test
    void 분석이_끝나지_않은_회차는_건너뜀() {
        Attempt first = attempt(1, AttemptStatus.DONE, "v1", 3.2);
        Attempt second = attempt(2, AttemptStatus.FAILED, null, null);
        Attempt third = attempt(3, AttemptStatus.DONE, "v1", 3.9);

        Optional<Attempt> result = finder.findPreviousComparable(third, List.of(first, second, third));

        assertThat(result).contains(first);
    }

    @Test
    void 평가_기준이_다르면_비교하지_않음() {
        Attempt first = attempt(1, AttemptStatus.DONE, "v1", 3.2);
        Attempt second = attempt(2, AttemptStatus.DONE, "v2", 3.5);
        Attempt third = attempt(3, AttemptStatus.DONE, "v1", 3.9);

        Optional<Attempt> result = finder.findPreviousComparable(third, List.of(first, second, third));

        assertThat(result).contains(first);
    }

    // 테스트용 회차 만들기 — proposal은 이 규칙과 상관없어서 null로 둔다
    private Attempt attempt(int attemptNo, AttemptStatus status, String rubricVersion, Double totalScore) {
        Attempt attempt = Attempt.uploaded(null, attemptNo);
        if (status == AttemptStatus.DONE) {
            // 상태 전이 가드 때문에 UPLOADING → ANALYZING → DONE 순서로만 만들 수 있음
            attempt.markAnalyzing("engine-" + attemptNo);
            attempt.markDone("engine-" + attemptNo, rubricVersion, totalScore, null, null);
        } else if (status == AttemptStatus.FAILED) {
            attempt.markFailed(AttemptFailReason.ANALYSIS_FAILED);
        }
        return attempt;
    }
}
