package com.captainq.coach.global.usage;

import com.captainq.coach.global.exception.BusinessException;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.LocalDate;
import java.time.ZoneId;

@Component
class AccountUsageLimiter {
    private static final ZoneId SEOUL = ZoneId.of("Asia/Seoul");
    private final JdbcTemplate jdbc;
    private final int analysis;
    private final int keyMessage;
    private final int coach;
    private final int script;

    AccountUsageLimiter(JdbcTemplate jdbc,
                        @Value("${usage.account-daily-limit.analysis:6}") int analysis,
                        @Value("${usage.account-daily-limit.key-message-auto:10}") int keyMessage,
                        @Value("${usage.account-daily-limit.coach:30}") int coach,
                        @Value("${usage.account-daily-limit.script-rewrite:30}") int script) {
        this.jdbc = jdbc;
        this.analysis = analysis;
        this.keyMessage = keyMessage;
        this.coach = coach;
        this.script = script;
    }

    void reserve(UsageFeature feature, long account, LocalDate day) {
        int limit = limitOf(feature);
        if (limit <= 0 || jdbc.queryForList("""
                INSERT INTO daily_account_usage (usage_date, feature, account_id, used) VALUES (?, ?, ?, 1)
                ON CONFLICT (usage_date, feature, account_id) DO UPDATE SET used = daily_account_usage.used + 1
                WHERE daily_account_usage.used < ?
                RETURNING used
                """, Integer.class, day, feature.name(), account, limit).isEmpty()) {
            throw new BusinessException(feature.limitError(), "이 계정의 오늘 AI 사용 한도를 모두 썼어요");
        }
    }

    void checkAnalysis(long account, LocalDate day, long pending) {
        Integer used = jdbc.queryForObject("""
                SELECT COALESCE((SELECT used FROM daily_account_usage
                WHERE usage_date = ? AND feature = 'ANALYSIS' AND account_id = ?), 0)
                """, Integer.class, day, account);
        if (used + pending >= analysis) {
            throw new BusinessException(UsageFeature.ANALYSIS.limitError(), "이 계정의 오늘 영상 분석 한도를 모두 썼어요");
        }
    }

    void recordAnalysis(long account, LocalDate day) {
        jdbc.update("""
                INSERT INTO daily_account_usage (usage_date, feature, account_id, used) VALUES (?, 'ANALYSIS', ?, 1)
                ON CONFLICT (usage_date, feature, account_id) DO UPDATE SET used = daily_account_usage.used + 1
                """, day, account);
    }

    void refund(UsageFeature feature, long account, LocalDate day) {
        jdbc.update("""
                UPDATE daily_account_usage SET used = used - 1
                WHERE usage_date = ? AND feature = ? AND account_id = ? AND used > 0
                """, day, feature.name(), account);
    }

    @Scheduled(initialDelay = 180_000, fixedDelay = 43_200_000)
    void removeOldUsage() {
        jdbc.update("DELETE FROM daily_account_usage WHERE usage_date < ?", LocalDate.now(SEOUL).minusDays(7));
    }

    private int limitOf(UsageFeature feature) {
        return switch (feature) {
            case ANALYSIS -> analysis;
            case KEY_MESSAGE_AUTO -> keyMessage;
            case COACH -> coach;
            case SCRIPT_REWRITE -> script;
        };
    }
}
