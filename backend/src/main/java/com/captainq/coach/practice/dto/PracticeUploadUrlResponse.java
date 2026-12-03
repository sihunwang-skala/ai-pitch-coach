package com.captainq.coach.practice.dto;

import java.time.LocalDateTime;
import java.util.Map;

// 업로드 주소 재발급 200 { uploadUrl, headers, expiresAt } (C6 상태 표: 서명 만료 시 같은 연습의 PUT 주소)
public record PracticeUploadUrlResponse(String uploadUrl, Map<String, String> headers, LocalDateTime expiresAt) {
}
