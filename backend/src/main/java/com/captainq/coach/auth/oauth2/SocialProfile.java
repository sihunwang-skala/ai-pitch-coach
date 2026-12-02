package com.captainq.coach.auth.oauth2;

import com.captainq.coach.auth.AuthProvider;

/**
 * 구글에서 받은 사용자 정보.
 * emailVerified: 그 서비스가 이메일 주인을 확인했는지. false면 같은 이메일의 기존 계정에 연결하지 않음 (남의 계정을 가로채지 못하게)
 */
public record SocialProfile(AuthProvider provider, String providerId, String email, boolean emailVerified, String name) {
}
