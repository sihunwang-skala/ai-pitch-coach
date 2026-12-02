package com.captainq.coach.document.dto;

import java.time.LocalDateTime;
import java.util.Map;

// 업로드 주소 받기 응답 — 브라우저가 uploadUrl로 파일을 그대로 PUT (headers를 하나도 빼지 않고 넣어서),
// 다 올리면 uploadKey를 업로드 완료(POST …/documents/complete)에 그대로 보냄
public record DocumentUploadResponse(
        String uploadKey,
        String uploadUrl,
        Map<String, String> headers,
        LocalDateTime expiresAt  // 한국 시간 (영상 업로드 주소와 같음)
) {}
