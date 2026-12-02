package com.captainq.coach.auth;

import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;

public interface UserSocialAccountRepository extends JpaRepository<UserSocialAccount, Long> {
    @EntityGraph(attributePaths = "user")
    Optional<UserSocialAccount> findByProviderAndProviderId(AuthProvider provider, String providerId);
}
