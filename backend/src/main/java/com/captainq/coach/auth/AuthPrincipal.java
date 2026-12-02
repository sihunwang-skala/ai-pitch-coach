package com.captainq.coach.auth;

// 로그인 쿠키에서 꺼낸 사용자. 컨트롤러에서 @AuthenticationPrincipal AuthPrincipal로 받음
public record AuthPrincipal(long userId, AuthProvider provider) {
}
