package com.captainq.coach.engine;

import org.springframework.boot.context.properties.ConfigurationProperties;

// application.yaml의 engine.* 설정값
// token: 엔진과 나눠 가진 비밀 값. 있으면 모든 엔진 호출에 X-Engine-Token 헤더로 붙음(엔진 ENGINE_TOKEN과 같은 값)
@ConfigurationProperties(prefix = "engine")
public record EngineProperties(String baseUrl, String username, String password, String token) {

    // 엔진이 확인하는 헤더 이름 (ai/analysis-engine/server.py protect와 같게)
    public static final String TOKEN_HEADER = "X-Engine-Token";
}
