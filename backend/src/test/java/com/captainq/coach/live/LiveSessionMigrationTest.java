package com.captainq.coach.live;

import org.junit.jupiter.api.Test;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.datasource.init.ScriptUtils;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.sql.DriverManager;

import static org.assertj.core.api.Assertions.assertThat;

@Testcontainers(disabledWithoutDocker = true)
class LiveSessionMigrationTest {
    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18");

    @Test
    void 기존_동의와_준비_상태를_보존하고_미확인_세션에_동의를_생성하지_않음() throws Exception {
        try (var connection = DriverManager.getConnection(POSTGRES.getJdbcUrl(), POSTGRES.getUsername(), POSTGRES.getPassword());
             var sql = connection.createStatement()) {
            sql.execute("create table live_session (proposal_id bigint, external_ai_consented_at timestamp(6), engine_ready boolean)");
            sql.execute("create index idx_live_proposal_consented on live_session(proposal_id, external_ai_consented_at)");
            sql.execute("insert into live_session values (1, null, null), (2, current_timestamp, true)");
            var migration = new ClassPathResource("db/migration/V12__live_rehearsal_consent.sql");
            ScriptUtils.executeSqlScript(connection, migration);
            ScriptUtils.executeSqlScript(connection, migration);
            sql.execute("insert into live_session(proposal_id) values (3)");
            try (var rows = sql.executeQuery("select external_ai_consented_at, engine_ready from live_session order by proposal_id")) {
                assertThat(rows.next()).isTrue();
                assertThat(rows.getTimestamp(1)).isNull();
                assertThat(rows.getObject(2)).isEqualTo(false);
                assertThat(rows.next()).isTrue();
                assertThat(rows.getTimestamp(1)).isNotNull();
                assertThat(rows.getObject(2)).isEqualTo(true);
                assertThat(rows.next()).isTrue();
                assertThat(rows.getTimestamp(1)).isNull();
                assertThat(rows.getObject(2)).isEqualTo(false);
            }
        }
    }
}
