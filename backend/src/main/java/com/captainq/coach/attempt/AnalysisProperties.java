package com.captainq.coach.attempt;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.time.Duration;

// application.yaml의 analysis.* 설정값 (주기 확인 간격 analysis.poll-interval-ms는 @Scheduled가 바로 읽음)
@ConfigurationProperties(prefix = "analysis")
public record AnalysisProperties(
        Duration maxDuration,  // 분석을 처음 요청한 뒤 이 시간이 지나도 안 끝나면 실패로 끝냄 (예 2h)
        int maxInFlight,       // 팀 전체에서 동시에 진행할 수 있는 분석 수. 넘으면 429 ANALYSIS_QUEUE_FULL
        int maxInFlightPerUser, // 한 사용자(제안 주인)가 동시에 진행할 수 있는 분석 수. 넘으면 429 ANALYSIS_QUEUE_FULL + 다른 안내 (보안 점검 #37)
        Duration claimTimeout  // 분석 시작 선점이 유효한 시간. 엔진을 부르다 서버가 꺼져 남은 선점은 이 시간이 지나면 버림
) {
}
