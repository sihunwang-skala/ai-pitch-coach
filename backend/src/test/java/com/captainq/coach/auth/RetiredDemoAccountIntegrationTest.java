package com.captainq.coach.auth;

import jakarta.servlet.http.Cookie;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import static org.assertj.core.api.Assertions.assertThat;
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

    @Autowired MockMvc mvc;
    @Autowired UserRepository users;
    @Autowired PasswordEncoder encoder;
    @Autowired AuthTokenService tokens;
    @Autowired JdbcTemplate jdbc;

    @Test
    void productionRejectsSharedCredentialsAndAlreadyIssuedSessions() throws Exception {
        assertThat(users.findByEmail("user1@captainq.dev")).isEmpty();
        User legacy = users.saveAndFlush(User.withPassword("user1@captainq.dev", "시연 계정",
                encoder.encode("old-test-password")));
        Cookie oldCookie = new Cookie("captainq_auth", tokens.issue(legacy.getId(), AuthProvider.EMAIL));
        mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"user1@captainq.dev\",\"password\":\"old-test-password\"}"))
                .andExpect(status().isUnauthorized());
        mvc.perform(get("/api/proposals").cookie(oldCookie)).andExpect(status().isUnauthorized());

        // A renamed legacy row still has the retirement marker set by the migration.
        jdbc.update("update users set email = ?, retired_demo_account = true where id = ?",
                "retired@example.com", legacy.getId());
        mvc.perform(get("/api/auth/me").cookie(oldCookie)).andExpect(status().isUnauthorized());

        User personal = users.saveAndFlush(User.withPassword("verified-owner@example.com", "개인 계정",
                encoder.encode("individual-test-password")));
        Cookie personalCookie = new Cookie("captainq_auth", tokens.issue(personal.getId(), AuthProvider.EMAIL));
        mvc.perform(get("/api/auth/me").cookie(personalCookie)).andExpect(status().isOk());
    }
}
