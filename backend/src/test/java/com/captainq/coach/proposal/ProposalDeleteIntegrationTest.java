package com.captainq.coach.proposal;

import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.storage.StorageDeleteException;
import com.captainq.coach.live.LiveSession;
import com.captainq.coach.live.LiveSessionRepository;
import com.captainq.coach.live.QaReport;
import com.captainq.coach.live.QaReportRepository;
import com.captainq.coach.live.QaReviewState;
import com.captainq.coach.live.QaReviewStateRepository;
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
import org.springframework.test.context.bean.override.mockito.MockitoSpyBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDateTime;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.reset;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 제안을 지우면 딸린 자료가 남지 않음 (보안 점검표 3번).
 * 진짜 Postgres에서 받아쓰기 세션·질의응답 리포트·다시 출제 기록 줄이 FK(ON DELETE CASCADE)로 같이 지워지는지,
 * 로컬 저장소에서 DB에 키가 없는 파일(옛 버전 문서·장표 그림, 끝내지 않은 업로드)까지 지워지고 다른 제안 파일은 남는지 봄.
 * Docker가 없으면 건너뜀
 */
@Testcontainers(disabledWithoutDocker = true)
@SpringBootTest(properties = {
        "spring.jpa.show-sql=false",
        "analysis.poll-interval-ms=3600000",
        "auth.jwt-secret=integration-test-secret-integration-test-secret",
        "auth.required=true",
        "qa-talk.base-url=",                // Q&A 서버로 보내지 않음
        "engine.base-url=http://127.0.0.1:9", // 혹시 불러도 내 컴퓨터의 엔진(8000)을 건드리지 않게
})
@AutoConfigureMockMvc
class ProposalDeleteIntegrationTest {

    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18");

    static final Path STORAGE_DIR = tempDir();

    @DynamicPropertySource
    static void properties(DynamicPropertyRegistry registry) {
        registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        registry.add("spring.datasource.username", POSTGRES::getUsername);
        registry.add("spring.datasource.password", POSTGRES::getPassword);
        registry.add("storage.local-dir", STORAGE_DIR::toString);
        registry.add("document.storage-dir", () -> STORAGE_DIR.resolve("legacy").toString());
    }

    @Autowired
    MockMvc mvc;
    @Autowired
    ProposalRepository proposalRepository;
    @Autowired
    LiveSessionRepository liveSessionRepository;
    @Autowired
    QaReportRepository qaReportRepository;
    @Autowired
    QaReviewStateRepository qaReviewStateRepository;
    @MockitoSpyBean
    ObjectStorage objectStorage; // 진짜 로컬 저장소 + 한 시험에서만 S3 실패 흉내
    @MockitoBean
    EngineClient engineClient; // 엔진 대신 (받아쓰기 세션 지우기 성공·실패 흉내)
    @Autowired
    ProposalCleanupTaskRepository cleanupTaskRepository;
    @Autowired
    ProposalCleanup proposalCleanup;
    @Autowired
    JdbcTemplate jdbcTemplate;

    @Test
    void 제안을_지우면_질의응답_줄과_제안_폴더의_파일이_모두_지워지고_다른_제안은_그대로() throws Exception {
        Cookie user2 = login(2);
        long id = createProposal(user2, "지울 제안");
        long other = createProposal(user2, "남길 제안");
        Proposal proposal = proposalRepository.findById(id).orElseThrow();

        liveSessionRepository.save(LiveSession.opened(proposal, "live-del-1"));
        when(engineClient.deleteLiveSession("live-del-1")).thenReturn(true);
        qaReportRepository.save(new QaReport(proposal, "live-del-1", 1, "{\"status\":\"ready\"}"));
        qaReviewStateRepository.save(new QaReviewState(proposal, "{\"practice\":1}"));

        // DB에 키가 남지 않은 파일들 (옛 버전 문서, 끝내지 않은 업로드, 옛 버전 장표 그림)과 다른 제안 파일
        objectStorage.put("proposals/" + id + "/RFP/v1.pdf", new byte[]{1}, "application/pdf");
        objectStorage.put("proposals/staging/" + id + "/RFP/0f8c.pdf", new byte[]{2}, "application/pdf");
        objectStorage.put("slides/" + id + "/5-v1/1.jpg", new byte[]{3}, "image/jpeg");
        objectStorage.put("proposals/" + other + "/RFP/v1.pdf", new byte[]{4}, "application/pdf");

        mvc.perform(delete("/api/proposals/" + id).cookie(user2)).andExpect(status().isNoContent());

        assertThat(proposalRepository.findById(id)).isEmpty();
        assertThat(liveSessionRepository.findByEngineLiveId("live-del-1")).isEmpty();
        assertThat(qaReportRepository.existsByProposalId(id)).isFalse();
        assertThat(qaReviewStateRepository.findByProposalId(id)).isEmpty();

        assertThat(objectStorage.findSize("proposals/" + id + "/RFP/v1.pdf")).isEmpty();
        assertThat(objectStorage.findSize("proposals/staging/" + id + "/RFP/0f8c.pdf")).isEmpty();
        assertThat(objectStorage.findSize("slides/" + id + "/5-v1/1.jpg")).isEmpty();
        assertThat(objectStorage.findSize("proposals/" + other + "/RFP/v1.pdf")).contains(1L);
        assertThat(proposalRepository.findById(other)).isPresent();
        assertThat(otherPending(id)).isEmpty();
        var staging = cleanupTaskRepository.findAllByProposalId(id).getFirst();
        String lateKey = staging.getTarget() + "RFP/late.pdf";
        objectStorage.put(lateKey, new byte[]{5}, "application/pdf");
        jdbcTemplate.update("update proposal_cleanup_task set next_attempt_at = ? where id = ?",
                LocalDateTime.now().minusMinutes(1), staging.getId());
        proposalCleanup.retryDue();
        assertThat(objectStorage.findSize(lateKey)).isEmpty();
        assertThat(cleanupTaskRepository.findAllByProposalId(id)).isEmpty();
        assertThat(jdbcTemplate.queryForObject(
                "select count(*) from proposal_cleanup_receipt where task_id=? and completed_at>=created_at",
                Long.class, staging.getId())).isOne();
        verify(engineClient).deleteLiveSession("live-del-1"); // 엔진 받아쓰기 세션도 지움
    }

    @Test
    void 커밋_뒤_엔진_받아쓰기_세션을_못_지우면_정리_작업이_남고_다시_성공하면_사라짐() throws Exception { // #256 지원 님 P2
        Cookie user2 = login(2);
        long id = createProposal(user2, "엔진이 실패하는 제안");
        liveSessionRepository.save(LiveSession.opened(proposalRepository.findById(id).orElseThrow(), "live-del-2"));
        when(engineClient.deleteLiveSession("live-del-2")).thenReturn(false); // 엔진 연결 실패

        mvc.perform(delete("/api/proposals/" + id).cookie(user2)).andExpect(status().isNoContent());

        List<ProposalCleanupTask> left = otherPending(id);
        assertThat(left).singleElement().satisfies(task -> {
            assertThat(task.getKind()).isEqualTo(ProposalCleanupKind.ENGINE_LIVE_SESSION);
            assertThat(task.getTarget()).isEqualTo("live-del-2");
            assertThat(task.getAttempts()).isEqualTo(1);
            assertThat(task.getLastError()).isEqualTo("ENGINE:LIVE_SESSION_FAILED");
        });

        when(engineClient.deleteLiveSession("live-del-2")).thenReturn(true); // 엔진이 다시 됨
        proposalCleanup.run(left.getFirst().getId());

        assertThat(otherPending(id)).isEmpty();
    }

    @Test
    void 커밋_뒤_폴더를_못_지우면_정리_작업이_남고_다시_하면_지워짐() throws Exception { // #256 지원 님 P2
        Cookie user2 = login(2);
        long id = createProposal(user2, "S3가 실패하는 제안");
        objectStorage.put("slides/" + id + "/5-v1/1.jpg", new byte[]{3}, "image/jpeg");
        doThrow(new StorageDeleteException("DeleteObjects:partial:AccessDenied"))
                .when(objectStorage).deleteAll("slides/" + id + "/");

        mvc.perform(delete("/api/proposals/" + id).cookie(user2)).andExpect(status().isNoContent()); // 요청은 성공

        assertThat(proposalRepository.findById(id)).isEmpty();
        List<ProposalCleanupTask> left = otherPending(id);
        assertThat(left).singleElement().satisfies(task -> {
            assertThat(task.getKind()).isEqualTo(ProposalCleanupKind.OBJECT_FOLDER);
            assertThat(task.getTarget()).isEqualTo("slides/" + id + "/");
            assertThat(task.getAttempts()).isEqualTo(1);
            assertThat(task.getLastError()).isEqualTo("DeleteObjects:partial:AccessDenied");
        });
        assertThat(objectStorage.findSize("slides/" + id + "/5-v1/1.jpg")).isPresent();

        reset(objectStorage); // 저장소가 다시 됨
        proposalCleanup.run(left.getFirst().getId());

        assertThat(otherPending(id)).isEmpty();
        assertThat(objectStorage.findSize("slides/" + id + "/5-v1/1.jpg")).isEmpty();
    }

    @Test
    void 업로드_중이던_회차는_주소가_끝난_뒤_늦게_도착한_영상까지_지움() throws Exception { // #256 지원 님 승인 코멘트
        Cookie user2 = login(2);
        long id = createProposal(user2, "올리는 중에 지운 제안");
        MvcResult attempt = mvc.perform(post("/api/proposals/" + id + "/attempts").cookie(user2)
                        .contentType(MediaType.APPLICATION_JSON).content("{\"videoSource\":\"UPLOAD\"}"))
                .andExpect(status().isCreated())
                .andReturn();
        long attemptId = ((Number) JsonPath.read(attempt.getResponse().getContentAsString(), "$.attemptId")).longValue();
        MvcResult reservation = mvc.perform(post("/api/videos/uploads").cookie(user2).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"attemptId\":" + attemptId + ",\"fileName\":\"a.webm\",\"contentType\":\"video/webm\",\"sizeBytes\":1000}"))
                .andExpect(status().isCreated()).andReturn();
        long videoId = ((Number) JsonPath.read(reservation.getResponse().getContentAsString(), "$.videoId")).longValue();

        mvc.perform(delete("/api/proposals/" + id).cookie(user2)).andExpect(status().isNoContent());

        String folder = "videos/" + attemptId + "/";
        String staging = folder + videoId + "/upload.webm";
        List<ProposalCleanupTask> left = otherPending(id);
        assertThat(left).extracting(ProposalCleanupTask::getKind, ProposalCleanupTask::getTarget)
                .containsExactlyInAnyOrder(org.assertj.core.groups.Tuple.tuple(ProposalCleanupKind.OBJECT_FOLDER, folder),
                        org.assertj.core.groups.Tuple.tuple(ProposalCleanupKind.OBJECT_KEY, staging));
        assertThat(left).allSatisfy(task -> {
            assertThat(task.getAttempts()).isZero();
            assertThat(task.getNextAttemptAt()).isAfter(LocalDateTime.now().plusHours(2));
        });

        objectStorage.put(staging, new byte[]{5}, "video/webm");
        proposalCleanup.retryDue();
        assertThat(objectStorage.findSize(staging)).isPresent();
        assertThat(otherPending(id)).hasSize(2);

        for (ProposalCleanupTask task : left) {
            jdbcTemplate.update("update proposal_cleanup_task set next_attempt_at = ? where id = ?",
                    LocalDateTime.now().minusMinutes(1), task.getId());
        }
        proposalCleanup.retryDue();
        assertThat(objectStorage.findSize(staging)).isEmpty();
        assertThat(otherPending(id)).isEmpty(); // 한 번 지우면 끝
    }

    private List<ProposalCleanupTask> otherPending(long proposalId) {
        String staging = "proposals/staging/" + proposalId + "/";
        List<ProposalCleanupTask> pending = cleanupTaskRepository.findAllByProposalId(proposalId);
        assertThat(pending).filteredOn(t -> staging.equals(t.getTarget())).singleElement().satisfies(task -> {
            assertThat(task.getKind()).isEqualTo(ProposalCleanupKind.OBJECT_FOLDER);
            assertThat(task.getNextAttemptAt()).isAfter(LocalDateTime.now().plusHours(2));
        });
        return pending.stream().filter(t -> !staging.equals(t.getTarget())).toList();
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

    private static Path tempDir() {
        try {
            return Files.createTempDirectory("proposal-delete-test");
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }
}
