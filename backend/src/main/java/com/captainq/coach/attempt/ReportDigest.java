package com.captainq.coach.attempt;

/**
 * 끝난 회차 하나를 제안 홈에 보여 줄 만큼만 줄인 것 (ReportDigestReader가 만듦).
 * 엔진 칸이 없는 리포트면 그 값은 null — 0과 "모름"을 나누려고 (컨벤션 3절)
 */
public record ReportDigest(
        Long attemptId,
        int attemptNo,
        Double durationSec,         // 발표 시간(초). Attempt에 저장해 둔 값
        Integer messagesDelivered,  // 꼭 전달할 메시지 중 말한 수. 메시지를 안 정하고 분석했으면 null
        Integer messagesTotal,
        String firstMissedMessage,  // 빠뜨린 메시지 중 첫 번째 글 (홈 할 일 "○○ 꼭 말하기"). 없으면 null
        Integer fillerCount,        // 군말 횟수 (metrics.filler_count, 옛 리포트는 events.fillers 개수)
        Boolean fillerInRange       // 군말이 기준 안인지 (전달력 항목의 filler_per_min 지표 점수 5점 = 기준 안). 모르면 null
) {}
