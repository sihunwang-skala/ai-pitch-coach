package com.captainq.coach.attempt;

import com.captainq.coach.BackendApplication;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.Test;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.sql.Statement;
import java.time.LocalDateTime;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * 마이그레이션을 임시 PostgreSQL에서 확인 (#122 리뷰).
 * V1: attempt.fail_reason 허용 값에 VIDEO_TOO_LONG·VIDEO_UNREADABLE 추가 / V2: attempt.video_source 허용 값에 ENGINE
 * 백엔드를 실제로 켰다 껐다 함: 켤 때마다 Flyway → Hibernate ddl-auto: update 순서 그대로.
 * Docker가 없으면 건너뜀 (Docker Desktop을 켜고 돌리면 됨)
 */
@Testcontainers(disabledWithoutDocker = true)
class AttemptFailReasonMigrationTest {

    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18"); // docker-compose와 같은 버전

    @Test
    void 옛_DB는_기존_행을_지키며_제약을_한_번만_바꾸고_다시_켜도_그대로() throws SQLException {
        String url = createDatabase("old_db");
        Long failedId;
        Long uploadingId;

        // 1) 이 PR 전의 DB 만들기: 백엔드로 표를 만든 뒤, Flyway 기록을 지우고 제약을 옛 값 3개로 되돌림 (RDS·로컬의 지금 모양)
        try (ConfigurableApplicationContext app = startBackend(url)) {
            failedId = saveAttempt(app, AttemptFailReason.ANALYSIS_FAILED);
            uploadingId = saveAttempt(app, null); // 실패 전이라 fail_reason NULL
            JdbcTemplate jdbc = app.getBean(JdbcTemplate.class);
            jdbc.execute("DROP TABLE flyway_schema_history");
            jdbc.execute("ALTER TABLE attempt DROP CONSTRAINT attempt_fail_reason_check");
            jdbc.execute("ALTER TABLE attempt ADD CONSTRAINT attempt_fail_reason_check CHECK (fail_reason IN ("
                    + "'UPLOAD_INCOMPLETE', 'VIDEO_URL_EXPIRED', 'ANALYSIS_FAILED'))");
            // 11/13~11/17 사이에 만든 DB: video_source 제약에 ENGINE이 없음 (V2가 고침)
            jdbc.execute("ALTER TABLE attempt DROP CONSTRAINT attempt_video_source_check");
            jdbc.execute("ALTER TABLE attempt ADD CONSTRAINT attempt_video_source_check CHECK (video_source IN ("
                    + "'UPLOAD', 'RECORDING'))");
            // 고치기 전: 새 값이 안 들어감 (이 PR이 고치는 문제)
            assertThatThrownBy(() -> saveAttempt(app, AttemptFailReason.VIDEO_TOO_LONG))
                    .isInstanceOf(DataIntegrityViolationException.class);
            assertThatThrownBy(() -> saveImported(app, "engine-before"))
                    .isInstanceOf(DataIntegrityViolationException.class);
        }

        // 2) 이 PR로 켜기: Flyway가 옛 DB를 0으로 표시하고 V1 실행 → 그다음 Hibernate update
        try (ConfigurableApplicationContext app = startBackend(url)) {
            JdbcTemplate jdbc = app.getBean(JdbcTemplate.class);
            assertThat(failReasonOf(jdbc, failedId)).isEqualTo("ANALYSIS_FAILED"); // 기존 행 그대로
            assertThat(failReasonOf(jdbc, uploadingId)).isNull();                 // NULL 그대로
            Long tooLongId = saveAttempt(app, AttemptFailReason.VIDEO_TOO_LONG);
            Long unreadableId = saveAttempt(app, AttemptFailReason.VIDEO_UNREADABLE);
            assertThat(failReasonOf(jdbc, tooLongId)).isEqualTo("VIDEO_TOO_LONG");
            assertThat(failReasonOf(jdbc, unreadableId)).isEqualTo("VIDEO_UNREADABLE");
            Long importedId = saveImported(app, "engine-after"); // V2: 엔진 결과 가져오기 저장
            assertThat(jdbc.queryForObject("SELECT video_source FROM attempt WHERE id = ?", String.class, importedId))
                    .isEqualTo("ENGINE");
            assertRejectsUnknownValue(jdbc);
        }

        // 3) 다시 켜기: V1은 다시 돌지 않고(성공 기록 1줄) 제약도 그대로
        try (ConfigurableApplicationContext app = startBackend(url)) {
            JdbcTemplate jdbc = app.getBean(JdbcTemplate.class);
            assertThat(jdbc.queryForObject(
                    "SELECT count(*) FROM flyway_schema_history WHERE version IN ('1', '2') AND success", Integer.class))
                    .isEqualTo(2); // V1·V2 한 번씩
            assertThat(checkDefinition(jdbc)).contains("VIDEO_TOO_LONG", "VIDEO_UNREADABLE");
            assertThat(failReasonOf(jdbc, failedId)).isEqualTo("ANALYSIS_FAILED");
            assertRejectsUnknownValue(jdbc);
        }
    }

    @Test
    void 새_DB는_Hibernate가_새_값까지_든_제약으로_만들고_다시_켜도_그대로() throws SQLException {
        String url = createDatabase("fresh_db");

        // 표가 없을 때 V1은 아무것도 안 하고, Hibernate가 값 5개가 든 제약으로 표를 만듦
        try (ConfigurableApplicationContext app = startBackend(url)) {
            JdbcTemplate jdbc = app.getBean(JdbcTemplate.class);
            assertThat(checkDefinition(jdbc)).contains("VIDEO_TOO_LONG", "VIDEO_UNREADABLE");
            Long id = saveAttempt(app, AttemptFailReason.VIDEO_TOO_LONG);
            assertThat(failReasonOf(jdbc, id)).isEqualTo("VIDEO_TOO_LONG");
        }

        try (ConfigurableApplicationContext app = startBackend(url)) { // 다시 켜기
            JdbcTemplate jdbc = app.getBean(JdbcTemplate.class);
            assertThat(checkDefinition(jdbc)).contains("VIDEO_TOO_LONG", "VIDEO_UNREADABLE");
            assertRejectsUnknownValue(jdbc);
        }
    }

    // 임시 PostgreSQL 안에 시험마다 새 DB를 만듦 (두 시험이 서로의 표를 보지 않게)
    private static String createDatabase(String name) throws SQLException {
        try (Connection connection = DriverManager.getConnection(
                POSTGRES.getJdbcUrl(), POSTGRES.getUsername(), POSTGRES.getPassword());
             Statement statement = connection.createStatement()) {
            statement.execute("CREATE DATABASE " + name);
        }
        return "jdbc:postgresql://" + POSTGRES.getHost() + ":" + POSTGRES.getMappedPort(5432) + "/" + name;
    }

    // 백엔드를 실제로 켬. 명령줄 인자로 넘겨야 application.yaml보다 우선함 (properties()로 넘기면 yaml이 이김)
    private static ConfigurableApplicationContext startBackend(String url) {
        return new SpringApplicationBuilder(BackendApplication.class)
                .web(WebApplicationType.NONE)
                .run("--spring.datasource.url=" + url,
                        "--spring.datasource.username=" + POSTGRES.getUsername(),
                        "--spring.datasource.password=" + POSTGRES.getPassword(),
                        "--spring.jpa.show-sql=false",
                        "--analysis.poll-interval-ms=3600000"); // 시험 중에 서버 주기 확인(엔진 호출)이 돌지 않게
    }

    // 엔티티를 거쳐 회차 하나 저장 (제안도 새로 만들어서 회차 번호가 겹치지 않게). reason이 null이면 실패 전 회차
    private static Long saveAttempt(ConfigurableApplicationContext app, AttemptFailReason reason) {
        Proposal proposal = app.getBean(ProposalRepository.class)
                .save(Proposal.builder().title("마이그레이션 시험").build());
        Attempt attempt = Attempt.uploaded(proposal, 1);
        if (reason != null) {
            attempt.markFailed(reason);
        }
        return app.getBean(AttemptRepository.class).save(attempt).getId();
    }

    // 엔진 결과 가져오기로 만든 회차 (video_source = ENGINE). engineReportId는 겹치면 안 돼서 시험마다 다르게
    private static Long saveImported(ConfigurableApplicationContext app, String engineReportId) {
        Proposal proposal = app.getBean(ProposalRepository.class)
                .save(Proposal.builder().title("마이그레이션 시험").build());
        Attempt attempt = Attempt.imported(proposal, 1, engineReportId, "0.9", 4.0, 300.0, LocalDateTime.now(), "{}");
        return app.getBean(AttemptRepository.class).save(attempt).getId();
    }

    private static String failReasonOf(JdbcTemplate jdbc, Long attemptId) {
        return jdbc.queryForObject("SELECT fail_reason FROM attempt WHERE id = ?", String.class, attemptId);
    }

    private static String checkDefinition(JdbcTemplate jdbc) {
        return jdbc.queryForObject(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'attempt_fail_reason_check'",
                String.class);
    }

    // 엔티티를 거치지 않는 저장(직접 SQL·다른 클라이언트)도 제약이 막아야 함 (#122 지원 님 리뷰). 행이 있어야 UPDATE가 검사됨
    private static void assertRejectsUnknownValue(JdbcTemplate jdbc) {
        assertThatThrownBy(() -> jdbc.update("UPDATE attempt SET fail_reason = 'BOGUS'"))
                .isInstanceOf(DataIntegrityViolationException.class);
    }
}
