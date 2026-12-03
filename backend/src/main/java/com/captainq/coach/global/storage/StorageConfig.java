package com.captainq.coach.global.storage;

import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Configuration;

@Configuration
@EnableConfigurationProperties({StorageProperties.class, EngineArchiveProperties.class})
public class StorageConfig {
}
