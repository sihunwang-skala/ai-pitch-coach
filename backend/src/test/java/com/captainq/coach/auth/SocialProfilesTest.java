package com.captainq.coach.auth;

import com.captainq.coach.auth.oauth2.SocialProfile;
import com.captainq.coach.auth.oauth2.SocialProfiles;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

// 구글이 주는 사용자 정보 모양 → SocialProfile
class SocialProfilesTest {

    @Test
    void google() {
        SocialProfile p = SocialProfiles.from("google",
                Map.of("sub", "1234", "email", "a@gmail.com", "email_verified", true, "name", "구글 이름"));
        assertThat(p).isEqualTo(new SocialProfile(AuthProvider.GOOGLE, "1234", "a@gmail.com", true, "구글 이름"));
    }

    @Test
    void 확인되지_않은_구글_이메일() {
        SocialProfile profile = SocialProfiles.from("google", Map.of("sub", "1234", "email_verified", false));
        assertThat(profile.email()).isNull();
        assertThat(profile.emailVerified()).isFalse();
    }
}
