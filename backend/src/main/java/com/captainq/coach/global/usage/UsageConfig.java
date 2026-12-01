package com.captainq.coach.global.usage;

import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Configuration;

@Configuration
@EnableConfigurationProperties(DailyLimitProperties.class)
public class UsageConfig {
}
