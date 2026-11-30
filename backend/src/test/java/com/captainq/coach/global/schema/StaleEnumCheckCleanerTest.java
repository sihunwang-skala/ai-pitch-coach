package com.captainq.coach.global.schema;

import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;

class StaleEnumCheckCleanerTest {

    @Test
    void 오래된_제약을_있을_때만_지움() { // IF EXISTS: 새 DB·이미 지운 DB에서 다시 떠도 실패하지 않게
        JdbcTemplate jdbcTemplate = mock(JdbcTemplate.class);

        new StaleEnumCheckCleaner(jdbcTemplate).run(null);

        verify(jdbcTemplate).execute("ALTER TABLE attempt DROP CONSTRAINT IF EXISTS attempt_fail_reason_check");
    }
}
