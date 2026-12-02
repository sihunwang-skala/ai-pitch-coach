package com.captainq.coach.auth;

import com.captainq.coach.auth.oauth2.SocialProfile;
import com.captainq.coach.auth.oauth2.SocialProfiles;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

// 구글이 주는 사용자 정보 모양 → SocialProfile
class SocialProfilesTest {

    @Test
    void google() {
        SocialProfile p = SocialProfiles.from("google",
                Map.of("sub", "1234", "email", "a@gmail.com", "email_verified", true, "name", "구글 이름"));
        assertThat(p).isEqualTo(new SocialProfile(AuthProvider.GOOGLE, "1234", "a@gmail.com", true, "구글 이름"));
    }

    @Test
    void 뺀_서비스는_모르는_서비스() {
        // 카카오·네이버는 12/2에 뺌
        for (String id : java.util.List.of("kakao", "naver")) {
            assertThatThrownBy(() -> SocialProfiles.from(id, Map.of("id", 1L)))
                    .isInstanceOf(IllegalArgumentException.class);
        }
    }
}
