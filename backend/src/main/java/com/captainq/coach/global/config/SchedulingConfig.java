package com.captainq.coach.global.config;

import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.annotation.EnableScheduling;

/**
 * @Scheduled(정해진 간격마다 도는 작업)는 Spring에서 기본으로 꺼져 있어서 직접 켜야 함.
 * 지금 쓰는 곳: AnalysisStatusPoller (분석 중 회차 주기 확인), ProposalCleanup (제안 삭제 뒤 남은 정리 작업 다시 시도)
 */
@Configuration
@EnableScheduling
public class SchedulingConfig {
}
