package com.captainq.coach.script.dto;

import com.captainq.coach.script.ScriptSlide;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

// 한 장의 글을 이 글로 바꿈 (PUT). 빈 글도 됨 (다 지운 것)
public record ScriptSlideUpdateRequest(
        @NotNull(message = "스크립트 글이 없어요")
        @Size(max = ScriptSlide.MAX_TEXT_LENGTH, message = "한 장의 스크립트는 5000자까지 쓸 수 있어요")
        String text
) {}
