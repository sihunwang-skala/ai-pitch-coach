package com.captainq.coach.global.schema;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * 서버가 뜰 때, enum 칸의 오래된 CHECK 제약(허용 값 목록)을 지움.
 * 왜: Hibernate는 @Enumerated(STRING) 칸에 "이 값들만 허용" 제약을 만드는데, ddl-auto: update는 이미 있는 제약을 고치지 않음
 *     → enum에 값을 더하면 이미 만들어진 DB(로컬·RDS)에 새 값을 저장할 때 실패함 (예: attempt.fail_reason에 VIDEO_TOO_LONG).
 * 지운 뒤 update는 이미 있는 칸에 제약을 다시 만들지 않음. 새 DB는 처음부터 새 값까지 들어간 제약으로 만들어짐.
 * 값 검사는 enum 자체가 하니 제약이 없어도 엉뚱한 값은 들어가지 않음.
 * 없으면 아무 일도 안 해서(IF EXISTS) 여러 번 떠도 안전. enum에 값을 더할 때마다 그 제약을 여기 추가
 */
@Slf4j
@Component
@RequiredArgsConstructor
class StaleEnumCheckCleaner implements ApplicationRunner {

    // 지울 제약: 표 이름 + 제약 이름. 이름은 Hibernate 규칙 "표_칸_check" (로컬 DB에서 pg_constraint로 확인)
    record StaleCheck(String table, String constraint) {}

    // 배열 대신 record: List.of(new String[]{…}) 하나만 넘기면 가변 인자 배열로 읽혀 타입이 꼬임
    static final List<StaleCheck> STALE_CHECKS = List.of(
            new StaleCheck("attempt", "attempt_fail_reason_check") // VIDEO_TOO_LONG·VIDEO_UNREADABLE 추가 (엔진 #118)
    );

    private final JdbcTemplate jdbcTemplate;

    @Override
    public void run(ApplicationArguments args) {
        for (StaleCheck check : STALE_CHECKS) {
            // 표·제약 이름은 위 상수라 사용자 입력이 섞이지 않음 (DDL은 이름에 ?를 쓸 수 없어 글자로 이어 붙임)
            jdbcTemplate.execute("ALTER TABLE " + check.table() + " DROP CONSTRAINT IF EXISTS " + check.constraint());
            log.info("오래된 enum 제약 정리: {}", check.constraint());
        }
    }
}
