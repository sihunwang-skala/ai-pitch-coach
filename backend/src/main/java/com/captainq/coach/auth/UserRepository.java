package com.captainq.coach.auth;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.Optional;

public interface UserRepository extends JpaRepository<User, Long> {
    Optional<User> findByEmail(String email);

    // 요청마다 로그인 쿠키를 확인할 때 씀 (JwtCookieAuthenticationFilter). 기본 키로 칸 하나만 읽음. 없으면 탈퇴한 사용자
    @Query("select u.tokenVersion from User u where u.id = :id")
    Optional<Integer> findTokenVersionById(@Param("id") long id);
}
