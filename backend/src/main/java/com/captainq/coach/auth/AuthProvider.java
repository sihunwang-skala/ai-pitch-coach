package com.captainq.coach.auth;

// 어떻게 로그인했는지. AuthUser.provider로 화면에 그대로 감
public enum AuthProvider {
    EMAIL, GOOGLE,
    // 기존 DB와 발급된 세션에 저장된 제공자 값
    KAKAO, NAVER
}
