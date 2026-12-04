package com.captainq.coach.proposal;

import com.captainq.coach.auth.DemoAccountSeeder;
import com.jayway.jsonpath.JsonPath;
import jakarta.servlet.http.Cookie;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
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
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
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
    void canceledVideoReservationsStillCountAndDoNotBlockAnotherAccount() throws Exception {
        Cookie owner = login(1);
        long proposal = createProposal(owner, "업로드 한도");
        for (int i = 0; i < 4; i++) {
            long attempt = createAttempt(owner, proposal);
            mvc.perform(post("/api/videos/uploads").cookie(owner).contentType(MediaType.APPLICATION_JSON)
                            .content(videoUpload(attempt)))
                    .andExpect(status().isCreated());
            mvc.perform(delete("/api/proposals/" + proposal + "/attempts/" + attempt).cookie(owner))
                    .andExpect(status().isNoContent());
        }
        long blocked = createAttempt(owner, proposal);
        mvc.perform(post("/api/videos/uploads").cookie(owner).contentType(MediaType.APPLICATION_JSON)
                        .content(videoUpload(blocked)))
                .andExpect(status().isTooManyRequests())
                .andExpect(jsonPath("$.code").value("VIDEO_UPLOAD_LIMIT"));

        Cookie other = login(2);
        long otherAttempt = createAttempt(other, createProposal(other, "정상 업로드"));
        mvc.perform(post("/api/videos/uploads").cookie(other).contentType(MediaType.APPLICATION_JSON)
                        .content(videoUpload(otherAttempt)))
                .andExpect(status().isCreated());
    }

    private static String videoUpload(long attemptId) {
        return """
                {"attemptId":%d,"fileName":"a.webm","contentType":"video/webm","sizeBytes":1000}
                """.formatted(attemptId);
    }

    @Test
    void questionReplacementRequiresTheDisplayedSnapshot() throws Exception {
        Cookie owner = login(4);
        String path = "/api/proposals/" + createProposal(owner, "질문 판본 검증") + "/qa-questions";
        mvc.perform(put(path).cookie(owner).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"expectedIds\":[],\"questions\":[{\"text\":\"첫 질문\"}]}"))
                .andExpect(status().isOk()).andExpect(jsonPath("$[0].text").value("첫 질문"));
        mvc.perform(put(path).cookie(owner).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"expectedIds\":[],\"questions\":[]}"))
                .andExpect(status().isConflict()).andExpect(jsonPath("$.code").value("QA_QUESTIONS_CHANGED"));
        mvc.perform(put(path).cookie(owner).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"questions\":[]}")).andExpect(status().isBadRequest());
        mvc.perform(get(path).cookie(owner)).andExpect(jsonPath("$[0].text").value("첫 질문"));
    }

    @Test
    void 서버를_다시_켜도_주인_없는_제안은_비공개() throws Exception {
        long legacy = proposalRepository.save(Proposal.builder().title("로그인 전 제안").build()).getId();
        Cookie user1 = login(1);
        Cookie user2 = login(2);
        mvc.perform(get("/api/proposals/" + legacy).cookie(user1)).andExpect(status().isNotFound()); // 주인이 없으면 아무도 못 봄

        seeder.run(null); // 서버를 켤 때 한 번 도는 것과 같음

        mvc.perform(get("/api/proposals/" + legacy).cookie(user1))
                .andExpect(status().isNotFound());
        mvc.perform(get("/api/proposals/" + legacy).cookie(user2)).andExpect(status().isNotFound());
    }

    private long createAttempt(Cookie cookie, long proposalId) throws Exception {
        MvcResult result = mvc.perform(post("/api/proposals/" + proposalId + "/attempts").cookie(cookie)
                        .contentType(MediaType.APPLICATION_JSON).content("{\"videoSource\":\"UPLOAD\"}"))
                .andExpect(status().isCreated())
                .andReturn();
        return ((Number) JsonPath.read(result.getResponse().getContentAsString(), "$.attemptId")).longValue();
    }

    @Test
    void 제안의_소유자는_바꿀_수_없다() {
        Proposal proposal = Proposal.builder().title("개인 제안").build();
        proposal.assignOwner(1L);
        org.assertj.core.api.Assertions.assertThatIllegalStateException()
                .isThrownBy(() -> proposal.assignOwner(2L));
        assertThat(proposal.getOwnerId()).isEqualTo(1L);
    }

    @Test
    void 해석할_수_없는_제안_ID는_서비스_호출_전에_거절한다() throws Exception {
        mvc.perform(get("/api/proposals/invalid").cookie(login(1)))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_INPUT"));
    }

    // 승민 님 #204 리뷰: 지원 님 완료 기준(조회·수정·삭제·분석 시작·서명 URL 발급)을 두 계정으로
    @Test
    void 남의_제안에_문서_업로드_주소_분석_시작_질의응답_접속권은_404() throws Exception {
        Cookie owner = login(1);
        Cookie other = login(2);
        long theirs = createProposal(owner, "A 제안");
        long attemptId = createAttempt(owner, theirs);

        mvc.perform(post("/api/proposals/" + theirs + "/documents/uploads").cookie(other)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"type\":\"SLIDES\",\"fileName\":\"a.pdf\",\"sizeBytes\":1000}"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("PROPOSAL_NOT_FOUND"));
        mvc.perform(multipart("/api/proposals/" + theirs + "/attempts/" + attemptId + "/analyze").cookie(other)
                        .file(new MockMultipartFile("timeline", "timeline.json", "application/json", "{}".getBytes()))
                        .param("videoId", "1"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("PROPOSAL_NOT_FOUND"));
        mvc.perform(post("/api/proposals/" + theirs + "/qa/ticket").cookie(other))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("PROPOSAL_NOT_FOUND"));

        // 주인은 문서 업로드 주소를 받음 (분석 시작·접속권은 영상·엔진·Q&A 서버가 있어야 해서 여기서는 막히는지만 봄)
        mvc.perform(post("/api/proposals/" + theirs + "/documents/uploads").cookie(owner)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"type\":\"SLIDES\",\"fileName\":\"a.pdf\",\"sizeBytes\":1000}"))
                .andExpect(status().isCreated());
    }

    @Test
    void 내_제안이어도_다른_제안의_회차를_그_주소로_부르면_404() throws Exception {
        Cookie owner = login(3);
        long first = createProposal(owner, "제안1");
        long second = createProposal(owner, "제안2");
        long secondAttempt = createAttempt(owner, second);

        mvc.perform(get("/api/proposals/" + first + "/attempts/" + secondAttempt).cookie(owner))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("ATTEMPT_NOT_FOUND"));
        mvc.perform(get("/api/proposals/" + second + "/attempts/" + secondAttempt).cookie(owner))
                .andExpect(status().isOk());
    }
}
