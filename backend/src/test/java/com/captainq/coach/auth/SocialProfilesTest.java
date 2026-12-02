package com.captainq.coach.auth;

import com.captainq.coach.auth.oauth2.SocialProfile;
import com.captainq.coach.auth.oauth2.SocialProfiles;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

// 구글·카카오·네이버가 주는 사용자 정보 모양 → SocialProfile
class SocialProfilesTest {

    @Test
    void google() {
        SocialProfile p = SocialProfiles.from("google",
                Map.of("sub", "1234", "email", "a@gmail.com", "email_verified", true, "name", "구글 이름"));
        assertThat(p).isEqualTo(new SocialProfile(AuthProvider.GOOGLE, "1234", "a@gmail.com", true, "구글 이름"));
    }

    @Test
    void kakao_이메일_확인됨() {
        SocialProfile p = SocialProfiles.from("kakao", Map.of(
                "id", 98765L,
                "kakao_account", Map.of("email", "k@kakao.com", "is_email_valid", true, "is_email_verified", true,
                        "profile", Map.of("nickname", "카카오닉"))));
        assertThat(p).isEqualTo(new SocialProfile(AuthProvider.KAKAO, "98765", "k@kakao.com", true, "카카오닉"));
    }

    @Test
    void kakao_이메일_동의_안함_확인_안됨() {
        SocialProfile p = SocialProfiles.from("kakao", Map.of(
                "id", 1L,
                "properties", Map.of("nickname", "옛닉"),
                "kakao_account", Map.of("is_email_valid", true, "is_email_verified", false)));
        assertThat(p.email()).isNull();
        assertThat(p.emailVerified()).isFalse();
        assertThat(p.name()).isEqualTo("옛닉");
    }

    @Test
    void naver_이메일은_확인_안_된_것으로() {
        SocialProfile p = SocialProfiles.from("naver", Map.of(
                "resultcode", "00",
                "response", Map.of("id", "abc", "email", "n@naver.com", "name", "네이버 이름")));
        assertThat(p).isEqualTo(new SocialProfile(AuthProvider.NAVER, "abc", "n@naver.com", false, "네이버 이름"));
    }
}
