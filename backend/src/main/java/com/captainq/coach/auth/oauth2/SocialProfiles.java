package com.captainq.coach.auth.oauth2;

import com.captainq.coach.auth.AuthProvider;

import java.util.Map;

/** Google OIDC 사용자 정보를 로그인 프로필로 변환한다. */
public final class SocialProfiles {

    private SocialProfiles() {
    }

    public static SocialProfile from(String registrationId, Map<String, Object> attributes) {
        if (!"google".equals(registrationId)) {
            throw new IllegalArgumentException("모르는 간편 로그인: " + registrationId);
        }
        return new SocialProfile(AuthProvider.GOOGLE, string(attributes.get("sub")), string(attributes.get("email")),
                isTrue(attributes.get("email_verified")), string(attributes.get("name")));
    }

    private static String string(Object value) {
        if (value == null) {
            return null;
        }
        String s = value.toString().trim();
        return s.isEmpty() ? null : s;
    }

    private static boolean isTrue(Object value) {
        return value instanceof Boolean b ? b : "true".equalsIgnoreCase(String.valueOf(value));
    }
}
