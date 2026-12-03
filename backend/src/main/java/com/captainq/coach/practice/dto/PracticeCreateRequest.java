package com.captainq.coach.practice.dto;

import com.captainq.coach.practice.Practice;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

/**
 * 부분 연습 만들기 (POST .../practices, C6). 녹음 형식·크기 오류는 PRACTICE_AUDIO_INVALID라 여기서 막지 않고 서비스에서 확인
 */
public record PracticeCreateRequest(
        @NotBlank @Size(max = Practice.MESSAGE_ID_LENGTH) String messageId,
        @NotBlank @Size(max = Practice.MAX_LINE_LENGTH) String line, // 읽을 대사 (기본값은 메시지 글, 화면에서 고칠 수 있음)
        @NotBlank String contentType,                                 // "audio/webm;codecs=opus"처럼 와도 ; 앞만 씀
        @NotNull Long sizeBytes
) {
}
