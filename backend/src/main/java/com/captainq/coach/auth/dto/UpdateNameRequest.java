package com.captainq.coach.auth.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

// PATCH /api/auth/me — 이름 바꾸기. 규칙은 회원가입(SignupRequest.name)과 같음
public record UpdateNameRequest(
        @NotBlank(message = "이름을 적어 주세요") @Size(max = 50, message = "이름은 50자까지 적을 수 있어요")
        String name
) {
}
