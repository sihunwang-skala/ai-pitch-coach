package com.captainq.coach.auth;

import jakarta.servlet.http.Cookie;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.datasource.init.ScriptUtils;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoSpyBean;
import org.springframework.test.web.servlet.MockMvc;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import javax.sql.DataSource;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.doReturn;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@Testcontainers(disabledWithoutDocker = true)
@SpringBootTest(properties = {"auth.production=true", "auth.required=true", "auth.signup-enabled=false"})
@AutoConfigureMockMvc
class RetiredDemoAccountIntegrationTest {
    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18");

    @DynamicPropertySource
    static void datasource(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        registry.add("spring.datasource.username", POSTGRES::getUsername);
        registry.add("spring.datasource.password", POSTGRES::getPassword);
    }

    @MockitoSpyBean DemoAccountPolicy demoAccounts;
    @Autowired MockMvc mvc;
    @Autowired UserRepository users;
    @Autowired PasswordEncoder encoder;
    @Autowired AuthTokenService tokens;
    @Autowired JdbcTemplate jdbc;
    @Autowired DataSource dataSource;

    @Test
    void existingSharedRowsAreMarkedWithoutRetiringPersonalAccounts() throws Exception {
        try (var conn = dataSource.getConnection(); var query = conn.createStatement()) {
            conn.setAutoCommit(false);
            try {
                query.execute("CREATE SCHEMA legacy_fixture");
                query.execute("SET LOCAL search_path TO legacy_fixture");
                query.execute("CREATE TABLE users (id bigint PRIMARY KEY, email text NOT NULL)");
                query.executeUpdate("INSERT INTO users VALUES (1, 'User1@captainq.dev'), (2, 'owner@example.com')");
                var migration = new ClassPathResource("db/migration/V11__retire_shared_accounts.sql");
                ScriptUtils.executeSqlScript(conn, migration);
                ScriptUtils.executeSqlScript(conn, migration);
                try (var rows = query.executeQuery("SELECT user_id FROM retired_demo_account")) {
                    assertThat(rows.next()).isTrue();
                    assertThat(rows.getLong(1)).isEqualTo(1);
                    assertThat(rows.next()).isFalse();
                }
            } finally {
                conn.rollback();
            }
        }
    }

    @Test
    void productionAcceptsExistingDemoCredentialsAndSessionsButNotRenamedRetiredIds() throws Exception {
        for (String email : DemoAccountPolicy.EMAILS) {
            assertThat(users.findByEmail(email)).isEmpty();
            User legacy = users.saveAndFlush(User.withPassword(email, "시연 계정",
                    encoder.encode("old-test-password")));
            Cookie oldCookie = new Cookie("captainq_auth", tokens.issue(legacy.getId(), AuthProvider.EMAIL, legacy.getTokenVersion()));
            jdbc.update("insert into retired_demo_account (user_id) values (?)", legacy.getId());
            mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                            .content("{\"email\":\"" + email + "\",\"password\":\"old-test-password\"}"))
                    .andExpect(status().isOk());
            mvc.perform(get("/api/proposals").cookie(oldCookie)).andExpect(status().isOk());

            jdbc.update("update users set email = ? where id = ?", "retired-" + legacy.getId() + "@example.com", legacy.getId());
            mvc.perform(get("/api/auth/me").cookie(oldCookie)).andExpect(status().isUnauthorized());
        }

        User personal = users.saveAndFlush(User.withPassword("verified-owner@example.com", "개인 계정",
                encoder.encode("individual-test-password")));
        Cookie personalCookie = new Cookie("captainq_auth", tokens.issue(personal.getId(), AuthProvider.EMAIL, personal.getTokenVersion()));
        mvc.perform(get("/api/auth/me").cookie(personalCookie)).andExpect(status().isOk());
    }

    @Test
    void cutoverBlocksSharedPasswordsAndIssuedCookiesWhilePersonalAccountsKeepAccess() throws Exception {
        doReturn(true).when(demoAccounts).retireSharedAccounts();
        String reserved = DemoAccountPolicy.EMAILS.getFirst();
        User shared = users.findByEmail(reserved).orElseGet(() ->
                users.saveAndFlush(User.withPassword(reserved, "시연 계정", encoder.encode("shared-test-password"))));
        Cookie sharedCookie = new Cookie("captainq_auth", tokens.issue(shared.getId(), AuthProvider.EMAIL,
                shared.getTokenVersion()));
        User personal = users.saveAndFlush(User.withPassword("cutover-owner@example.com", "개인 계정",
                encoder.encode("personal-test-password")));
        Cookie personalCookie = new Cookie("captainq_auth", tokens.issue(personal.getId(), AuthProvider.EMAIL,
                personal.getTokenVersion()));
        try {
            mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                            .content("{\"email\":\"" + reserved + "\",\"password\":\"shared-test-password\"}"))
                    .andExpect(status().isUnauthorized());
            mvc.perform(get("/api/proposals").cookie(sharedCookie)).andExpect(status().isUnauthorized());
            mvc.perform(get("/api/proposals").cookie(personalCookie)).andExpect(status().isOk());
        } finally {
            users.deleteById(shared.getId());
        }
    }
}
