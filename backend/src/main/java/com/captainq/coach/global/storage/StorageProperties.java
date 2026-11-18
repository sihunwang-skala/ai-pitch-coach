package com.captainq.coach.global.storage;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.time.Duration;

// application.yaml의 storage.* 설정값
@ConfigurationProperties(prefix = "storage")
public record StorageProperties(
        S3 s3,
        String localDir,           // 로컬 가짜 저장소 폴더
        Duration uploadUrlTtl,     // 업로드 주소 유효 시간 (예 15m)
        Duration downloadUrlTtl    // 받기 주소 유효 시간 (예 1h)
) {
    public record S3(boolean enabled, String bucket, String region) {}
}
