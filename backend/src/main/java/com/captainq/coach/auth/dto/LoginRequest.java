package com.captainq.coach.auth.dto;

import jakarta.validation.constraints.NotBlank;

public record LoginRequest(
        @NotBlank(message = "이메일을 적어 주세요") @jakarta.validation.constraints.Size(max = 320) String email,
        @NotBlank(message = "비밀번호를 적어 주세요") String password
) {
}
