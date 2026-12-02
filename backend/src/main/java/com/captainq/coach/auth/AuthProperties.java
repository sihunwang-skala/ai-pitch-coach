package com.captainq.coach.auth;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.time.Duration;

// application.yaml의 auth.* 설정값. 클라이언트 ID·시크릿·JWT 비밀 값은 환경 변수(배포는 k8s Secret)로만
@ConfigurationProperties(prefix = "auth")
public record AuthProperties(
        String frontUrl,        // 간편 로그인이 끝나고 돌아갈 화면 주소 (예 http://localhost:5173)
        String jwtSecret,       // 로그인 쿠키 서명 비밀 값 (32바이트 이상). 비어 있으면 켤 때마다 새로 만듦 → 다시 켜면 모두 로그아웃
        Duration sessionTtl,    // 로그인 유지 시간 (예 7d)
        boolean required,       // true면 /api/**에 로그인 필요. 프론트가 서버 로그인으로 바뀐 뒤에 켬 (#204 리뷰: 단계적으로)
        boolean signupEnabled,  // false면 새 계정을 안 만듦 (이메일 가입·간편 로그인 첫 계정). 켜져 있어도 required가 꺼져 있으면 닫힘 (AuthService.signupOpen)
        String demoPassword,    // 운영의 계정 5개 비밀번호. 비면 운영에서는 안 만듦 (로컬·시험은 개발용 비밀번호로 만듦)
        Cookie cookie,
        OAuth2 oauth2
) {
    public record Cookie(String name, boolean secure) {}

    // redirectBase: 서비스가 돌아올 주소의 앞부분. {redirectBase}/api/auth/oauth2/callback/{google|kakao|naver}를 각 콘솔에 등록
    public record OAuth2(String redirectBase, Client google, Client kakao, Client naver) {}

    // clientId가 비어 있으면 그 서비스 간편 로그인은 꺼짐 (누르면 /login?error=oauth)
    public record Client(String clientId, String clientSecret) {
        public boolean enabled() {
            return clientId != null && !clientId.isBlank();
        }
    }
}
