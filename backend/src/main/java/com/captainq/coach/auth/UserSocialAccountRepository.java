package com.captainq.coach.auth;

import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.Optional;

public interface UserSocialAccountRepository extends JpaRepository<UserSocialAccount, Long> {
    @EntityGraph(attributePaths = "user")
    Optional<UserSocialAccount> findByProviderAndProviderId(AuthProvider provider, String providerId);

    // 회원 탈퇴 (AccountService.withdraw). FK도 ON DELETE CASCADE(V4)지만 사용자 줄보다 먼저 직접 지움
    @Modifying(flushAutomatically = true)
    @Query("delete from UserSocialAccount a where a.user.id = :userId")
    int deleteAllByUserId(@Param("userId") Long userId);
}
