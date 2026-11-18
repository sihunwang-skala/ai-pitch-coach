package com.captainq.coach.video.dto;

import java.time.LocalDateTime;
import java.util.Map;

// 업로드 주소 받기 응답 — 브라우저가 uploadUrl로 영상 File을 그대로 PUT (headers를 그대로 넣어서)
public record VideoUploadResponse(
        Long videoId,
        String uploadUrl,
        Map<String, String> headers,
        LocalDateTime expiresAt  // 한국 시간 (저장소가 주는 Instant를 그대로 내보내면 UTC "…Z"로 나감)
) {}
