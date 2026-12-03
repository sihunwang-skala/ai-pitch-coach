package com.captainq.coach.global.storage;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * application.yaml의 engine-archive.* — 엔진 데모 영상·Q&A 답 녹음 보관 (#198).
 * token: 엔진이 보내는 X-Archive-Token 헤더 값 (환경 변수 ENGINE_ARCHIVE_TOKEN, k8s Secret으로만). 비어 있으면 보관 주소를 다 막음(403)
 */
@ConfigurationProperties(prefix = "engine-archive")
public record EngineArchiveProperties(String token) {

    public static final String TOKEN_HEADER = "X-Archive-Token";
}
