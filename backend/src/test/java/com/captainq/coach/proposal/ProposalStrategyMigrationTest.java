package com.captainq.coach.proposal;

import com.captainq.coach.BackendApplication;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * V7(제안 전략 칸, #304)을 임시 PostgreSQL에서 확인 — 지원 님 리뷰: V6까지 적용된 기존 DB와 빈 DB 모두 기동·검증되는지.
 * Docker가 없으면 건너뜀 (Docker Desktop을 켜고 돌리면 됨)
 */
@Testcontainers(disabledWithoutDocker = true)
class ProposalStrategyMigrationTest {

    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18"); // docker-compose와 같은 버전

    @Test
    void V6까지_적용된_DB는_기존_제안을_지키며_칸이_생기고_다시_켜도_그대로() throws SQLException {
        String url = createDatabase("v6_db");

        // 1) V6까지만 적용 (이 칸이 없는 배포 DB와 같은 상태). 백엔드를 켜지 않고 마이그레이션만 —
        //    지금 엔티티로 켜면 V6 뒤에 생긴 칸(users.token_version, V14 등)을 읽다가 실패함
        long oldId;
        Flyway.configure()
                .dataSource(url, POSTGRES.getUsername(), POSTGRES.getPassword())
                .target("6")
                .load()
                .migrate();
        JdbcTemplate old = new JdbcTemplate(new DriverManagerDataSource(url, POSTGRES.getUsername(), POSTGRES.getPassword()));
        assertThat(hasColumn(old)).isFalse();
        oldId = insertProposal(old);

        // 2) 전체 적용 → V7이 칸과 CHECK를 만들고 Hibernate validate 통과
        try (ConfigurableApplicationContext app = startBackend(url)) {
            JdbcTemplate jdbc = app.getBean(JdbcTemplate.class);
            assertThat(hasColumn(jdbc)).isTrue();
            assertThat(strategyOf(jdbc, oldId)).isNull(); // 기존 제안은 '안 고름'
            Long savedId = app.getBean(ProposalRepository.class).save(Proposal.builder().title("전략 시험")
                    .presentationStrategy(PresentationStrategy.ENGAGEMENT).build()).getId();
            assertThat(strategyOf(jdbc, savedId)).isEqualTo("ENGAGEMENT");
            assertRejectsUnknownValue(jdbc);
        }

        // 3) 다시 켜기: V7은 한 번만
        try (ConfigurableApplicationContext app = startBackend(url)) {
            JdbcTemplate jdbc = app.getBean(JdbcTemplate.class);
            assertThat(jdbc.queryForObject(
                    "SELECT count(*) FROM flyway_schema_history WHERE version = '7' AND success", Integer.class))
                    .isOne();
            assertRejectsUnknownValue(jdbc);
        }
    }

    @Test
    void 빈_DB는_V7까지_만들고_검증을_통과() throws SQLException {
        try (ConfigurableApplicationContext app = startBackend(createDatabase("fresh_db"))) {
            JdbcTemplate jdbc = app.getBean(JdbcTemplate.class);
            assertThat(hasColumn(jdbc)).isTrue();
            Long id = app.getBean(ProposalRepository.class).save(Proposal.builder().title("전략 시험")
                    .presentationStrategy(PresentationStrategy.CORPORATE).build()).getId();
            assertThat(strategyOf(jdbc, id)).isEqualTo("CORPORATE");
            assertRejectsUnknownValue(jdbc);
        }
    }

    @Test
    void 예전_ddl_auto로_칸을_이미_만든_로컬_DB도_V7이_그대로_받아들임() throws SQLException {
        String url = createDatabase("hibernate_made_db");
        try (ConfigurableApplicationContext app = startBackend(url,
                "--spring.flyway.target=6", "--spring.jpa.hibernate.ddl-auto=update")) {
            assertThat(hasColumn(app.getBean(JdbcTemplate.class))).isTrue(); // Hibernate가 먼저 만든 칸
        }
        try (ConfigurableApplicationContext app = startBackend(url)) {
            assertRejectsUnknownValue(app.getBean(JdbcTemplate.class));
        }
    }

    private static boolean hasColumn(JdbcTemplate jdbc) {
        Integer count = jdbc.queryForObject("""
                SELECT count(*) FROM information_schema.columns
                WHERE table_name = 'proposal' AND column_name = 'presentation_strategy'
                """, Integer.class);
        return count != null && count == 1;
    }

    private static long insertProposal(JdbcTemplate jdbc) {
        Long id = jdbc.queryForObject("""
                INSERT INTO proposal (title, current_step, status, created_at, updated_at)
                VALUES ('예전 제안', 1, 'IN_PROGRESS', now(), now()) RETURNING id
                """, Long.class);
        return id == null ? -1 : id;
    }

    private static String strategyOf(JdbcTemplate jdbc, long id) {
        return jdbc.queryForObject("SELECT presentation_strategy FROM proposal WHERE id = ?", String.class, id);
    }

    // 엔티티를 거치지 않는 저장도 제약이 막아야 함. 행이 있어야 UPDATE가 검사됨
    private static void assertRejectsUnknownValue(JdbcTemplate jdbc) {
        if (jdbc.queryForObject("SELECT count(*) FROM proposal", Integer.class) == 0) {
            insertProposal(jdbc);
        }
        assertThatThrownBy(() -> jdbc.update("UPDATE proposal SET presentation_strategy = 'BOGUS'"))
                .isInstanceOf(DataIntegrityViolationException.class);
    }

    private static String createDatabase(String name) throws SQLException {
        try (Connection connection = DriverManager.getConnection(
                POSTGRES.getJdbcUrl(), POSTGRES.getUsername(), POSTGRES.getPassword());
             Statement statement = connection.createStatement()) {
            statement.execute("CREATE DATABASE " + name);
        }
        return "jdbc:postgresql://" + POSTGRES.getHost() + ":" + POSTGRES.getMappedPort(5432) + "/" + name;
    }

    // 백엔드를 실제로 켬. 명령줄 인자로 넘겨야 application.yaml보다 우선함 (AttemptFailReasonMigrationTest와 같음)
    private static ConfigurableApplicationContext startBackend(String url, String... extraArgs) {
        List<String> args = new ArrayList<>(List.of(
                "--spring.datasource.url=" + url,
                "--spring.datasource.username=" + POSTGRES.getUsername(),
                "--spring.datasource.password=" + POSTGRES.getPassword(),
                "--spring.jpa.show-sql=false",
                "--analysis.poll-interval-ms=3600000"));
        args.addAll(List.of(extraArgs));
        return new SpringApplicationBuilder(BackendApplication.class)
                .web(WebApplicationType.NONE)
                .run(args.toArray(String[]::new));
    }
}
