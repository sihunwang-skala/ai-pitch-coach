package com.captainq.coach.global.storage;

import java.time.Instant;
import java.util.Map;

// 브라우저가 S3에 직접 올릴 때 필요한 것: 주소, 그 요청에 꼭 넣어야 하는 헤더, 만료 시각
public record PresignedUpload(String url, Map<String, String> headers, Instant expiresAt) {}
