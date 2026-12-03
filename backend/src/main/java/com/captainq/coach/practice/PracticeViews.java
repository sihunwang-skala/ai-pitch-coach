package com.captainq.coach.practice;

import com.captainq.coach.engine.dto.EnginePracticeResult;
import com.captainq.coach.practice.dto.PracticeView;

import java.time.LocalDateTime;
import java.util.List;

/**
 * 저장한 엔진 결과(snake_case, EnginePracticeResult 모양) → 화면 PracticeView(camelCase, C6).
 * 엔진이 비운 칸은 계약 모양을 지키게 채움 (목록 []·판정 null·쉼 비교 UNAVAILABLE). 몸짓은 늘 NOT_MEASURED (음성만 녹음)
 */
final class PracticeViews {

    static final String GESTURE_NOT_MEASURED = "NOT_MEASURED";

    private PracticeViews() {
    }

    static PracticeView of(Practice practice, long completedCount, LocalDateTime now, EnginePracticeResult result) {
        PracticeStatus status = practice.visibleStatus(now);
        return new PracticeView(practice.getId(), practice.getAttempt().getId(), practice.getMessageId(),
                practice.getTryNo(), completedCount, practice.getLine(), status, practice.getFailReason(),
                practice.getCreatedAt(), status == PracticeStatus.DONE && result != null ? result(result) : null);
    }

    private static PracticeView.Result result(EnginePracticeResult result) {
        return new PracticeView.Result(result.saidText(), result.durationSec(), check(result.content()),
                check(result.lineCheck()), pauseComparison(result.pauseComparison()), pauses(result.pauses()),
                result.rateSps(), GESTURE_NOT_MEASURED, original(result.original()));
    }

    private static PracticeView.Check check(EnginePracticeResult.Check check) {
        if (check == null) {
            return new PracticeView.Check(null, List.of(), List.of());
        }
        return new PracticeView.Check(check.ok(), orEmpty(check.missing()), orEmpty(check.changed()));
    }

    private static PracticeView.PauseComparison pauseComparison(EnginePracticeResult.PauseComparison comparison) {
        if (comparison == null || comparison.status() == null) {
            return new PracticeView.PauseComparison("UNAVAILABLE", null, null, null);
        }
        return new PracticeView.PauseComparison(comparison.status(), comparison.originalSec(),
                comparison.currentSec(), comparison.deltaSec());
    }

    private static List<PracticeView.Pause> pauses(List<EnginePracticeResult.Pause> pauses) {
        return pauses == null ? List.of()
                : pauses.stream().map(pause -> new PracticeView.Pause(pause.afterText(), pause.sec())).toList();
    }

    private static PracticeView.Original original(EnginePracticeResult.Original original) {
        if (original == null) {
            return null;
        }
        return new PracticeView.Original(original.quote(), original.t0(), original.t1(), original.rateSps(),
                pauses(original.pauses()));
    }

    private static List<String> orEmpty(List<String> values) {
        return values == null ? List.of() : values;
    }
}
