package com.captainq.coach.attempt;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.time.Duration;

// application.yaml의 analysis.* 설정값 (주기 확인 간격 analysis.poll-interval-ms는 @Scheduled가 바로 읽음)
@ConfigurationProperties(prefix = "analysis")
public record AnalysisProperties(
        Duration maxDuration   // 분석을 처음 요청한 뒤 이 시간이 지나도 안 끝나면 실패로 끝냄 (예 2h)
) {
}
