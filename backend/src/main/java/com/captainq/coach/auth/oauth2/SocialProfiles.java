package com.captainq.coach.auth.oauth2;

import com.captainq.coach.auth.AuthProvider;

import java.util.Map;

/**
 * 서비스마다 다른 사용자 정보 모양을 SocialProfile로 바꿈
 * - 구글(OIDC): sub, email, email_verified, name
 * (카카오·네이버는 12/2에 뺌)
 */
public final class SocialProfiles {

    private SocialProfiles() {
    }

    public static SocialProfile from(String registrationId, Map<String, Object> attributes) {
        return switch (registrationId) {
            case "google" -> google(attributes);
            default -> throw new IllegalArgumentException("모르는 간편 로그인: " + registrationId);
        };
    }

    private static SocialProfile google(Map<String, Object> a) {
        return new SocialProfile(AuthProvider.GOOGLE, string(a.get("sub")), string(a.get("email")),
                isTrue(a.get("email_verified")), string(a.get("name")));
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> map(Object value) {
        return value instanceof Map<?, ?> m ? (Map<String, Object>) m : Map.of();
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
