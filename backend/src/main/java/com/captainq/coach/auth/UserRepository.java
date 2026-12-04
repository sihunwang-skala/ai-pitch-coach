package com.captainq.coach.auth;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.Collection;
import java.util.Optional;

public interface UserRepository extends JpaRepository<User, Long> {
    Optional<User> findByEmail(String email);

    // 요청마다 로그인 쿠키를 확인할 때 씀 (JwtCookieAuthenticationFilter). 기본 키로 칸 하나만 읽음. 없으면 탈퇴한 사용자
    @Query("select u.tokenVersion from User u where u.id = :id")
    Optional<Integer> findTokenVersionById(@Param("id") long id);

    // 줄을 잠그고 읽음 (select ... for update) — 이름 바꾸기·비밀번호 바꾸기·탈퇴가 동시에 와도 한쪽씩 차례로 (AccountService).
    // 늦게 온 쪽은 앞 트랜잭션이 끝난 뒤의 값을 읽어서, 예전 값으로 덮어써 비밀번호·쿠키 판이 되돌아가지 않음 (#371 리뷰)
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select u from User u where u.id = :id")
    Optional<User> findByIdForUpdate(@Param("id") long id);

    @Query(value = """
            SELECT EXISTS (
                SELECT 1 FROM users u
                WHERE u.id = :id AND (
                    (lower(u.email) IN (:reserved) AND NOT :retireSharedAccounts)
                    OR (lower(u.email) NOT IN (:reserved)
                       AND NOT EXISTS (SELECT 1 FROM retired_demo_account r WHERE r.user_id = u.id))
                )
            )
            """, nativeQuery = true)
    boolean canAccessProduction(@Param("id") long id, @Param("reserved") Collection<String> reservedEmails,
                                @Param("retireSharedAccounts") boolean retireSharedAccounts);
}
