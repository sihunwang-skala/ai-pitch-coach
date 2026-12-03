package com.captainq.coach.attempt;

import com.captainq.coach.BackendApplication;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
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
import java.util.ArrayList;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * 마이그레이션을 임시 PostgreSQL에서 확인 (#122 리뷰).
 * V1: attempt.fail_reason 허용 값에 VIDEO_TOO_LONG·VIDEO_UNREADABLE 추가 / V2: attempt.video_source 허용 값에 ENGINE
 * V6: 기존 Hibernate 업무 테이블과 빈 DB 모두 Flyway → Hibernate validate 순서로 기동.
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

        // 1) 예전에 쓰던 DB 만들기: Hibernate로 표를 만든 뒤 Flyway 기록을 지우고 옛 제약으로 되돌림
        try (ConfigurableApplicationContext app = startBackend(url,
                "--spring.flyway.target=4", "--spring.jpa.hibernate.ddl-auto=update")) {
            failedId = saveAttempt(app, AttemptFailReason.ANALYSIS_FAILED);
            uploadingId = saveAttempt(app, null); // 실패 전이라 fail_reason NULL
            JdbcTemplate jdbc = app.getBean(JdbcTemplate.class);
            jdbc.execute("DROP TABLE proposal_cleanup_task"); // V5 이전 DB에는 이 엔티티가 없었다.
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

        // 2) Flyway가 옛 DB를 0으로 표시하고 마이그레이션 적용 → Hibernate 검증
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
    void 새_DB는_Flyway가_새_값까지_든_제약으로_만들고_다시_켜도_그대로() throws SQLException {
        String url = createDatabase("fresh_db");

        // 새 DB의 attempt는 V6에서 현재 CHECK 제약과 함께 생성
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

    @ParameterizedTest
    @ValueSource(ints = {4, 5})
    void 기존_DB는_행을_보존하며_빈_DB와_같아지고_매핑_칼럼이_사라지면_기동을_거절한다(int baseVersion) throws SQLException {
        String url = createDatabase("v" + baseVersion + "_upgrade");
        List<String> referenceSchema;
        try (ConfigurableApplicationContext app = startBackend(createDatabase("v6_reference_" + baseVersion))) {
            referenceSchema = schemaDefinitions(app.getBean(JdbcTemplate.class));
        }
        Long attemptId;
        try (ConfigurableApplicationContext app = startBackend(url,
                "--spring.flyway.target=" + baseVersion, "--spring.jpa.hibernate.ddl-auto=update")) {
            attemptId = saveAttempt(app, AttemptFailReason.VIDEO_TOO_LONG);
            JdbcTemplate jdbc = app.getBean(JdbcTemplate.class);
            if (baseVersion == 4) {
                // 현재 엔티티로 옛 Hibernate DB를 만드는 시험이라 V5 당시 새로 도입한 표를 제거한다.
                jdbc.execute("DROP TABLE proposal_cleanup_task");
            } else {
                assertThat(schemaDefinitions(jdbc)).isEqualTo(referenceSchema);
                jdbc.update("""
                        INSERT INTO proposal_cleanup_task (proposal_id, kind, target, next_attempt_at, created_at)
                        VALUES (1, 'ENGINE_LIVE_SESSION', 'pending-live', now() + interval '1 day', now())
                        """);
            }
        }
        try (ConfigurableApplicationContext app = startBackend(url)) {
            JdbcTemplate jdbc = app.getBean(JdbcTemplate.class);
            assertThat(failReasonOf(jdbc, attemptId)).isEqualTo("VIDEO_TOO_LONG");
            assertThat(schemaDefinitions(jdbc)).isEqualTo(referenceSchema);
            if (baseVersion == 5) {
                assertThat(jdbc.queryForObject("SELECT attempts FROM proposal_cleanup_task WHERE target = 'pending-live'",
                        Integer.class)).isZero();
            }
            assertThat(jdbc.queryForObject(
                    "SELECT count(*) FROM flyway_schema_history WHERE version = '6' AND success", Integer.class))
                    .isOne();
            jdbc.execute("ALTER TABLE video RENAME COLUMN timeline_key TO legacy_timeline_key");
        }
        assertThatThrownBy(() -> {
            try (ConfigurableApplicationContext ignored = startBackend(url)) {
                // 정상이라면 매핑 검사에서 기동이 중단된다.
            }
        }).hasStackTraceContaining("timeline_key");
    }

    // V5의 제안 삭제 정리 작업을 포함해 14개 업무 테이블의 FK·UNIQUE·CHECK·인덱스와 칼럼 기본값까지 비교
    private static List<String> schemaDefinitions(JdbcTemplate jdbc) {
        return jdbc.queryForList("""
                WITH tables AS (
                    SELECT oid, relname FROM pg_class
                    WHERE relnamespace = current_schema()::regnamespace AND relkind = 'r'
                      AND relname IN ('attempt', 'daily_usage', 'document', 'key_message', 'live_session',
                                      'proposal', 'proposal_cleanup_task', 'qa_question', 'qa_report', 'qa_review_state', 'script_slide',
                                      'user_social_accounts', 'users', 'video')
                )
                SELECT format('column %s.%s %s not_null=%s identity=%s default=%s',
                              t.relname, a.attname, format_type(a.atttypid, a.atttypmod),
                              a.attnotnull, a.attidentity, pg_get_expr(d.adbin, d.adrelid)) AS definition
                FROM tables t JOIN pg_attribute a ON a.attrelid = t.oid
                LEFT JOIN pg_attrdef d ON d.adrelid = t.oid AND d.adnum = a.attnum
                WHERE a.attnum > 0 AND NOT a.attisdropped
                UNION ALL
                SELECT format('constraint %s.%s %s', t.relname, c.conname, pg_get_constraintdef(c.oid))
                FROM tables t JOIN pg_constraint c ON c.conrelid = t.oid
                UNION ALL
                SELECT 'index ' || pg_get_indexdef(i.indexrelid)
                FROM tables t JOIN pg_index i ON i.indrelid = t.oid
                ORDER BY 1
                """, String.class);
    }

    // 임시 PostgreSQL 안에 시험마다 새 DB를 만듦
    private static String createDatabase(String name) throws SQLException {
        try (Connection connection = DriverManager.getConnection(
                POSTGRES.getJdbcUrl(), POSTGRES.getUsername(), POSTGRES.getPassword());
             Statement statement = connection.createStatement()) {
            statement.execute("CREATE DATABASE " + name);
        }
        return "jdbc:postgresql://" + POSTGRES.getHost() + ":" + POSTGRES.getMappedPort(5432) + "/" + name;
    }

    // 백엔드를 실제로 켬. 명령줄 인자로 넘겨야 application.yaml보다 우선함 (properties()로 넘기면 yaml이 이김)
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
