package com.captainq.coach.coachingplan;

import com.captainq.coach.document.DocumentRef;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineCoachingPlanSuggestion;
import com.captainq.coach.engine.dto.EngineMessage;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.script.ScriptSlide;
import com.captainq.coach.script.ScriptSlideRepository;
import com.captainq.coach.script.SlideContent;
import com.jayway.jsonpath.JsonPath;
import jakarta.servlet.http.Cookie;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 사전 코칭 (W-B8, W3 C9)을 진짜 Postgres에서: V9 테이블·엔티티가 맞는지(ddl validate),
 * 조회 → 선택 → 회차 만들기에서 스냅샷이 남는지, 제안을 지우면 두 표 줄이 FK(ON DELETE CASCADE)로 같이 지워지는지,
 * 남의 제안의 사전 코칭은 404인지. 엔진은 목. Docker가 없으면 건너뜀
 */
@Testcontainers(disabledWithoutDocker = true)
@SpringBootTest(properties = {
        "spring.jpa.show-sql=false",
        "analysis.poll-interval-ms=3600000",
        "auth.jwt-secret=integration-test-secret-integration-test-secret",
        "auth.required=true",
        "qa-talk.base-url=",                  // Q&A 서버로 보내지 않음
        "engine.base-url=http://127.0.0.1:9", // 혹시 불러도 내 컴퓨터의 엔진(8000)을 건드리지 않게
})
@AutoConfigureMockMvc
class CoachingPlanIntegrationTest {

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
    ScriptSlideRepository scriptSlideRepository;
    @Autowired
    JdbcTemplate jdbcTemplate;
    @MockitoBean
    EngineClient engineClient;

    @Test
    void 고르고_회차를_만들면_스냅샷이_남고_제안을_지우면_모두_지워짐() throws Exception {
        Cookie owner = login(1);
        long id = readyProposal(owner, "eng-plan-1");

        String view = mvc.perform(get(planPath(id)).cookie(owner))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.slideNo").value(3))
                .andExpect(jsonPath("$.candidates[0].kind").value("PAUSE"))
                .andExpect(jsonPath("$.selected").isEmpty())
                .andReturn().getResponse().getContentAsString();
        String revision = JsonPath.read(view, "$.revision");

        // 고르기 전에 만든 회차: 근거가 있어서 행동 없이(kind null) 고정 (C9 — C6 다시 말하기의 원문 대조용)
        long beforeSelect = createAttempt(owner, id);
        assertThat(jdbcTemplate.queryForList(
                "select message_id, kind, source_quote from attempt_coaching_plan where attempt_id = ?", beforeSelect))
                .singleElement().satisfies(row -> {
                    assertThat(row.get("message_id")).isEqualTo("M1");
                    assertThat(row.get("kind")).isNull();
                    assertThat(row.get("source_quote")).isEqualTo("전환 절차 장표 글");
                });

        mvc.perform(put(planPath(id)).cookie(owner).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"revision\":\"" + revision + "\",\"kind\":\"PAUSE\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.selected.kind").value("PAUSE"));
        mvc.perform(put(planPath(id)).cookie(owner).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"revision\":\"old\",\"kind\":\"PAUSE\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("COACHING_PLAN_STALE"));

        long attemptId = createAttempt(owner, id);
        assertThat(jdbcTemplate.queryForList(
                "select message_id, kind, revision from attempt_coaching_plan where attempt_id = ?", attemptId))
                .singleElement().satisfies(row -> {
                    assertThat(row.get("message_id")).isEqualTo("M1");
                    assertThat(row.get("kind")).isEqualTo("PAUSE");
                    assertThat(row.get("revision")).isEqualTo(revision);
                });

        mvc.perform(delete("/api/proposals/" + id).cookie(owner)).andExpect(status().isNoContent());

        assertThat(count("select count(*) from message_coaching_plan where proposal_id = ?", id)).isZero();
        assertThat(count("select count(*) from attempt_coaching_plan where attempt_id = ?", attemptId)).isZero();
    }

    @Test
    void 남의_제안의_사전_코칭은_조회도_선택도_404() throws Exception {
        Cookie owner = login(2);
        Cookie other = login(3);
        long id = readyProposal(owner, "eng-plan-2");

        mvc.perform(get(planPath(id)).cookie(other)).andExpect(status().isNotFound());
        mvc.perform(put(planPath(id)).cookie(other).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"revision\":\"r\",\"kind\":\"PAUSE\"}"))
                .andExpect(status().isNotFound());
        assertThat(count("select count(*) from message_coaching_plan where proposal_id = ?", id)).isZero();
    }

    // 메시지 하나("무중단 전환")·그 글이 있는 대본 3장·엔진 발표 건(M1)과 사전 코칭 후보(PAUSE)가 있는 제안
    private long readyProposal(Cookie owner, String engineProjectId) throws Exception {
        long id = createProposal(owner, "사전 코칭 " + engineProjectId);
        mvc.perform(put("/api/proposals/" + id + "/key-messages").cookie(owner).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"messages\":[{\"text\":\"무중단 전환\",\"source\":\"USER\"}]}"))
                .andExpect(status().isOk());
        Proposal proposal = proposalRepository.findById(id).orElseThrow();
        scriptSlideRepository.save(ScriptSlide.drafted(proposal,
                new SlideContent(3, "전환", "전환 절차 장표 글", "저희는 무중단 전환 절차를 준비했습니다"),
                new DocumentRef(1L, 1)));
        jdbcTemplate.update("update proposal set engine_project_id = ? where id = ?", engineProjectId, id);

        when(engineClient.fetchProjectMessages(engineProjectId))
                .thenReturn(List.of(new EngineMessage("M1", "무중단 전환")));
        when(engineClient.suggestCoachingPlan(eq(engineProjectId), any()))
                .thenReturn(Optional.of(new EngineCoachingPlanSuggestion(
                        List.of(new EngineCoachingPlanSuggestion.Candidate("PAUSE", "한 박자 쉬기", "무중단 전환 절차를")),
                        "전환 절차 장표 글", "저희는 무중단 전환 절차를 준비했습니다")));
        return id;
    }

    private long createAttempt(Cookie owner, long proposalId) throws Exception {
        MvcResult attempt = mvc.perform(post("/api/proposals/" + proposalId + "/attempts").cookie(owner)
                        .contentType(MediaType.APPLICATION_JSON).content("{\"videoSource\":\"RECORDING\"}"))
                .andExpect(status().isCreated())
                .andReturn();
        return ((Number) JsonPath.read(attempt.getResponse().getContentAsString(), "$.attemptId")).longValue();
    }

    private static String planPath(long proposalId) {
        return "/api/proposals/" + proposalId + "/messages/M1/coaching-plan";
    }

    private long count(String sql, long id) {
        return jdbcTemplate.queryForObject(sql, Long.class, id);
    }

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
}
