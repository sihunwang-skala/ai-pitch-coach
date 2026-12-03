package com.captainq.coach.practice.dto;

import java.time.LocalDateTime;
import java.util.Map;

// 201 { practiceId, tryNo, completedCount, uploadUrl, headers, expiresAt } (C6). PUT은 headers를 그대로 넣어서
public record PracticeCreateResponse(
        Long practiceId,
        int tryNo,
        long completedCount,
        String uploadUrl,
        Map<String, String> headers,
        LocalDateTime expiresAt
) {
}
