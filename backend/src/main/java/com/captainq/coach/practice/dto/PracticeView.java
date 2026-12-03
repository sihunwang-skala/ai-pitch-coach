package com.captainq.coach.practice.dto;

import com.captainq.coach.practice.PracticeStatus;

import java.time.LocalDateTime;
import java.util.List;

/**
 * 부분 연습 한 번 (C6 PracticeView). result는 DONE일 때만, 엔진 결과(snake_case)를 이 모양(camelCase)으로 바꿔서
 */
public record PracticeView(
        Long practiceId,
        Long attemptId,
        String messageId,
        int tryNo,
        long completedCount,      // 같은 회차·메시지의 DONE 수 (조회할 때 셈)
        String line,
        PracticeStatus status,    // 임대가 끝난 ANALYZING은 UPLOADING으로 (같은 녹음으로 다시 접수)
        String failReason,
        LocalDateTime createdAt,
        Result result
) {

    public record Result(
            String saidText,
            Double durationSec,
            Check content,          // 서버가 고정한 원문 조건 대비 실제 발언
            Check lineCheck,        // 사용자가 읽으려 한 대사 대비 실제 발언
            PauseComparison pauseComparison,
            List<Pause> pauses,
            Double rateSps,
            String gesture,         // 늘 NOT_MEASURED (음성만 녹음)
            Original original       // 원래 회차의 같은 메시지 구간. 못 찾으면 null
    ) {
    }

    public record Check(Boolean ok, List<String> missing, List<String> changed) {
    }

    public record PauseComparison(String status, Double originalSec, Double currentSec, Double deltaSec) {
    }

    public record Pause(String afterText, Double sec) {
    }

    public record Original(String quote, Double t0, Double t1, Double rateSps, List<Pause> pauses) {
    }
}
