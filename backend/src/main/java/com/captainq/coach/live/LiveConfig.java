package com.captainq.coach.live;

import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Configuration;

@Configuration
@EnableConfigurationProperties(QaTalkProperties.class)
public class LiveConfig {
}
