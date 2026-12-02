package com.captainq.coach.proposal;

import com.captainq.coach.auth.DemoAccountSeeder;
import com.jayway.jsonpath.JsonPath;
import jakarta.servlet.http.Cookie;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 제안은 주인만 봄 (12/2 인서 님). 남의 제안과 그 아래 주소(회차·문서·홈 …)·영상은 없는 것처럼 404.
 * 로그인 강제(auth.required=true)를 켠 운영 최종 모습. Docker가 없으면 건너뜀
 */
@Testcontainers(disabledWithoutDocker = true)
@SpringBootTest(properties = {
        "spring.jpa.show-sql=false",
        "analysis.poll-interval-ms=3600000",
        "auth.jwt-secret=integration-test-secret-integration-test-secret",
        "auth.required=true",
})
@AutoConfigureMockMvc
class ProposalOwnershipIntegrationTest {

    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18");

    @DynamicPropertySource
    static void datasource(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        registry.add("spring.datasource.username", POSTGRES::getUsername);
        registry.add("spring.datasource.password", POSTGRES::getPassword);
    }

    @Autowired
    MockMvc mvc;
    @Autowired
    ProposalRepository proposalRepository;
    @Autowired
    DemoAccountSeeder seeder;

    private Cookie login(int n) throws Exception {
        MvcResult result = mvc.perform(post("/api/auth/login").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"email\":\"user" + n + "@captainq.dev\",\"password\":\"captainq" + n + "!\"}"))
                .andExpect(status().isOk())
                .andReturn();
        return result.getResponse().getCookie("captainq_auth");
    }

    private long createProposal(Cookie cookie, String title) throws Exception {
        MvcResult result = mvc.perform(post("/api/proposals").cookie(cookie).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"title\":\"" + title + "\"}"))
                .andExpect(status().isCreated())
                .andReturn();
        return ((Number) JsonPath.read(result.getResponse().getContentAsString(), "$.id")).longValue();
    }

    @Test
    void 목록과_조회는_내_제안만() throws Exception {
        Cookie user1 = login(1);
        Cookie user2 = login(2);
        long mine = createProposal(user1, "user1 제안");
        long theirs = createProposal(user2, "user2 제안");

        String list = mvc.perform(get("/api/proposals").cookie(user1))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsString();
        List<Number> ids = JsonPath.read(list, "$[*].id");
        assertThat(ids.stream().map(Number::longValue)).contains(mine).doesNotContain(theirs);

        mvc.perform(get("/api/proposals/" + mine).cookie(user1))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.title").value("user1 제안"));
    }

    @Test
    void 남의_제안과_그_아래_주소는_404() throws Exception {
        Cookie user1 = login(1);
        Cookie user3 = login(3);
        long theirs = createProposal(user3, "user3 제안");

        for (String path : List.of("/api/proposals/" + theirs, "/api/proposals/" + theirs + "/home",
                "/api/proposals/" + theirs + "/attempts", "/api/proposals/" + theirs + "/documents",
                "/api/proposals/" + theirs + "/key-messages", "/api/proposals/" + theirs + "/qa-questions")) {
            mvc.perform(get(path).cookie(user1))
                    .andExpect(status().isNotFound())
                    .andExpect(jsonPath("$.code").value("PROPOSAL_NOT_FOUND"));
        }
        mvc.perform(patch("/api/proposals/" + theirs).cookie(user1).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"title\":\"가로채기\"}"))
                .andExpect(status().isNotFound());
        mvc.perform(delete("/api/proposals/" + theirs).cookie(user1))
                .andExpect(status().isNotFound());
        mvc.perform(post("/api/proposals/" + theirs + "/attempts").cookie(user1).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"videoSource\":\"UPLOAD\"}"))
                .andExpect(status().isNotFound());

        // 주인은 그대로 보고 지울 수 있음
        mvc.perform(get("/api/proposals/" + theirs).cookie(user3))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.title").value("user3 제안"));
        mvc.perform(delete("/api/proposals/" + theirs).cookie(user3)).andExpect(status().isNoContent());
    }

    @Test
    void 남의_회차에_영상을_올릴_수_없음() throws Exception {
        Cookie user4 = login(4);
        Cookie user5 = login(5);
        long theirs = createProposal(user4, "user4 제안");
        MvcResult attempt = mvc.perform(post("/api/proposals/" + theirs + "/attempts").cookie(user4)
                        .contentType(MediaType.APPLICATION_JSON).content("{\"videoSource\":\"UPLOAD\"}"))
                .andExpect(status().isCreated())
                .andReturn();
        long attemptId = ((Number) JsonPath.read(attempt.getResponse().getContentAsString(), "$.attemptId")).longValue();

        String upload = "{\"attemptId\":" + attemptId + ",\"fileName\":\"a.webm\",\"contentType\":\"video/webm\",\"sizeBytes\":1000}";
        mvc.perform(post("/api/videos/uploads").cookie(user5).contentType(MediaType.APPLICATION_JSON).content(upload))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("ATTEMPT_NOT_FOUND"));
        MvcResult mine = mvc.perform(post("/api/videos/uploads").cookie(user4).contentType(MediaType.APPLICATION_JSON).content(upload))
                .andExpect(status().isCreated())
                .andReturn();
        long videoId = ((Number) JsonPath.read(mine.getResponse().getContentAsString(), "$.videoId")).longValue();
        mvc.perform(post("/api/videos/" + videoId + "/complete").cookie(user5))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("VIDEO_NOT_FOUND"));
        mvc.perform(get("/api/videos/" + videoId + "/download").cookie(user5))
                .andExpect(status().isNotFound());
    }

    @Test
    void 주인_없는_예전_제안은_서버를_켤_때_user1에게() throws Exception {
        long legacy = proposalRepository.save(Proposal.builder().title("로그인 전 제안").build()).getId();
        Cookie user1 = login(1);
        Cookie user2 = login(2);
        mvc.perform(get("/api/proposals/" + legacy).cookie(user1)).andExpect(status().isNotFound()); // 주인이 없으면 아무도 못 봄

        seeder.run(null); // 서버를 켤 때 한 번 도는 것과 같음

        mvc.perform(get("/api/proposals/" + legacy).cookie(user1))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.title").value("로그인 전 제안"));
        mvc.perform(get("/api/proposals/" + legacy).cookie(user2)).andExpect(status().isNotFound());
    }
}
