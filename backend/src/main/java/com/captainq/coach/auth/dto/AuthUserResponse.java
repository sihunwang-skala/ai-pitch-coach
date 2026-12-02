package com.captainq.coach.auth.dto;

import com.captainq.coach.auth.AuthProvider;
import com.captainq.coach.auth.User;

// 프론트 types/api.ts의 AuthUser. provider는 이번에 로그인한 방법 (같은 계정이라도 구글로 들어오면 GOOGLE)
public record AuthUserResponse(long userId, String name, String email, AuthProvider provider) {

    public static AuthUserResponse of(User user, AuthProvider provider) {
        return new AuthUserResponse(user.getId(), user.getName(), user.getEmail(), provider);
    }
}
