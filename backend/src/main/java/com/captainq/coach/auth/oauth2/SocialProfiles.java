package com.captainq.coach.auth.oauth2;

import com.captainq.coach.auth.AuthProvider;

import java.util.Map;

/**
 * 서비스마다 다른 사용자 정보 모양을 SocialProfile로 바꿈
 * - 구글(OIDC): sub, email, email_verified, name
 * - 카카오(/v2/user/me): id, kakao_account{email, is_email_valid, is_email_verified, profile{nickname}}
 * - 네이버(/v1/nid/me): response{id, email, name, nickname}. 네이버는 확인 여부를 주지 않고 사용자가 바꿀 수 있는 연락처 이메일이라
 *   확인 안 된 것으로 봄 → 같은 이메일 계정에 연결하지 않음 (#204 리뷰)
 */
public final class SocialProfiles {

    private SocialProfiles() {
    }

    public static SocialProfile from(String registrationId, Map<String, Object> attributes) {
        return switch (registrationId) {
            case "google" -> google(attributes);
            case "kakao" -> kakao(attributes);
            case "naver" -> naver(attributes);
            default -> throw new IllegalArgumentException("모르는 간편 로그인: " + registrationId);
        };
    }

    private static SocialProfile google(Map<String, Object> a) {
        return new SocialProfile(AuthProvider.GOOGLE, string(a.get("sub")), string(a.get("email")),
                isTrue(a.get("email_verified")), string(a.get("name")));
    }

    private static SocialProfile kakao(Map<String, Object> a) {
        Map<String, Object> account = map(a.get("kakao_account"));
        Map<String, Object> profile = map(account.get("profile"));
        String name = string(profile.get("nickname"));
        if (name == null) {
            name = string(map(a.get("properties")).get("nickname"));
        }
        boolean verified = isTrue(account.get("is_email_valid")) && isTrue(account.get("is_email_verified"));
        return new SocialProfile(AuthProvider.KAKAO, string(a.get("id")), string(account.get("email")), verified, name);
    }

    private static SocialProfile naver(Map<String, Object> a) {
        Map<String, Object> r = map(a.get("response"));
        String name = string(r.get("name"));
        if (name == null) {
            name = string(r.get("nickname"));
        }
        return new SocialProfile(AuthProvider.NAVER, string(r.get("id")), string(r.get("email")), false, name);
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
