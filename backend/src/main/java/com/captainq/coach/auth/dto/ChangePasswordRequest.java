package com.captainq.coach.auth.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;

// PUT /api/auth/me/password — 비밀번호 바꾸기. 새 비밀번호 규칙은 회원가입(SignupRequest.password)·프론트 signupRules.ts와 같음
public record ChangePasswordRequest(
        @NotBlank(message = "지금 비밀번호를 적어 주세요") String currentPassword,
        @NotNull(message = "새 비밀번호를 적어 주세요")
        @Pattern(regexp = "^(?=.*[A-Za-z])(?=.*\\d).{8,64}$", message = "비밀번호는 8자 이상, 영문과 숫자를 섞어 주세요 (64자까지)")
        String newPassword
) {
}
