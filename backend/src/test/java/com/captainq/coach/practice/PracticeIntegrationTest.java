package com.captainq.coach.practice;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EnginePracticeOutcome;
import com.captainq.coach.engine.dto.EnginePracticeRequest;
import com.captainq.coach.engine.dto.EnginePracticeResult;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.jayway.jsonpath.JsonPath;
import jakarta.servlet.http.Cookie;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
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

import java.io.IOException;
import java.io.UncheckedIOException;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDateTime;
import java.util.List;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.reset;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * 부분 연습 (W-B5, W3 C6)을 진짜 Postgres에서: V8과 엔티티(ddl validate), 잠금·쿼리, 상태 흐름과 횟수,
 * 소유·다른 회차, 엔진 바쁨·시간 초과·임대 만료·늦은 응답, 사용자 슬롯, 제안 삭제 정리. 엔진은 목, 저장소는 로컬 폴더.
 * Docker가 없으면 건너뜀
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
class PracticeIntegrationTest {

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

    private static final String REPORT = """
            {"status": "DONE", "messages": {"checks": [
              {"id": "M1", "text": "기준은 95% 이상", "pass": true, "quote": "기준은 95% 이상입니다", "t": 161.2},
              {"id": "M2", "text": "무중단 전환", "pass": false}]}}""";
    private static final byte[] AUDIO = new byte[]{1, 2, 3, 4};
    private static final EnginePracticeResult RESULT = new EnginePracticeResult("기준은 95% 달성입니다", 4.2,
            new EnginePracticeResult.Check(false, List.of(), List.of("95% 이상")),
            new EnginePracticeResult.Check(true, List.of(), List.of()),
            new EnginePracticeResult.PauseComparison("COMPARABLE", 0.2, 0.8, 0.6),
            List.of(new EnginePracticeResult.Pause("기준은", 0.8)), 5.1, "NOT_MEASURED",
            new EnginePracticeResult.Original("기준은 95% 이상입니다", 161.2, 163.0, 4.8, List.of()));

    @Autowired
    MockMvc mvc;
    @Autowired
    ProposalRepository proposalRepository;
    @Autowired
    AttemptRepository attemptRepository;
    @Autowired
    PracticeStore practiceStore;
    @Autowired
    PracticeService practiceService;
    @Autowired
    ObjectStorage objectStorage;
    @Autowired
    JdbcTemplate jdbcTemplate;
    @MockitoBean
    EngineClient engineClient;

    private Cookie owner;
    private long proposalId;
    private long attemptId;

    @BeforeEach
    void doneAttempt() throws Exception {
        reset(engineClient);
        when(engineClient.requestPractice(anyString(), any())).thenReturn(EnginePracticeOutcome.done(RESULT));
        owner = login(1);
        proposalId = createProposal(owner, "부분 연습");
        attemptId = doneAttempt(proposalId);
    }

    @Test
    void 만들고_올리고_분석하면_DONE이고_다시_불러도_엔진은_한_번() throws Exception {
        long practiceId = create("M1", "audio/webm;codecs=opus", AUDIO.length)
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.tryNo").value(1))
                .andExpect(jsonPath("$.completedCount").value(0))
                .andExpect(jsonPath("$.uploadUrl").isNotEmpty())
                .andReturn().getResponse().getContentAsString().transform(PracticeIntegrationTest::practiceId);

        analyze(practiceId).andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("PRACTICE_AUDIO_NOT_UPLOADED")); // 아직 안 올림
        upload(practiceId, "webm");

        analyze(practiceId).andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("DONE"))
                .andExpect(jsonPath("$.completedCount").value(1))
                .andExpect(jsonPath("$.result.saidText").value("기준은 95% 달성입니다"))
                .andExpect(jsonPath("$.result.content.ok").value(false))
                .andExpect(jsonPath("$.result.content.changed[0]").value("95% 이상"))
                .andExpect(jsonPath("$.result.lineCheck.ok").value(true))
                .andExpect(jsonPath("$.result.pauseComparison.deltaSec").value(0.6))
                .andExpect(jsonPath("$.result.pauses[0].afterText").value("기준은"))
                .andExpect(jsonPath("$.result.gesture").value("NOT_MEASURED"))
                .andExpect(jsonPath("$.result.original.t0").value(161.2));
        analyze(practiceId).andExpect(status().isOk()).andExpect(jsonPath("$.status").value("DONE"));

        ArgumentCaptor<EnginePracticeRequest> sent = ArgumentCaptor.forClass(EnginePracticeRequest.class);
        verify(engineClient, times(1)).requestPractice(anyString(), sent.capture());
        assertThat(sent.getValue().practiceId()).isEqualTo(String.valueOf(practiceId));
        assertThat(sent.getValue().idempotencyKey()).isEqualTo("practice-" + practiceId);
        assertThat(sent.getValue().line()).isEqualTo("기준은 95% 이상입니다");

        mvc.perform(get(practicesPath() + "?messageId=M1").cookie(owner)).andExpect(status().isOk())
                .andExpect(jsonPath("$[0].practiceId").value(practiceId))
                .andExpect(jsonPath("$[0].completedCount").value(1));
        mvc.perform(get(practicesPath() + "/" + practiceId + "/audio").cookie(owner)).andExpect(status().isOk())
                .andExpect(jsonPath("$.url").isNotEmpty());
        assertThat(jdbcTemplate.queryForObject("select audio_key from practice where id = ?", String.class, practiceId))
                .isEqualTo("practices/" + attemptId + "/" + practiceId + ".webm");
    }

    @Test
    void 만들기_확인_메시지_녹음_대사_회차_상태() throws Exception {
        create("M9", "audio/webm", 10).andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("PRACTICE_MESSAGE_NOT_FOUND"));
        create("M1", "audio/mpeg", 10).andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("PRACTICE_AUDIO_INVALID"));
        create("M1", "audio/wav", 0).andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("PRACTICE_AUDIO_INVALID"));
        create("M1", "audio/ogg", 10L * 1024 * 1024 + 1).andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("PRACTICE_AUDIO_INVALID"));
        mvc.perform(post(practicesPath()).cookie(owner).contentType(MediaType.APPLICATION_JSON)
                        .content(body("M1", "가".repeat(301), "audio/webm", 10)))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.code").value("INVALID_INPUT"));

        long mp4 = practiceId(create("M1", "audio/mp4", 10).andExpect(status().isCreated())
                .andReturn().getResponse().getContentAsString());
        assertThat(jdbcTemplate.queryForObject("select audio_key from practice where id = ?", String.class, mp4))
                .endsWith(".m4a");

        MvcResult uploading = mvc.perform(post("/api/proposals/" + proposalId + "/attempts").cookie(owner)
                        .contentType(MediaType.APPLICATION_JSON).content("{\"videoSource\":\"UPLOAD\"}"))
                .andExpect(status().isCreated()).andReturn();
        long notDone = ((Number) JsonPath.read(uploading.getResponse().getContentAsString(), "$.attemptId")).longValue();
        mvc.perform(post("/api/proposals/" + proposalId + "/attempts/" + notDone + "/practices").cookie(owner)
                        .contentType(MediaType.APPLICATION_JSON).content(body("M1", "대사", "audio/webm", 10)))
                .andExpect(status().isConflict()).andExpect(jsonPath("$.code").value("REPORT_NOT_DONE"));
    }

    @Test
    void 남의_제안과_다른_제안의_회차와_다른_회차의_연습은_404() throws Exception {
        long practiceId = uploadedPractice("M1");

        Cookie other = login(2);
        mvc.perform(get(practicesPath() + "?messageId=M1").cookie(other)).andExpect(status().isNotFound());
        mvc.perform(post(practicesPath() + "/" + practiceId + "/analyze").cookie(other)).andExpect(status().isNotFound());

        long otherProposal = createProposal(owner, "다른 제안");
        long otherAttempt = doneAttempt(otherProposal);
        mvc.perform(get("/api/proposals/" + proposalId + "/attempts/" + otherAttempt + "/practices?messageId=M1")
                        .cookie(owner))
                .andExpect(status().isNotFound()).andExpect(jsonPath("$.code").value("ATTEMPT_NOT_FOUND"));
        mvc.perform(post("/api/proposals/" + otherProposal + "/attempts/" + otherAttempt + "/practices/"
                        + practiceId + "/analyze").cookie(owner))
                .andExpect(status().isNotFound()).andExpect(jsonPath("$.code").value("PRACTICE_NOT_FOUND"));
        mvc.perform(get("/api/proposals/" + otherProposal + "/attempts/" + otherAttempt + "/practices/"
                        + practiceId + "/audio").cookie(owner))
                .andExpect(status().isNotFound()).andExpect(jsonPath("$.code").value("PRACTICE_NOT_FOUND"));
    }

    @Test
    void 완료_세_번이면_새로_못_만들고_먼저_만든_네_번째도_분석하지_않고_실패는_세지_않음() throws Exception {
        long first = uploadedPractice("M1");
        long second = uploadedPractice("M1");
        long third = uploadedPractice("M1");
        long fourth = uploadedPractice("M1"); // 아직 완료가 없을 때 만들어 둠
        when(engineClient.requestPractice(anyString(), any()))
                .thenReturn(EnginePracticeOutcome.failed(EnginePracticeOutcome.AUDIO_REJECTED))
                .thenReturn(EnginePracticeOutcome.done(RESULT));

        analyze(first).andExpect(status().isOk()).andExpect(jsonPath("$.status").value("FAILED"))
                .andExpect(jsonPath("$.failReason").value("AUDIO_REJECTED"))
                .andExpect(jsonPath("$.completedCount").value(0)); // 실패는 0회 차감
        analyze(second).andExpect(jsonPath("$.status").value("DONE"));
        analyze(third).andExpect(jsonPath("$.status").value("DONE"));
        analyze(fourth).andExpect(jsonPath("$.status").value("DONE")).andExpect(jsonPath("$.completedCount").value(3));
        long fifth = uploadedPractice("M1"); // 완료 2건일 때가 아니라 3건 → 만들기는 막힘
        assertThat(fifth).isZero();

        create("M1", "audio/webm", AUDIO.length).andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("PRACTICE_LIMIT"));
        analyze(first).andExpect(status().isOk()).andExpect(jsonPath("$.status").value("FAILED")); // 끝난 것은 그대로
        create("M2", "audio/webm", AUDIO.length).andExpect(status().isCreated()); // 다른 메시지는 따로 셈
        assertThat(jdbcTemplate.queryForObject(
                "select count(*) from practice where attempt_id = ? and message_id = 'M1' and status = 'DONE'",
                Long.class, attemptId)).isEqualTo(3);
    }

    @Test
    void 안_올리거나_실패한_것까지_한_문장에_열_번_만들면_더_못_만듦() throws Exception { // 업로드 주소를 끝없이 받지 않게 (W9 F9)
        for (int i = 0; i < 10; i++) {
            create("M1", "audio/webm", AUDIO.length).andExpect(status().isCreated());
        }

        create("M1", "audio/webm", AUDIO.length).andExpect(status().isConflict()) // 이 회차에선 시간이 지나도 안 풀림 → 409 (#359 리뷰)
                .andExpect(jsonPath("$.code").value("PRACTICE_TRY_LIMIT"));
        create("M2", "audio/webm", AUDIO.length).andExpect(status().isCreated()); // 다른 메시지는 따로 셈
        assertThat(jdbcTemplate.queryForObject(
                "select count(*) from practice where attempt_id = ? and message_id = 'M1'", Long.class, attemptId))
                .isEqualTo(10);
    }

    @Test
    void 만든_뒤_다른_연습이_세_번을_채우면_분석은_PRACTICE_LIMIT() throws Exception {
        long late = uploadedPractice("M1");
        for (int i = 0; i < 3; i++) {
            analyze(uploadedPractice("M1")).andExpect(jsonPath("$.status").value("DONE"));
        }

        analyze(late).andExpect(status().isConflict()).andExpect(jsonPath("$.code").value("PRACTICE_LIMIT"));
        assertThat(stateOf(late)).isEqualTo("UPLOADING");
    }

    @Test
    void 엔진이_바쁘면_503과_Retry_After이고_같은_녹음으로_다시_하면_됨() throws Exception {
        long practiceId = uploadedPractice("M1");
        when(engineClient.requestPractice(anyString(), any()))
                .thenThrow(new BusinessException(ErrorCode.ENGINE_BUSY))
                .thenReturn(EnginePracticeOutcome.done(RESULT));

        analyze(practiceId).andExpect(status().isServiceUnavailable())
                .andExpect(header().string("Retry-After", "30"))
                .andExpect(jsonPath("$.code").value("ENGINE_BUSY"));
        assertThat(stateOf(practiceId)).isEqualTo("UPLOADING");

        analyze(practiceId).andExpect(status().isOk()).andExpect(jsonPath("$.status").value("DONE"));
    }

    @Test
    void 시간_초과면_202이고_임대가_끝나면_같은_멱등_키로_다시_접수() throws Exception {
        long practiceId = uploadedPractice("M1");
        when(engineClient.requestPractice(anyString(), any()))
                .thenThrow(new BusinessException(ErrorCode.ENGINE_TIMEOUT))
                .thenReturn(EnginePracticeOutcome.done(RESULT));

        analyze(practiceId).andExpect(status().isAccepted()).andExpect(jsonPath("$.status").value("ANALYZING"));
        analyze(practiceId).andExpect(status().isAccepted()); // 임대 안이면 엔진을 다시 부르지 않음
        verify(engineClient, times(1)).requestPractice(anyString(), any());

        expireLease(practiceId); // 서버 재시작·응답 유실 뒤 180초가 지남
        mvc.perform(get(practicesPath() + "?messageId=M1").cookie(owner))
                .andExpect(jsonPath("$[0].status").value("UPLOADING"));
        analyze(practiceId).andExpect(status().isOk()).andExpect(jsonPath("$.status").value("DONE"));

        ArgumentCaptor<EnginePracticeRequest> sent = ArgumentCaptor.forClass(EnginePracticeRequest.class);
        verify(engineClient, times(2)).requestPractice(anyString(), sent.capture());
        assertThat(sent.getAllValues()).extracting(EnginePracticeRequest::idempotencyKey)
                .containsOnly("practice-" + practiceId);
    }

    @Test
    void 임대가_끝난_뒤_다시_접수했으면_이전_호출의_늦은_응답은_버림() throws Exception {
        long practiceId = uploadedPractice("M1");
        PracticeClaim old = practiceService.freezeAndClaim(proposalId, attemptId, practiceId);
        expireLease(practiceId);
        PracticeClaim current = practiceService.freezeAndClaim(proposalId, attemptId, practiceId);
        assertThat(current.started()).isTrue();

        practiceStore.complete(practiceId, old.token(), RESULT, LocalDateTime.now()); // 늦게 온 이전 응답
        assertThat(stateOf(practiceId)).isEqualTo("ANALYZING");
        practiceStore.release(practiceId, old.token()); // 이전 호출이 되돌리려 해도 안 됨
        assertThat(stateOf(practiceId)).isEqualTo("ANALYZING");

        practiceStore.complete(practiceId, current.token(), RESULT, LocalDateTime.now());
        assertThat(stateOf(practiceId)).isEqualTo("DONE");
    }

    @Test
    void 같은_사람의_다른_부분_연습이_분석_중이면_ANALYSIS_QUEUE_FULL() throws Exception {
        long running = uploadedPractice("M1");
        long next = uploadedPractice("M2");
        assertThat(practiceService.freezeAndClaim(proposalId, attemptId, running).started()).isTrue();

        analyze(next).andExpect(status().isTooManyRequests()).andExpect(jsonPath("$.code").value("ANALYSIS_QUEUE_FULL"));
        assertThat(stateOf(next)).isEqualTo("UPLOADING");

        expireLease(running); // 임대가 끝나면 자리가 빔
        analyze(next).andExpect(status().isOk()).andExpect(jsonPath("$.status").value("DONE"));
    }

    @Test
    void 업로드_주소는_올리는_중일_때만_다시_줌() throws Exception {
        long practiceId = uploadedPractice("M1");
        mvc.perform(post(practicesPath() + "/" + practiceId + "/upload-url").cookie(owner))
                .andExpect(status().isOk()).andExpect(jsonPath("$.uploadUrl").isNotEmpty());

        analyze(practiceId).andExpect(jsonPath("$.status").value("DONE"));
        mvc.perform(post(practicesPath() + "/" + practiceId + "/upload-url").cookie(owner))
                .andExpect(status().isConflict()).andExpect(jsonPath("$.code").value("ATTEMPT_INVALID_STATUS"));
    }

    @Test
    void 시간_초과로_임대가_끝난_접수에는_업로드_주소를_다시_주지_않음() throws Exception { // #350 인서 님
        long practiceId = uploadedPractice("M1");
        when(engineClient.requestPractice(anyString(), any())).thenThrow(new BusinessException(ErrorCode.ENGINE_TIMEOUT));
        analyze(practiceId).andExpect(status().isAccepted());
        expireLease(practiceId); // 화면에는 UPLOADING으로 보이지만 엔진은 이미 이 녹음을 받았을 수 있음

        mvc.perform(post(practicesPath() + "/" + practiceId + "/upload-url").cookie(owner))
                .andExpect(status().isConflict()).andExpect(jsonPath("$.code").value("ATTEMPT_INVALID_STATUS"));
    }

    @Test
    void 분석에_보낸_녹음은_고정돼서_처음_주소로_덮어써도_엔진과_다시_듣기가_같은_녹음() throws Exception { // #350 지원 님
        long practiceId = uploadedPractice("M1");
        analyze(practiceId).andExpect(jsonPath("$.status").value("DONE"));
        String analyzedKey = jdbcTemplate.queryForObject("select analyzed_key from practice where id = ?", String.class,
                practiceId);
        assertThat(analyzedKey).startsWith("practices/" + attemptId + "/" + practiceId + "-").endsWith(".webm");

        // 처음 받은 PUT 주소가 아직 유효해서 다른 녹음으로 덮어씀
        objectStorage.put("practices/" + attemptId + "/" + practiceId + ".webm", new byte[]{9, 9}, "audio/webm");

        assertThat(objectStorage.get(analyzedKey)).isEqualTo(AUDIO);
        ArgumentCaptor<EnginePracticeRequest> sent = ArgumentCaptor.forClass(EnginePracticeRequest.class);
        verify(engineClient).requestPractice(anyString(), sent.capture());
        String playback = JsonPath.read(mvc.perform(get(practicesPath() + "/" + practiceId + "/audio").cookie(owner))
                .andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString(), "$.url");
        for (String url : List.of(sent.getValue().audioUrl(), playback)) {
            byte[] audio = mvc.perform(get(URI.create(url)).cookie(owner))
                    .andExpect(status().isOk())
                    .andReturn().getResponse().getContentAsByteArray();
            assertThat(audio).isEqualTo(AUDIO);
        }
    }

    @Test
    void 제안을_지우면_연습_줄과_녹음_파일이_지워짐() throws Exception {
        long done = uploadedPractice("M1");
        analyze(done).andExpect(jsonPath("$.status").value("DONE"));
        long uploading = uploadedPractice("M2");

        mvc.perform(delete("/api/proposals/" + proposalId).cookie(owner)).andExpect(status().isNoContent());

        assertThat(jdbcTemplate.queryForObject("select count(*) from practice where attempt_id = ?", Long.class,
                attemptId)).isZero();
        assertThat(objectStorage.findSize("practices/" + attemptId + "/" + done + ".webm")).isEmpty();
        assertThat(objectStorage.latestModified("practices/" + attemptId + "/")).isEmpty(); // 고정한 복사본까지
        assertThat(objectStorage.findSize("practices/" + attemptId + "/" + uploading + ".webm")).isEmpty();
        // 올리는 중이던 녹음은 주소가 끝난 뒤 한 번 더 지움 (늦게 도착하는 녹음)
        assertThat(jdbcTemplate.queryForList("select target from proposal_cleanup_task where proposal_id = ?",
                String.class, proposalId)).containsExactlyInAnyOrder("practices/" + attemptId + "/", "proposals/staging/" + proposalId + "/");
    }

    // 만들고 녹음을 올린 연습 id. 만들기가 막히면 0
    private long uploadedPractice(String messageId) throws Exception {
        MvcResult result = create(messageId, "audio/webm", AUDIO.length).andReturn();
        if (result.getResponse().getStatus() != 201) {
            return 0;
        }
        long practiceId = practiceId(result.getResponse().getContentAsString());
        upload(practiceId, "webm");
        return practiceId;
    }

    private void upload(long practiceId, String extension) {
        objectStorage.put("practices/" + attemptId + "/" + practiceId + "." + extension, AUDIO, "audio/webm");
    }

    private org.springframework.test.web.servlet.ResultActions create(String messageId, String contentType, long size)
            throws Exception {
        return mvc.perform(post(practicesPath()).cookie(owner).contentType(MediaType.APPLICATION_JSON)
                .content(body(messageId, "기준은 95% 이상입니다", contentType, size)));
    }

    private org.springframework.test.web.servlet.ResultActions analyze(long practiceId) throws Exception {
        return mvc.perform(post(practicesPath() + "/" + practiceId + "/analyze").cookie(owner));
    }

    private String stateOf(long practiceId) {
        return jdbcTemplate.queryForObject("select case when status = 'ANALYZING' and lease_until <= now()"
                + " then 'UPLOADING' else status end from practice where id = ?", String.class, practiceId);
    }

    private void expireLease(long practiceId) {
        jdbcTemplate.update("update practice set lease_until = ? where id = ?",
                LocalDateTime.now().minusSeconds(1), practiceId);
    }

    private String practicesPath() {
        return "/api/proposals/" + proposalId + "/attempts/" + attemptId + "/practices";
    }

    private static String body(String messageId, String line, String contentType, long size) {
        return "{\"messageId\":\"" + messageId + "\",\"line\":\"" + line + "\",\"contentType\":\"" + contentType
                + "\",\"sizeBytes\":" + size + "}";
    }

    private static long practiceId(String json) {
        return ((Number) JsonPath.read(json, "$.practiceId")).longValue();
    }

    private long doneAttempt(long proposal) {
        Proposal entity = proposalRepository.findById(proposal).orElseThrow();
        return attemptRepository.save(Attempt.imported(entity, 1, "r-int-" + UUID.randomUUID(), "0.8", 80.0, 300.0,
                LocalDateTime.now(), REPORT)).getId();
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
            return Files.createTempDirectory("practice-test");
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }
}
