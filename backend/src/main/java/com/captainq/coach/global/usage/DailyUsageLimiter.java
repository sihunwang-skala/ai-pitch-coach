package com.captainq.coach.global.usage;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.ProposalAccess;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.time.ZoneId;
import java.util.List;

/**
 * 팀 전체 하루 사용량 한도 (daily_usage 표, V3). 날짜는 한국 시간 자정 기준.
 * 새로 접수한 요청 1건당 1회만 셈: 같은 회차 중복 분석·상태 조회·동시 한도로 거절된 요청은 세지 않음 (지원 님 기준)
 * - AI 코치·메시지 자동 추출: 엔진을 부르기 전에 use()로 하나 잡고, 엔진이 실패하면 refund()로 돌려줌
 * - 영상 분석: 선점할 때 checkAnalysis()로 "오늘 접수 + 지금 선점 중"을 보고, 실제로 접수(저장)될 때 recordUsed()
 * 한도에 걸린 횟수(rejected)도 남겨서 한도를 조정할 때 봄
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class DailyUsageLimiter {

    private static final ZoneId SEOUL = ZoneId.of("Asia/Seoul");

    private final JdbcTemplate jdbcTemplate;
    private final DailyLimitProperties limits;
    private final ProposalAccess access;
    private final AccountUsageLimiter accountUsage;

    // 하나 씀. 한도면 거절 수만 올리고 429 (기능별 오류). 돌려준 날짜는 refund할 때 넘김 (자정을 넘겨 실패해도 같은 날에서 돌려주게)
    @Transactional(noRollbackFor = BusinessException.class)
    public LocalDate use(UsageFeature feature) {
        LocalDate day = today();
        var account = access.currentUserId();
        account.ifPresent(id -> accountUsage.reserve(feature, id, day));
        try {
            return use(feature, day);
        } catch (BusinessException blocked) {
            account.ifPresent(id -> accountUsage.refund(feature, id, day));
            throw blocked;
        }
    }

    LocalDate use(UsageFeature feature, LocalDate day) {
        if (limits.limitOf(feature) <= 0) { // 0이면 그 기능을 하루 내내 막음 (아래 INSERT는 첫 줄을 한도와 상관없이 1로 만들어서 따로 봄)
            rejectOver(feature, day);
        }
        // "한도 밑이면 +1"을 한 문장으로: 동시에 와도 PostgreSQL이 줄을 잠그고 차례로 처리해서 한도를 넘지 않음
        List<Integer> updated = jdbcTemplate.queryForList("""
                INSERT INTO daily_usage (usage_date, feature, used, rejected) VALUES (?, ?, 1, 0)
                ON CONFLICT (usage_date, feature) DO UPDATE SET used = daily_usage.used + 1
                WHERE daily_usage.used < ?
                RETURNING used
                """, Integer.class, day, feature.name(), limits.limitOf(feature));
        if (updated.isEmpty()) { // 한도라 더하지 않음
            rejectOver(feature, day);
        }
        return day;
    }

    /**
     * 엔진 요청이 실패함 → 엔진이 일을 안 했으면 쓴 수를 하나 돌려줌.
     * 시간 초과(ENGINE_TIMEOUT)는 엔진이 계속 만들고 있어서 돌려주지 않음 — 돌려주면 시간 초과가 반복될 때 세지 않고 엔진만 씀 (#139 인서 님 2)
     * 돌려주기가 DB 오류로 실패해도 원래 엔진 오류가 사용자에게 가게 로그만 남김 (#139 인서 님 4)
     */
    public void refundIfNotRunning(UsageFeature feature, LocalDate day, RuntimeException failure) {
        if (failure instanceof BusinessException business && business.getErrorCode() == ErrorCode.ENGINE_TIMEOUT) {
            return;
        }
        try {
            refund(feature, day);
            access.currentUserId().ifPresent(id -> accountUsage.refund(feature, id, day));
        } catch (RuntimeException e) {
            log.warn("하루 사용량을 돌려주지 못함: feature={}", feature, e);
        }
    }

    void refund(UsageFeature feature, LocalDate day) {
        jdbcTemplate.update("UPDATE daily_usage SET used = used - 1 WHERE usage_date = ? AND feature = ? AND used > 0",
                day, feature.name());
    }

    // 영상 분석 선점 때: 오늘 접수한 수 + 지금 선점 중(아직 접수 전)이 한도면 429. 세는 건 recordUsed에서
    public void checkAnalysis(long claimedNow) {
        LocalDate day = today();
        if (usedOn(UsageFeature.ANALYSIS, day) + claimedNow >= limits.limitOf(UsageFeature.ANALYSIS)) {
            rejectOver(UsageFeature.ANALYSIS, day);
        }
    }

    // 영상 분석이 실제로 접수됨 (AttemptService.saveAnalysisStarted 트랜잭션 안에서 → 저장이 실패하면 같이 되돌아감)
    public void recordUsed(UsageFeature feature) {
        jdbcTemplate.update("""
                INSERT INTO daily_usage (usage_date, feature, used, rejected) VALUES (?, ?, 1, 0)
                ON CONFLICT (usage_date, feature) DO UPDATE SET used = daily_usage.used + 1
                """, today(), feature.name());
    }

    public void checkAnalysisForAccount(long ownerId, long claimedNow) {
        accountUsage.checkAnalysis(ownerId, today(), claimedNow);
    }

    public void recordAnalysisForAccount(Long ownerId) {
        if (ownerId != null) {
            accountUsage.recordAnalysis(ownerId, today());
        }
    }

    int usedOn(UsageFeature feature, LocalDate day) {
        List<Integer> used = jdbcTemplate.queryForList(
                "SELECT used FROM daily_usage WHERE usage_date = ? AND feature = ?", Integer.class, day, feature.name());
        return used.isEmpty() ? 0 : used.getFirst();
    }

    private void rejectOver(UsageFeature feature, LocalDate day) {
        recordRejected(feature, day);
        log.info("하루 한도에 걸림: feature={} limit={}", feature, limits.limitOf(feature));
        throw new BusinessException(feature.limitError());
    }

    // 거절 수 +1. 분석 선점(AttemptService.claimAnalysis)은 BusinessException에 되돌리지 않게(noRollbackFor) 해 둬서 이 기록이 남음
    private void recordRejected(UsageFeature feature, LocalDate day) {
        jdbcTemplate.update("""
                INSERT INTO daily_usage (usage_date, feature, used, rejected) VALUES (?, ?, 0, 1)
                ON CONFLICT (usage_date, feature) DO UPDATE SET rejected = daily_usage.rejected + 1
                """, day, feature.name());
    }

    private static LocalDate today() {
        return LocalDate.now(SEOUL);
    }
}
