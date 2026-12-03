package com.captainq.coach.practice;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.engine.dto.EnginePracticeResult;
import com.captainq.coach.practice.dto.PracticeView;
import com.captainq.coach.proposal.Proposal;
import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;

import java.time.LocalDateTime;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;

// 저장한 엔진 결과 → PracticeView (C6). 엔진이 비운 칸은 계약 모양대로 채우고, 임대가 끝난 분석은 UPLOADING으로
class PracticeViewsTest {

    private final LocalDateTime now = LocalDateTime.now();

    @Test
    void 엔진이_비운_칸은_빈_목록_판정_보류_쉼_비교_UNAVAILABLE로_채우고_몸짓은_늘_NOT_MEASURED() {
        Practice practice = practice();
        practice.claim("t1", now.plusSeconds(180));
        practice.complete("t1", "{}");
        EnginePracticeResult sparse = new EnginePracticeResult("말한 문장", 3.0, null,
                new EnginePracticeResult.Check(true, null, null), null, null, null, "SOMETHING", null);

        PracticeView.Result result = PracticeViews.of(practice, 1, now, sparse).result();

        assertThat(result.content()).isEqualTo(new PracticeView.Check(null, List.of(), List.of()));
        assertThat(result.lineCheck().ok()).isTrue();
        assertThat(result.lineCheck().missing()).isEmpty();
        assertThat(result.pauseComparison().status()).isEqualTo("UNAVAILABLE");
        assertThat(result.pauseComparison().deltaSec()).isNull();
        assertThat(result.pauses()).isEmpty();
        assertThat(result.gesture()).isEqualTo("NOT_MEASURED");
        assertThat(result.original()).isNull();
    }

    @Test
    void 임대가_끝난_분석은_UPLOADING으로_보이고_결과는_DONE일_때만() {
        Practice practice = practice();
        practice.claim("t1", now.minusSeconds(1));

        PracticeView view = PracticeViews.of(practice, 0, now, null);

        assertThat(view.status()).isEqualTo(PracticeStatus.UPLOADING);
        assertThat(view.result()).isNull();
        assertThat(practice.holds("t1")).isTrue(); // 늦게 온 응답도 다른 접수가 없으면 이 토큰으로 저장됨
    }

    @Test
    void 내_토큰이_아니면_상태를_못_바꿈() {
        Practice practice = practice();
        practice.claim("new", now.plusSeconds(180));

        assertThat(practice.release("old")).isFalse();
        practice.complete("old", "{}");
        practice.fail("old", "AUDIO_REJECTED");

        assertThat(practice.getStatus()).isEqualTo(PracticeStatus.ANALYZING);
        assertThat(practice.getResultJson()).isNull();
    }

    private static Practice practice() {
        Attempt attempt = Attempt.uploaded(mock(Proposal.class), 1);
        ReflectionTestUtils.setField(attempt, "id", 5L);
        Practice practice = Practice.requested(attempt, "M1", 1, "대사", 10);
        ReflectionTestUtils.setField(practice, "id", 12L);
        practice.assignAudioKey("webm");
        assertThat(practice.getAudioKey()).isEqualTo("practices/5/12.webm");
        return practice;
    }
}
