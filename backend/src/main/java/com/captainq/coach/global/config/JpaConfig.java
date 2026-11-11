package com.captainq.coach.global.config;

import org.springframework.context.annotation.Configuration;
import org.springframework.data.jpa.repository.config.EnableJpaAuditing;

/**
 * BaseTimeEntity의 @CreatedDate, @LastModifiedDate는 표시만 해 둔 것.
 * 이 표시를 보고 실제로 시각을 채워 주는 기능(JPA Auditing)은 Spring에서 기본으로 꺼져 있어서 직접 켜야 함.
 * 그 스위치를 켜는 곳이 이 설정 클래스.
 */

@Configuration
@EnableJpaAuditing
public class JpaConfig {
}
