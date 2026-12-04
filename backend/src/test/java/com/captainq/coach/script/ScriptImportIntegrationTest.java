package com.captainq.coach.script;

import com.captainq.coach.document.DocumentRef;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.jayway.jsonpath.JsonPath;
import jakarta.servlet.http.Cookie;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.time.LocalDateTime;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 발표 대본 올리기 기록 (V13)을 진짜 Postgres에서: 올리면 파일 이름·올린 때가 남고(스크립트 importedFile · 제안 홈 · 내 제안 카드),
 * 다시 올리면 덮어쓰고, 지우면(DELETE …/script/import) 기록과 모든 장의 글이 비고, 발표 자료가 바뀌어 스크립트를 다시 만들어도 기록은 남음.
 * 한 장도 못 넣은 대본(자료에 없는 장만)은 기록을 남기지 않고 이전 기록을 그대로 둠. 남의 제안은 404. 엔진은 부르지 않음. Docker가 없으면 건너뜀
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
class ScriptImportIntegrationTest {

    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18");

    @DynamicPropertySource
    static void datasource(DynamicPropertyRegistry registry) throws Exception {
        registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        registry.add("spring.datasource.username", POSTGRES::getUsername);
        registry.add("spring.datasource.password", POSTGRES::getPassword);
        // 빈 저장소 폴더 — 발표 자료 파일이 없어서 스크립트를 다시 만들 때 빈 스크립트가 됨 (backend/uploads를 건드리지 않게)
        registry.add("storage.local-dir", Files.createTempDirectory("script-import-it")::toString);
    }

    @Autowired
    MockMvc mvc;
    @Autowired
    ProposalRepository proposalRepository;
    @Autowired
    ScriptSlideRepository scriptSlideRepository;
    @Autowired
    JdbcTemplate jdbcTemplate;

    @Test
    void 올리면_기록이_남고_다시_올리면_덮어쓰고_지우면_기록과_글이_빔() throws Exception {
        Cookie owner = login(1);
        long id = proposalWithSlides(owner, "대본 기록");

        // 올리기 전: 기록 없음, ② 미완료
        mvc.perform(get(scriptPath(id)).cookie(owner))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.importedFile").isEmpty());
        assertScriptImported(owner, id, false);

        importScript(owner, id, "첫 대본.txt", "[슬라이드 1]\n첫 장 대본\n\n[슬라이드 2]\n둘째 장 대본");
        String first = mvc.perform(get(scriptPath(id)).cookie(owner))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.importedFile.fileName").value("첫 대본.txt"))
                .andExpect(jsonPath("$.importedFile.importedAt").isNotEmpty())
                .andExpect(jsonPath("$.slides[0].text").value("첫 장 대본"))
                .andExpect(jsonPath("$.slides[1].text").value("둘째 장 대본"))
                .andReturn().getResponse().getContentAsString();
        LocalDateTime firstAt = LocalDateTime.parse(JsonPath.read(first, "$.importedFile.importedAt"));
        assertScriptImported(owner, id, true);

        // 다시 올리면 덮어씀 (대본에 없는 2장 글은 그대로)
        importScript(owner, id, "새 대본.txt", "[슬라이드 1]\n고친 첫 장");
        String second = mvc.perform(get(scriptPath(id)).cookie(owner))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.importedFile.fileName").value("새 대본.txt"))
                .andExpect(jsonPath("$.slides[0].text").value("고친 첫 장"))
                .andExpect(jsonPath("$.slides[1].text").value("둘째 장 대본"))
                .andReturn().getResponse().getContentAsString();
        assertThat(LocalDateTime.parse(JsonPath.<String>read(second, "$.importedFile.importedAt"))).isAfterOrEqualTo(firstAt);

        // 지우기: 기록과 모든 장의 글이 빔
        mvc.perform(delete(importPath(id)).cookie(owner)).andExpect(status().isNoContent());
        mvc.perform(get(scriptPath(id)).cookie(owner))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.importedFile").isEmpty())
                .andExpect(jsonPath("$.slides.length()").value(2))
                .andExpect(jsonPath("$.slides[0].text").value(""))
                .andExpect(jsonPath("$.slides[1].text").value(""));
        assertScriptImported(owner, id, false);

        // 한 번 더 지워도 204 (올린 대본이 없어도 같음)
        mvc.perform(delete(importPath(id)).cookie(owner)).andExpect(status().isNoContent());
    }

    @Test
    void 남의_제안의_대본은_지울_수_없고_기록도_그대로() throws Exception {
        Cookie owner = login(2);
        Cookie other = login(3);
        long id = proposalWithSlides(owner, "남의 대본");
        importScript(owner, id, "대본.txt", "[슬라이드 1]\n내 대본");

        mvc.perform(delete(importPath(id)).cookie(other)).andExpect(status().isNotFound());

        mvc.perform(get(scriptPath(id)).cookie(owner))
                .andExpect(jsonPath("$.importedFile.fileName").value("대본.txt"))
                .andExpect(jsonPath("$.slides[0].text").value("내 대본"));
    }

    @Test
    void 발표_자료가_바뀌어_스크립트를_다시_만들어도_대본_기록은_남음() throws Exception {
        Cookie owner = login(4);
        long id = proposalWithSlides(owner, "자료 바뀜");
        importScript(owner, id, "대본.txt", "[슬라이드 1]\n대본 글");

        // 발표 자료를 다시 올린 것처럼 버전만 올림 → 스크립트를 열면 옛 줄(과 대본 글)을 지우고 새로 만듦
        jdbcTemplate.update("update document set version = 2 where proposal_id = ? and type = 'SLIDES'", id);

        mvc.perform(get(scriptPath(id)).cookie(owner))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.slides[0].text").value("대본 글"));

        mvc.perform(post(scriptPath(id) + "/sync").cookie(owner))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.importedFile.fileName").value("대본.txt"));
        assertScriptImported(owner, id, true);
    }

    @Test
    void 한_장도_못_넣은_대본은_기록을_남기지_않고_이전_기록을_그대로_둠() throws Exception {
        Cookie owner = login(5);
        long id = proposalWithSlides(owner, "0장 대본");

        // 처음부터 0장: 2장짜리 자료에 [9장]만 있는 대본 → 200이지만 기록 없음, ② 미완료
        mvc.perform(multipart(importPath(id)).file(scriptFile("9장 대본.txt", "[9장]\n없는 장 대본")).cookie(owner))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.filledCount").value(0))
                .andExpect(jsonPath("$.ignoredSlideNos[0]").value(9));
        mvc.perform(get(scriptPath(id)).cookie(owner))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.importedFile").isEmpty())
                .andExpect(jsonPath("$.slides[0].text").value(""));
        assertScriptImported(owner, id, false);

        // 한 번 올린 뒤 0장 대본: 이전 기록(파일 이름·올린 때)과 글이 그대로
        importScript(owner, id, "대본.txt", "[슬라이드 1]\n첫 장 대본");
        String before = mvc.perform(get(scriptPath(id)).cookie(owner))
                .andReturn().getResponse().getContentAsString();
        String beforeAt = JsonPath.read(before, "$.importedFile.importedAt");

        mvc.perform(multipart(importPath(id)).file(scriptFile("9장 대본.txt", "[9장]\n없는 장 대본")).cookie(owner))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.filledCount").value(0));
        mvc.perform(get(scriptPath(id)).cookie(owner))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.importedFile.fileName").value("대본.txt"))
                .andExpect(jsonPath("$.importedFile.importedAt").value(beforeAt))
                .andExpect(jsonPath("$.slides[0].text").value("첫 장 대본"));
        assertScriptImported(owner, id, true);
    }

    // 발표 자료(2장, 그림은 만들지 않은 것으로 끝냄)와 그 자료로 만든 스크립트 줄 2개가 있는 제안
    private long proposalWithSlides(Cookie owner, String title) throws Exception {
        long id = createProposal(owner, title);
        Long documentId = jdbcTemplate.queryForObject("""
                insert into document (proposal_id, type, file_name, storage_key, version, page_count, extract_status,
                                      preview_pages, created_at, updated_at)
                values (?, 'SLIDES', '발표.pptx', ?, 1, 2, 'DONE', 0, now(), now()) returning id
                """, Long.class, id, "proposals/" + id + "/SLIDES/v1.pptx");
        Proposal proposal = proposalRepository.findById(id).orElseThrow();
        DocumentRef source = new DocumentRef(documentId, 1);
        scriptSlideRepository.save(ScriptSlide.drafted(proposal, new SlideContent(1, "표지", "", ""), source));
        scriptSlideRepository.save(ScriptSlide.drafted(proposal, new SlideContent(2, "목차", "", ""), source));
        return id;
    }

    private void importScript(Cookie owner, long id, String fileName, String text) throws Exception {
        mvc.perform(multipart(importPath(id)).file(scriptFile(fileName, text)).cookie(owner)).andExpect(status().isOk());
    }

    private static MockMultipartFile scriptFile(String fileName, String text) {
        return new MockMultipartFile("file", fileName, MediaType.TEXT_PLAIN_VALUE, text.getBytes(StandardCharsets.UTF_8));
    }

    // 제안 홈과 내 제안 카드가 같은 값을 주는지
    private void assertScriptImported(Cookie owner, long id, boolean expected) throws Exception {
        mvc.perform(get("/api/proposals/" + id + "/home").cookie(owner))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.scriptImported").value(expected));
        mvc.perform(get("/api/proposals").cookie(owner))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[?(@.id == " + id + ")].scriptImported").value(expected));
    }

    private static String scriptPath(long proposalId) {
        return "/api/proposals/" + proposalId + "/script";
    }

    private static String importPath(long proposalId) {
        return scriptPath(proposalId) + "/import";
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
