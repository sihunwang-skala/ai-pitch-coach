package com.captainq.coach.auth;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.Collection;
import java.util.Optional;

public interface UserRepository extends JpaRepository<User, Long> {
    Optional<User> findByEmail(String email);

    @Query(value = """
            SELECT EXISTS (
                SELECT 1 FROM users u
                WHERE u.id = :id AND lower(u.email) NOT IN (:reserved)
                  AND NOT EXISTS (SELECT 1 FROM retired_demo_account r WHERE r.user_id = u.id)
            )
            """, nativeQuery = true)
    boolean canAccessProduction(@Param("id") long id, @Param("reserved") Collection<String> reservedEmails);
}
