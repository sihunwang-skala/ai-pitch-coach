package com.captainq.coach.engine;

import org.springframework.boot.context.properties.ConfigurationProperties;

// application.yaml의 engine.* 설정값
@ConfigurationProperties(prefix = "engine")
public record EngineProperties(String baseUrl, String username, String password) {}
