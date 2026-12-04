package com.captainq.coach.auth;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.HexFormat;

@Component
@RequiredArgsConstructor
class SessionControls {
    private static final int PASSWORD_ATTEMPTS_PER_WINDOW = 8;
    private static final long WINDOW_MINUTES = 15;

    private final JdbcTemplate jdbc;
    private final AuthTokenService tokens;

    void beforePasswordAttempt(String email) {
        var now = OffsetDateTime.now(ZoneOffset.UTC);
        var updated = jdbc.queryForList("""
                INSERT INTO password_attempt_window (account_hash, attempts, expires_at) VALUES (?, 1, ?)
                ON CONFLICT (account_hash) DO UPDATE
                SET attempts = CASE WHEN password_attempt_window.expires_at <= ? THEN 1
                                    ELSE password_attempt_window.attempts + 1 END,
                    expires_at = CASE WHEN password_attempt_window.expires_at <= ? THEN excluded.expires_at
                                      ELSE password_attempt_window.expires_at END
                WHERE password_attempt_window.expires_at <= ? OR password_attempt_window.attempts < ?
                RETURNING attempts
                """, Integer.class, accountHash(email), now.plusMinutes(WINDOW_MINUTES), now, now, now,
                PASSWORD_ATTEMPTS_PER_WINDOW);
        if (updated.isEmpty()) {
            throw new BusinessException(ErrorCode.LOGIN_ATTEMPTS_LIMIT);
        }
    }

    void passwordAccepted(String email) {
        jdbc.update("delete from password_attempt_window where account_hash = ?", accountHash(email));
    }

    void revoke(String token, Instant expiresAt) {
        jdbc.update("""
                insert into revoked_auth_cookie (token_hash, expires_at) values (?, ?)
                on conflict (token_hash) do nothing
                """, digest("revoked-login", token), expiresAt.plusSeconds(120).atOffset(ZoneOffset.UTC));
    }

    boolean isRevoked(String token) {
        return Boolean.TRUE.equals(jdbc.queryForObject("""
                select exists(select 1 from revoked_auth_cookie where token_hash = ?)
                """, Boolean.class, digest("revoked-login", token)));
    }

    @Scheduled(initialDelay = 120_000, fixedDelay = 3_600_000)
    void purgeExpired() {
        var now = OffsetDateTime.now(ZoneOffset.UTC);
        jdbc.update("delete from password_attempt_window where expires_at <= ?", now);
        jdbc.update("delete from revoked_auth_cookie where expires_at <= ?", now);
    }

    private String accountHash(String email) {
        return digest("password-attempt", AuthService.normalizeEmail(email));
    }

    private String digest(String purpose, String value) {
        return HexFormat.of().formatHex(tokens.sign(purpose, value.getBytes(StandardCharsets.UTF_8)));
    }
}
