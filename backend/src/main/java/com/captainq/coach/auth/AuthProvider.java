package com.captainq.coach.auth;

// 어떻게 로그인했는지. AuthUser.provider로 화면에 그대로 감
// 카카오·네이버는 12/2에 뺌 (간편 로그인은 구글만). user_social_accounts.provider 칸은 글자라 DB는 그대로
public enum AuthProvider {
    EMAIL, GOOGLE
}
