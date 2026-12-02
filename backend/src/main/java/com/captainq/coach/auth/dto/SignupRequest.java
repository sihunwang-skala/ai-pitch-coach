package com.captainq.coach.auth.dto;

import jakarta.validation.constraints.AssertTrue;
import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

// 비밀번호 규칙은 프론트 signupRules.ts와 같음 (8자 이상, 영문+숫자). 64자 제한은 BCrypt가 72바이트까지만 보기 때문
public record SignupRequest(
        @NotBlank(message = "이름을 적어 주세요") @Size(max = 50, message = "이름은 50자까지 적을 수 있어요")
        String name,
        @NotBlank(message = "이메일을 적어 주세요") @Email(message = "이메일 형식을 확인해 주세요")
        @Size(max = 320, message = "이메일이 너무 길어요")
        String email,
        @NotNull(message = "비밀번호를 적어 주세요")
        @Pattern(regexp = "^(?=.*[A-Za-z])(?=.*\\d).{8,64}$", message = "비밀번호는 8자 이상, 영문과 숫자를 섞어 주세요 (64자까지)")
        String password,
        @NotNull(message = "약관에 동의해 주세요") @AssertTrue(message = "약관에 동의해 주세요")
        Boolean agreedToTerms
) {
}
