package com.captainq.coach.engine;

import com.captainq.coach.document.DocumentFile;
import com.captainq.coach.engine.dto.EngineCoachingPlanRequest;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.keymessage.KeyMessageSource;
import org.assertj.core.api.ThrowableAssert;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.client.ClientHttpRequest;
import org.springframework.mock.http.client.MockClientHttpRequest;
import org.springframework.mock.http.client.MockClientHttpResponse;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;
import tools.jackson.databind.json.JsonMapper;

import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.net.http.HttpConnectTimeoutException;
import java.net.http.HttpTimeoutException;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.tuple;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.content;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withServerError;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

// 엔진 응답 → 우리 에러 코드로 바꾸는 규칙 (실제 엔진 대신 가짜 응답 서버 MockRestServiceServer)
class EngineClientTest {

    private static final JsonMapper JSON = JsonMapper.builder().build();

    private final RestClient.Builder builder = RestClient.builder().baseUrl("http://engine");
    private final MockRestServiceServer server = MockRestServiceServer.bindTo(builder).build();
    // 보통 호출과 오래 걸리는 호출 모두 같은 가짜 서버로 (제한 시간만 다른 두 빈을 시험에서는 하나로)
    private final RestClient restClient = builder.build();
    private final EngineClient engineClient = new EngineClient(restClient, restClient);

    private final DocumentFile rfp = new DocumentFile("제안요청서.pdf", 1, tempFile("RFP 원본"));

    // 저장소에서 받아 둔 임시 파일처럼 (엔진에는 이 파일에서 읽어 보냄). 시험이 끝나면 지워짐
    private static Path tempFile(String content) {
        try {
            Path path = Files.createTempFile("engine-client-test-", ".tmp");
            path.toFile().deleteOnExit();
            return Files.writeString(path, content);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    @Test
    void pagedReportListPreservesDatesAndPropagatesCursor() {
        String cursor = "a".repeat(64);
        String next = "b".repeat(64);
        server.expect(requestTo("http://engine/api/projects/p1/reports?limit=2&cursor=" + cursor))
                .andRespond(withSuccess("""
                        [{"id":"r1","status":"DONE","title":"발표","created":"2026-12-04T11:00:00+09:00"}]
                        """, MediaType.APPLICATION_JSON).header(EngineClient.NEXT_REPORT_CURSOR_HEADER, next));

        EngineClient.ReportPage result = engineClient.fetchReports("p1", 2, cursor);

        assertThat(result.rows()).hasSize(1);
        assertThat(result.rows().getFirst().createdAtInSeoul())
                .isEqualTo(java.time.LocalDateTime.of(2026, 12, 4, 11, 0));
        assertThat(result.nextCursor()).isEqualTo(next);
        server.verify();
    }

    @Test
    void readsUtf8ReportAndPreservesNotFound() {
        server.expect(requestTo("http://engine/api/projects/p1/reports/r1"))
                .andRespond(withSuccess("{\"title\":\"리포트\"}", MediaType.APPLICATION_JSON));
        server.expect(requestTo("http://engine/api/reports/missing"))
                .andRespond(withStatus(HttpStatus.NOT_FOUND));

        assertThat(engineClient.fetchProjectReport("p1", "r1")).isEqualTo("{\"title\":\"리포트\"}");
        assertThatThrownBy(() -> engineClient.fetchReport("missing"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_REPORT_NOT_FOUND);
        server.verify();
    }

    @Test
    void rejectsReportOverTheLimitBeforeReadingWhenLengthIsKnown() {
        server.expect(requestTo("http://engine/api/reports/large")).andRespond(request -> {
            InputStream body = new InputStream() {
                @Override
                public int read() {
                    throw new AssertionError("Oversized response body should not be read");
                }
            };
            MockClientHttpResponse response = new MockClientHttpResponse(body, HttpStatus.OK);
            response.getHeaders().setContentLength(EngineClient.MAX_REPORT_BYTES + 1L);
            return response;
        });

        assertThatThrownBy(() -> engineClient.fetchReport("large"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_REPORT_TOO_LARGE);
        server.verify();
    }

    @Test
    void rejectsLargeStreamWithoutReadingPastTheLimit() {
        server.expect(requestTo("http://engine/api/reports/large")).andRespond(request ->
                new MockClientHttpResponse(new InputStream() {
                    private int readBytes;

                    @Override
                    public int read() {
                        if (++readBytes > EngineClient.MAX_REPORT_BYTES + 1) {
                            throw new AssertionError("Read past the report limit");
                        }
                        return 0;
                    }
                }, HttpStatus.OK));

        assertThatThrownBy(() -> engineClient.fetchReport("large"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_REPORT_TOO_LARGE);
        server.verify();
    }

    @Test
    void 글_뽑기는_응답_2분짜리_연결로_보냄() { // 300MB 문서는 30초를 넘길 수 있어서 (#311 승민 님)
        RestClient.Builder normalBuilder = RestClient.builder().baseUrl("http://engine");
        MockRestServiceServer normal = MockRestServiceServer.bindTo(normalBuilder).build();
        RestClient.Builder slowBuilder = RestClient.builder().baseUrl("http://engine");
        MockRestServiceServer slow = MockRestServiceServer.bindTo(slowBuilder).build();
        slow.expect(requestTo("http://engine/api/extract"))
                .andRespond(withSuccess("{\"text\": \"본문\"}", MediaType.APPLICATION_JSON));

        assertThat(new EngineClient(normalBuilder.build(), slowBuilder.build()).extractText(rfp)).isEqualTo("본문");
        slow.verify();
        normal.verify(); // 보통 연결로는 아무것도 안 보냄
    }

    @Test
    void 글_뽑기는_임시_파일_내용을_확장자만_살린_이름으로_보냄() {
        server.expect(requestTo("http://engine/api/extract"))
                .andExpect(request -> assertThat(((MockClientHttpRequest) request).getBodyAsString())
                        .contains("filename=\"document.pdf\"").contains("RFP 원본"))
                .andRespond(withSuccess("{\"text\": \"본문\"}", MediaType.APPLICATION_JSON));

        assertThat(engineClient.extractText(rfp)).isEqualTo("본문");
        server.verify();
    }

    @Test
    void 글_뽑기_성공하면_text를_돌려줌() {
        server.expect(requestTo("http://engine/api/extract")).andExpect(method(HttpMethod.POST))
                .andRespond(withSuccess("{\"text\": \"평가항목 | 배점\", \"pages\": 3, \"chars\": 9}",
                        MediaType.APPLICATION_JSON));

        assertThat(engineClient.extractText(rfp)).isEqualTo("평가항목 | 배점");
    }

    @Test
    void 글_뽑기_엔진_400이면_사용자_파일_문제라_DOCUMENT_TEXT_UNREADABLE() { // 스캔 PDF·깨진 파일·hwp
        server.expect(requestTo("http://engine/api/extract"))
                .andRespond(withStatus(HttpStatus.BAD_REQUEST).contentType(MediaType.APPLICATION_JSON)
                        .body("{\"detail\": \"PDF에서 글자를 찾지 못함\"}"));

        assertThatThrownBy(() -> engineClient.extractText(rfp))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_TEXT_UNREADABLE);
    }

    @Test
    void 글_뽑기_엔진_500이면_ENGINE_UNAVAILABLE() { // 다음 분석 때 다시 시도할 실패
        server.expect(requestTo("http://engine/api/extract")).andRespond(withServerError());

        assertThatThrownBy(() -> engineClient.extractText(rfp))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
    }

    @Test
    void 글_뽑기_접수가_바쁘면_같은_문서를_한번_다시_보낸다() {
        String url = "http://engine/api/extract";
        server.expect(requestTo(url)).andRespond(withStatus(HttpStatus.SERVICE_UNAVAILABLE)
                .header(HttpHeaders.RETRY_AFTER, "0"));
        server.expect(requestTo(url)).andExpect(request -> assertThat(((MockClientHttpRequest) request)
                .getBodyAsString()).contains("RFP 원본"))
                .andRespond(withSuccess("{\"text\":\"본문\"}", MediaType.APPLICATION_JSON));

        assertThat(engineClient.extractText(rfp)).isEqualTo("본문");
        server.verify();
    }

    @Test
    void 본문_추출_시간초과는_즉시_반복하지_않고_다시_시도할_수_있게_돌려준다() {
        server.expect(requestTo("http://engine/api/extract")).andRespond(withStatus(HttpStatus.GATEWAY_TIMEOUT));
        assertThatThrownBy(() -> engineClient.extractText(rfp)).isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_TIMEOUT);
        server.verify();
    }

    @Test
    void 두번째_접수도_바쁘면_중단한다() {
        String url = "http://engine/api/projects/p1/slides?replace_script=true";
        server.expect(org.springframework.test.web.client.ExpectedCount.twice(), requestTo(url))
                .andExpect(request -> assertThat(((MockClientHttpRequest) request).getBodyAsString())
                        .contains("발표 자료 원본"))
                .andRespond(withStatus(HttpStatus.SERVICE_UNAVAILABLE).header(HttpHeaders.RETRY_AFTER, "0"));

        assertThatThrownBy(() -> engineClient.uploadSlides("p1", slides))
                .isInstanceOf(BusinessException.class).extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_PROCESSING_BUSY);
        server.verify();
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "6", "invalid"})
    void 워커_503에_짧은_재시도_안내가_없으면_재전송하지_않는다(String delay) {
        var response = withStatus(HttpStatus.SERVICE_UNAVAILABLE);
        if (!delay.isEmpty()) {
            response.header(HttpHeaders.RETRY_AFTER, delay);
        }
        server.expect(requestTo("http://engine/api/extract")).andRespond(response);

        assertThatThrownBy(() -> engineClient.extractText(rfp))
                .isInstanceOf(BusinessException.class).extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
        server.verify();
    }

    // ── 발표 자료 올리기 (#100: 망가진 파일·글꼴이 깨진 PDF는 엔진 400) ──

    private final DocumentFile slides = new DocumentFile("발표자료.pdf", 2, tempFile("발표 자료 원본"));

    @Test
    void 발표_자료는_임시_파일_내용을_확장자만_살린_이름으로_보냄() {
        server.expect(requestTo("http://engine/api/projects/p1/slides?replace_script=true"))
                .andExpect(request -> assertThat(((MockClientHttpRequest) request).getBodyAsString())
                        .contains("filename=\"slides.pdf\"").contains("발표 자료 원본"))
                .andRespond(withSuccess());

        engineClient.uploadSlides("p1", slides);
        server.verify();
    }

    @Test
    void 발표_자료_엔진_400이면_사용자_파일_문제라_DOCUMENT_TEXT_UNREADABLE() { // 망가진 파일·글꼴이 깨진 PDF
        server.expect(requestTo("http://engine/api/projects/p1/slides?replace_script=true"))
                .andExpect(method(HttpMethod.POST))
                .andRespond(withStatus(HttpStatus.BAD_REQUEST).contentType(MediaType.APPLICATION_JSON)
                        .body("{\"detail\": \"PDF 글자가 엉뚱한 한글로 깨져서 나옴\"}"));

        assertThatThrownBy(() -> engineClient.uploadSlides("p1", slides))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_TEXT_UNREADABLE);
    }

    @Test
    void 발표_자료_엔진_500이면_ENGINE_UNAVAILABLE() { // 다음 분석 때 다시 시도할 실패
        server.expect(requestTo("http://engine/api/projects/p1/slides?replace_script=true"))
                .andRespond(withServerError());

        assertThatThrownBy(() -> engineClient.uploadSlides("p1", slides))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
    }

    @Test
    void 발표_자료_비우기는_슬라이드_글_제목_대본_세_칸을_빈_글로_보냄() {
        server.expect(requestTo("http://engine/api/projects/p1")).andExpect(method(HttpMethod.PUT))
                .andExpect(request -> assertThat(bodyOf(request)) // 이 세 칸만, 모두 빈 글
                        .isEqualTo(Map.of("slides_text", "", "slide_titles", "", "script_text", "")))
                .andRespond(withSuccess());

        engineClient.clearSlides("p1");
        server.verify();
    }

    @Test
    void 엔진의_재추출_요청은_명시적으로_true일_때만_켜짐() {
        String uri = "http://engine/api/projects/p1";
        for (String json : List.of("{\"id\":\"p1\",\"slides_text\":\"옛 글\"}",
                "{\"slides_reextract_required\":false}", "{\"slides_reextract_required\":true}")) {
            server.expect(requestTo(uri)).andExpect(method(HttpMethod.PUT))
                    .andRespond(withSuccess(json, MediaType.APPLICATION_JSON));
        }
        server.expect(requestTo(uri)).andRespond(withStatus(HttpStatus.NOT_FOUND));
        assertThat(engineClient.updateProject("p1", "발표", 5)).isEqualTo(EngineClient.ProjectSync.LINKED);
        assertThat(engineClient.updateProject("p1", "발표", 5)).isEqualTo(EngineClient.ProjectSync.LINKED);
        assertThat(engineClient.updateProject("p1", "발표", 5)).isEqualTo(EngineClient.ProjectSync.NEEDS_SLIDE_REEXTRACTION);
        assertThat(engineClient.updateProject("p1", "발표", 5)).isEqualTo(EngineClient.ProjectSync.MISSING);
        server.verify();
    }

    @Test
    void 같은_자료의_재추출은_조건부_요청으로_보내고_이미_처리된_204를_받음() {
        server.expect(requestTo("http://engine/api/projects/p1/slides?refresh_only=true"))
                .andExpect(method(HttpMethod.POST))
                .andRespond(withStatus(HttpStatus.NO_CONTENT));
        engineClient.reextractSlides("p1", slides);
        server.verify();
    }

    // 가짜 서버가 받은 요청 본문(JSON)을 Map으로. 키 순서와 상관없이 비교하려고
    private static Map<?, ?> bodyOf(ClientHttpRequest request) throws IOException {
        return JSON.readValue(((MockClientHttpRequest) request).getBodyAsString(), Map.class);
    }

    // ── 스크립트 ──

    @Test
    void 스크립트는_script_text_칸만_보냄() { // 다른 칸(발표 자료 글 등)은 그대로 두게
        server.expect(requestTo("http://engine/api/projects/p1")).andExpect(method(HttpMethod.PUT))
                .andExpect(request -> assertThat(bodyOf(request))
                        .isEqualTo(Map.of("script_text", "[슬라이드 1]\n안녕하십니까.")))
                .andRespond(withSuccess());

        engineClient.updateProjectScript("p1", "[슬라이드 1]\n안녕하십니까.");
        server.verify();
    }

    @Test
    void 스크립트_넣기_엔진_500이면_ENGINE_UNAVAILABLE() {
        server.expect(requestTo("http://engine/api/projects/p1")).andRespond(withServerError());

        assertThatThrownBy(() -> engineClient.updateProjectScript("p1", "[슬라이드 1]\n안녕하십니까."))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
    }

    // ── 꼭 전달할 메시지 ──

    @Test
    void 메시지는_순서대로_글_출처_근거를_보내고_근거가_없으면_빈_글() {
        KeyMessage typed = KeyMessage.added(null, 0, "보안 인증 확보", KeyMessageSource.USER, null, null);
        KeyMessage auto = KeyMessage.added(null, 1, "6개월 안에 전환", KeyMessageSource.AUTO, "3장 일정표", 3);
        server.expect(requestTo("http://engine/api/projects/p1")).andExpect(method(HttpMethod.PUT))
                .andExpect(request -> assertThat(bodyOf(request)).isEqualTo(Map.of("messages", List.of(
                        Map.of("text", "보안 인증 확보", "source", "직접 입력", "why", ""),
                        Map.of("text", "6개월 안에 전환", "source", "자동 추출", "why", "3장 일정표")))))
                .andRespond(withSuccess());

        engineClient.updateProjectMessages("p1", List.of(typed, auto));
        server.verify();
    }

    @Test
    void 메시지_자동_추출은_저장하지_말라고_보내고_후보를_돌려주며_빈_글은_뺌() { // save=false: 엔진 기본값과 상관없이
        server.expect(requestTo("http://engine/api/projects/p1/messages/auto?save=false")).andExpect(method(HttpMethod.POST))
                .andRespond(withSuccess("""
                        {"messages": [
                          {"text": " 6개월 안에 전환 ", "why": "일정 슬라이드의 핵심", "slide": 3, "quote": "…", "source": "자동 추출"},
                          {"text": "  ", "why": "빈 글"}
                        ], "dropped": [], "model": "x"}
                        """, MediaType.APPLICATION_JSON));

        assertThat(engineClient.suggestMessages("p1"))
                .extracting("text", "why", "slide")
                .containsExactly(tuple("6개월 안에 전환", "일정 슬라이드의 핵심", 3));
    }

    @Test
    void 메시지_자동_추출_엔진_400이면_발표_자료부터_올리라는_KEY_MESSAGE_NEEDS_SLIDES() { // 발표 자료·스크립트가 없음
        server.expect(requestTo("http://engine/api/projects/p1/messages/auto?save=false"))
                .andRespond(withStatus(HttpStatus.BAD_REQUEST).contentType(MediaType.APPLICATION_JSON)
                        .body("{\"detail\": \"발표 자료나 스크립트를 먼저 넣으세요\"}"));

        assertThatThrownBy(() -> engineClient.suggestMessages("p1"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.KEY_MESSAGE_NEEDS_SLIDES);
    }

    @Test
    void 메시지_자동_추출_자료가_너무_길면_줄이라는_KEY_MESSAGE_SOURCE_TOO_LONG() { // 엔진 413 (#126) — 다시 보내도 같음
        server.expect(requestTo("http://engine/api/projects/p1/messages/auto?save=false"))
                .andRespond(withStatus(HttpStatus.CONTENT_TOO_LARGE).contentType(MediaType.APPLICATION_JSON)
                        .body("{\"detail\": \"모델 입력 한도\"}"));

        assertThatThrownBy(() -> engineClient.suggestMessages("p1"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.KEY_MESSAGE_SOURCE_TOO_LONG);
    }

    @Test
    void 메시지_자동_추출_시간_초과면_503과_나눠_ENGINE_TIMEOUT() { // 엔진은 계속 뽑고 있음 → 하루 한도에서 돌려주지 않으려고 (#139)
        server.expect(requestTo("http://engine/api/projects/p1/messages/auto?save=false")).andRespond(request -> {
            throw new HttpTimeoutException("request timed out");
        });

        assertThatThrownBy(() -> engineClient.suggestMessages("p1"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_TIMEOUT);
    }

    @Test
    void 메시지_자동_추출_엔진이_분석_중이라_503이면_ENGINE_BUSY() { // 엔진 #129: 분석 중이면 기다리지 않고 바로 503
        server.expect(requestTo("http://engine/api/projects/p1/messages/auto?save=false"))
                .andRespond(withStatus(HttpStatus.SERVICE_UNAVAILABLE).header("Retry-After", "30")
                        .contentType(MediaType.APPLICATION_JSON).body("{\"detail\": \"엔진이 리허설 분석 중\"}"));

        assertThatThrownBy(() -> engineClient.suggestMessages("p1"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_BUSY);
    }

    @Test
    void 메시지_자동_추출_연결_시간_초과면_바쁨이_아니라_ENGINE_UNAVAILABLE() { // 엔진에 아예 못 닿음 (HttpTimeoutException의 하위 타입)
        server.expect(requestTo("http://engine/api/projects/p1/messages/auto?save=false")).andRespond(request -> {
            throw new HttpConnectTimeoutException("connect timed out");
        });

        assertThatThrownBy(() -> engineClient.suggestMessages("p1"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
    }

    @Test
    void 메시지_자동_추출_엔진_500이면_ENGINE_UNAVAILABLE() { // AI 오류
        server.expect(requestTo("http://engine/api/projects/p1/messages/auto?save=false")).andRespond(withServerError());

        assertThatThrownBy(() -> engineClient.suggestMessages("p1"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
    }

    // ── AI 코치 (#125) ──

    @Test
    void AI_코치_답을_화면_이름으로_바꿔_돌려줌() {
        server.expect(requestTo("http://engine/api/reports/r1/ask")).andExpect(method(HttpMethod.POST))
                .andExpect(content().string("{\"question\":\"어디부터 고칠까요?\"}"))
                .andRespond(withSuccess("""
                        {"answerable": true, "answer": "7장부터 천천히 말해 보세요.",
                         "refs": [{"quote": "구축 기간은 6개월입니다", "t": 418.2, "slide": 7, "slide_in_answer": true}],
                         "dropped_refs": 0, "unverified_numbers": ["30%"], "unverified_quotes": [], "model": "x"}
                        """, MediaType.APPLICATION_JSON));

        var answer = engineClient.askCoach("r1", "어디부터 고칠까요?");

        assertThat(answer.answerable()).isTrue();
        assertThat(answer.refs()).extracting("quote", "t", "slide", "slideInAnswer")
                .containsExactly(tuple("구축 기간은 6개월입니다", 418.2, 7, true));
        assertThat(answer.unverifiedNumbers()).containsExactly("30%");
    }

    @Test
    void AI_코치_엔진_413이면_질문을_줄이라는_COACH_INPUT_TOO_LONG() {
        server.expect(requestTo("http://engine/api/reports/r1/ask"))
                .andRespond(withStatus(HttpStatus.CONTENT_TOO_LARGE));

        assertThatThrownBy(() -> engineClient.askCoach("r1", "질문"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.COACH_INPUT_TOO_LONG);
    }

    @Test
    void AI_코치_시간_초과면_ENGINE_TIMEOUT() { // 엔진은 답을 끝까지 만들고 있음 → 하루 한도에서 돌려주지 않게 (#139)
        server.expect(requestTo("http://engine/api/reports/r1/ask")).andRespond(request -> {
            throw new HttpTimeoutException("request timed out");
        });

        assertThatThrownBy(() -> engineClient.askCoach("r1", "질문"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_TIMEOUT);
    }

    @Test
    void AI_코치_엔진_토큰이_꺼져_403이거나_LLM_실패_503이면_COACH_UNAVAILABLE() {
        server.expect(requestTo("http://engine/api/reports/r1/ask")).andRespond(withStatus(HttpStatus.FORBIDDEN));
        server.expect(requestTo("http://engine/api/reports/r1/ask")).andRespond(withStatus(HttpStatus.SERVICE_UNAVAILABLE));

        assertThatThrownBy(() -> engineClient.askCoach("r1", "질문"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.COACH_UNAVAILABLE);
        assertThatThrownBy(() -> engineClient.askCoach("r1", "질문"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.COACH_UNAVAILABLE);
    }

    @Test
    void AI_코치_엔진에_리포트가_없으면_ENGINE_REPORT_NOT_FOUND() {
        server.expect(requestTo("http://engine/api/reports/r1/ask")).andRespond(withStatus(HttpStatus.NOT_FOUND));

        assertThatThrownBy(() -> engineClient.askCoach("r1", "질문"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_REPORT_NOT_FOUND);
    }

    @Test
    void 리허설_전_코치는_발표_건_주소로_묻고_자료_근거와_추천_문장을_받음() { // 엔진 #189
        server.expect(requestTo("http://engine/api/projects/p1/ask")).andExpect(method(HttpMethod.POST))
                .andExpect(content().json("{\"question\": \"3장에 뭘 더 말할까요?\"}"))
                .andRespond(withSuccess("""
                        {"answerable": true, "answer": "보안 인증을 말해 보세요",
                         "refs": [{"quote": "ISMS-P 인증 보유", "source": "RFP", "page": 12, "t": null, "slide": null}],
                         "dropped_refs": 0, "unverified_numbers": [], "unverified_quotes": [],
                         "suggestion": {"slide": 3, "sentence": "저희는 ISMS-P 인증을 보유하고 있습니다.", "after": "보안을 중시합니다."},
                         "message_streaks": [], "materials_trimmed": false, "model": "x"}
                        """, MediaType.APPLICATION_JSON));

        var answer = engineClient.askProjectCoach("p1", "3장에 뭘 더 말할까요?");

        assertThat(answer.refs()).extracting("quote", "source", "page", "t", "slide")
                .containsExactly(tuple("ISMS-P 인증 보유", "RFP", 12, null, null));
        assertThat(answer.suggestion()).extracting("slide", "sentence", "after")
                .containsExactly(3, "저희는 ISMS-P 인증을 보유하고 있습니다.", "보안을 중시합니다.");
    }

    @Test
    void 리허설_전_코치가_404면_리포트_문구가_아니라_COACH_UNAVAILABLE() { // 발표 건 없음·엔진 #189 배포 전 (#192 인서 님 1)
        server.expect(requestTo("http://engine/api/projects/p1/ask")).andRespond(withStatus(HttpStatus.NOT_FOUND));

        assertThatThrownBy(() -> engineClient.askProjectCoach("p1", "질문"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.COACH_UNAVAILABLE);
    }

    @Test
    void 코치_첫_말은_리포트_회차가_있으면_sid로_그_회차까지_셈() {
        server.expect(requestTo("http://engine/api/projects/p1/coach_opener?sid=r2")).andExpect(method(HttpMethod.GET))
                .andRespond(withSuccess("""
                        {"text": "2회차까지 '보안 인증' 메시지를 한 번도 말하지 않았어요", "message_id": "M1",
                         "message_text": "보안 인증", "missed_in_a_row": 2, "judged": 2}
                        """, MediaType.APPLICATION_JSON));

        assertThat(engineClient.fetchCoachOpener("p1", "r2")).get()
                .extracting("text", "messageText", "missedInARow")
                .containsExactly("2회차까지 '보안 인증' 메시지를 한 번도 말하지 않았어요", "보안 인증", 2);
    }

    @Test
    void 코치_첫_말이_null이거나_엔진_오류면_빈_Optional() { // 첫 말은 없어도 되는 기능 → 화면 기본 인사
        server.expect(requestTo("http://engine/api/projects/p1/coach_opener"))
                .andRespond(withSuccess("null", MediaType.APPLICATION_JSON));
        server.expect(requestTo("http://engine/api/projects/p1/coach_opener?sid=r9"))
                .andRespond(withStatus(HttpStatus.NOT_FOUND));
        server.expect(requestTo("http://engine/api/projects/p1/coach_opener")).andRespond(withServerError());

        assertThat(engineClient.fetchCoachOpener("p1", null)).isEmpty();
        assertThat(engineClient.fetchCoachOpener("p1", "r9")).isEmpty();
        assertThat(engineClient.fetchCoachOpener("p1", null)).isEmpty();
    }

    // ── 실시간 받아쓰기 (Q&A 연동) ──

    @Test
    void 받아쓰기_세션_지우기는_200_deleted만_성공이고_404_5xx는_실패() { // 제안 삭제의 정리 작업이 false면 다시 시도
        server.expect(requestTo("http://engine/api/live/sessions/a0")).andExpect(method(HttpMethod.DELETE))
                .andRespond(withSuccess("{\"live_id\": \"a0\", \"deleted\": true}", MediaType.APPLICATION_JSON));
        server.expect(requestTo("http://engine/api/live/sessions/a1")).andExpect(method(HttpMethod.DELETE))
                .andRespond(withSuccess("{\"live_id\": \"a1\", \"deleted\": false}", MediaType.APPLICATION_JSON)); // 이미 없음
        server.expect(requestTo("http://engine/api/live/sessions/a2")).andRespond(withStatus(HttpStatus.NOT_FOUND)); // 옛 엔진
        server.expect(requestTo("http://engine/api/live/sessions/a3")).andRespond(withServerError());
        server.expect(requestTo("http://engine/api/live/sessions/a4"))
                .andRespond(withSuccess("{}", MediaType.APPLICATION_JSON)); // deleted가 없으면 지웠는지 모름

        assertThat(engineClient.deleteLiveSession("a0")).isTrue();
        assertThat(engineClient.deleteLiveSession("a1")).isTrue();
        assertThat(engineClient.deleteLiveSession("a2")).isFalse();
        assertThat(engineClient.deleteLiveSession("a3")).isFalse();
        assertThat(engineClient.deleteLiveSession("a4")).isFalse();
    }

    @Test
    void 받아쓰기_세션을_열면_live_id를_돌려줌() {
        server.expect(requestTo("http://engine/api/live/sessions?request_id=abc123def456")).andExpect(method(HttpMethod.POST))
                .andRespond(withSuccess("{\"live_id\": \"abc123def456\"}", MediaType.APPLICATION_JSON));

        assertThat(engineClient.openLiveSession("abc123def456")).isEqualTo("abc123def456");
    }

    @Test
    void 음성_조각을_offset_live_id와_함께_보내고_걸린_시간을_받음() {
        server.expect(requestTo("http://engine/api/live/transcribe?offset=17.500&live_id=abc"))
                .andExpect(method(HttpMethod.POST))
                .andExpect(content().contentType(MediaType.APPLICATION_OCTET_STREAM))
                .andRespond(withSuccess("{\"words\": [{\"start\": 18.1, \"end\": 18.6, \"word\": \"안녕\", \"prob\": 0.9}],"
                        + " \"ms\": 812}", MediaType.APPLICATION_JSON));

        var transcript = engineClient.transcribeLive("abc", 17.5, new byte[6400]);

        assertThat(transcript.words()).hasSize(1);
        assertThat(transcript.ms()).isEqualTo(812L);
    }

    @Test
    void 받아_적은_글을_since_final과_함께_꺼냄() {
        server.expect(requestTo("http://engine/api/live/sessions/abc/transcript?since=12.40&final=false"))
                .andExpect(method(HttpMethod.GET))
                .andRespond(withSuccess("{\"live_id\": \"abc\", \"final\": false, \"text\": \"오늘 시작합니다.\","
                        + " \"sentences\": [], \"next_since\": 25.1, \"received_until\": 30.0, \"confirmed_until\": 27.5,"
                        + " \"chunks\": 2, \"missing\": [[0.0, 0.8]], \"quiet\": [], \"last_chunk_ms\": 900}",
                        MediaType.APPLICATION_JSON));

        var text = engineClient.fetchLiveTranscript("abc", 12.4, false);

        assertThat(text.text()).isEqualTo("오늘 시작합니다.");
        assertThat(text.nextSince()).isEqualTo(25.1);
        assertThat(text.receivedUntil()).isEqualTo(30.0);
        assertThat(text.missing()).containsExactly(List.of(0.0, 0.8));
        assertThat(text.lastChunkMs()).isEqualTo(900L);
    }

    @Test
    void 엔진에_받아쓰기_세션이_없으면_LIVE_SESSION_NOT_FOUND() { // 2시간 안 쓰여 지워졌거나 엔진을 다시 켬
        server.expect(requestTo("http://engine/api/live/sessions/abc/transcript?since=0.00&final=true"))
                .andRespond(withStatus(HttpStatus.NOT_FOUND));

        assertThatThrownBy(() -> engineClient.fetchLiveTranscript("abc", 0, true))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.LIVE_SESSION_NOT_FOUND);
    }

    @Test
    void 문서_질문_재료는_qa_materials_칸만_꺼냄() {
        server.expect(requestTo("http://engine/api/projects/p1/qa_materials")).andExpect(method(HttpMethod.GET))
                .andRespond(withSuccess("{\"stage\": \"document\", \"qa_materials\": [{\"key\": \"rfp-1\"}],"
                        + " \"qa_materials_info\": null, \"qa_cards\": []}", MediaType.APPLICATION_JSON));

        var materials = engineClient.fetchDocumentQaMaterials("p1");

        assertThat(materials.isArray()).isTrue();
        assertThat(materials.get(0).path("key").asString()).isEqualTo("rfp-1");
    }

    @Test
    void 음성_조각_모양이_틀려_엔진_400이면_LIVE_AUDIO_INVALID() {
        server.expect(requestTo("http://engine/api/live/transcribe?offset=0.000&live_id=abc"))
                .andRespond(withStatus(HttpStatus.BAD_REQUEST).contentType(MediaType.APPLICATION_JSON)
                        .body("{\"detail\": \"0.2~34초 PCM16 음성만 받음\"}"));

        assertThatThrownBy(() -> engineClient.transcribeLive("abc", 0, new byte[6400]))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.LIVE_AUDIO_INVALID);
    }

    @Test
    void 엔진_발표_건의_RFP_제안서_글을_꺼냄() { // Q&A 시작(/api/talk/start)에 넘김
        server.expect(requestTo("http://engine/api/projects/p1")).andExpect(method(HttpMethod.GET))
                .andRespond(withSuccess("{\"id\": \"p1\", \"title\": \"신사업\", \"rfp_text\": \"평가항목 | 배점\","
                        + " \"proposal_text\": null, \"messages\": []}", MediaType.APPLICATION_JSON));

        var texts = engineClient.fetchProjectTexts("p1");

        assertThat(texts.rfpText()).isEqualTo("평가항목 | 배점");
        assertThat(texts.proposalText()).isNull();
    }

    @Test
    void 엔진_발표_건의_메시지_ID와_글을_꺼냄() { // 엔진이 정한 고정 ID (W-E1) — 리포트·사전 코칭과 같은 ID
        server.expect(requestTo("http://engine/api/projects/p1")).andExpect(method(HttpMethod.GET))
                .andRespond(withSuccess("""
                        {"id": "p1", "messages": [
                          {"id": "M2", "text": "TCO 30% 절감", "source": "직접 입력", "why": ""},
                          {"id": "M4", "text": "무중단 전환", "source": "자동 추출", "why": "4장"},
                          {"id": null, "text": "ID 없는 옛 메시지"}
                        ]}
                        """, MediaType.APPLICATION_JSON));

        assertThat(engineClient.fetchProjectMessages("p1"))
                .extracting("id", "text")
                .containsExactly(tuple("M2", "TCO 30% 절감"), tuple("M4", "무중단 전환")); // ID 없는 줄은 뺌
    }

    // ── 사전 코칭 후보 (POST /api/projects/{pid}/coaching-plan/suggest, W3 C9 · 엔진 W-E8) ──

    @Test
    void 사전_코칭_후보는_메시지_장_판본_대본_장표_글을_보내고_후보와_인용을_받음() {
        server.expect(requestTo("http://engine/api/projects/p1/coaching-plan/suggest")).andExpect(method(HttpMethod.POST))
                .andExpect(content().json("""
                        {"message_id": "M4", "message_text": "무중단 전환", "slide_no": 7, "revision": "r1",
                         "script_text": "대본", "source_text": "장표"}
                        """))
                .andRespond(withSuccess("""
                        {"candidates": [{"kind": "PAUSE", "instruction": "한 박자 쉬기", "anchor_text": "저희는 무중단 전환"}],
                         "source_quote": "무중단 전환 절차 (제안서 4.2)", "script_quote": "저희는 무중단 전환 절차를 적용해"}
                        """, MediaType.APPLICATION_JSON));

        var suggestion = engineClient.suggestCoachingPlan("p1",
                new EngineCoachingPlanRequest("M4", "무중단 전환", 7, "r1", "대본", "장표"))
                .orElseThrow();

        assertThat(suggestion.candidates()).extracting("kind", "instruction", "anchorText")
                .containsExactly(tuple("PAUSE", "한 박자 쉬기", "저희는 무중단 전환"));
        assertThat(suggestion.sourceQuote()).isEqualTo("무중단 전환 절차 (제안서 4.2)");
        assertThat(suggestion.scriptQuote()).isEqualTo("저희는 무중단 전환 절차를 적용해");
    }

    @Test
    void 사전_코칭_후보_주소가_엔진에_아직_없으면_비어_있음() { // 엔진 W-E8 전 — 화면은 후보 없이
        server.expect(requestTo("http://engine/api/projects/p1/coaching-plan/suggest"))
                .andRespond(withStatus(HttpStatus.NOT_FOUND));

        assertThat(engineClient.suggestCoachingPlan("p1",
                new EngineCoachingPlanRequest("M4", "글", 7, "r1", "대본", null))).isEmpty();
    }

    @Test
    void 사전_코칭_후보_엔진_503이면_ENGINE_BUSY_그_밖의_실패는_ENGINE_UNAVAILABLE() {
        server.expect(requestTo("http://engine/api/projects/p1/coaching-plan/suggest"))
                .andRespond(withStatus(HttpStatus.SERVICE_UNAVAILABLE));
        server.expect(requestTo("http://engine/api/projects/p1/coaching-plan/suggest"))
                .andRespond(withServerError());
        var request = new EngineCoachingPlanRequest("M4", "글", 7, "r1", "대본", null);

        assertThatThrownBy(() -> engineClient.suggestCoachingPlan("p1", request))
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_BUSY);
        assertThatThrownBy(() -> engineClient.suggestCoachingPlan("p1", request))
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
    }

    @Test
    void 엔진_발표_건에_메시지가_없으면_빈_목록() {
        server.expect(requestTo("http://engine/api/projects/p1"))
                .andRespond(withSuccess("{\"id\": \"p1\"}", MediaType.APPLICATION_JSON));

        assertThat(engineClient.fetchProjectMessages("p1")).isEmpty();
    }

    @Test
    void 엔진_발표_건_메시지를_못_꺼내면_ENGINE_UNAVAILABLE() {
        server.expect(requestTo("http://engine/api/projects/p1"))
                .andRespond(withStatus(HttpStatus.INTERNAL_SERVER_ERROR));

        assertThatThrownBy(() -> engineClient.fetchProjectMessages("p1"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
    }

    // ── AI로 고치기 (POST /api/projects/{id}/script/rewrite) ──

    @Test
    void AI로_고치기는_장_번호_글_mode를_보내고_고친_글과_숫자_확인을_받음() {
        server.expect(requestTo("http://engine/api/projects/p1/script/rewrite")).andExpect(method(HttpMethod.POST))
                .andExpect(content().json("{\"slide_no\": 3, \"text\": \"지금 글\", \"mode\": \"SHORTER\"}"))
                .andRespond(withSuccess("""
                        {"text": "고친 글", "unverified_numbers": ["삼백 통"], "missing_marks": ["[손바닥 펼침]"],
                         "shortened_ratio": 0.87, "retried": true, "materials_trimmed": false, "model": "x"}
                        """, MediaType.APPLICATION_JSON));

        var result = engineClient.rewriteScriptSlide("p1", 3, "지금 글", "SHORTER");

        assertThat(result.text()).isEqualTo("고친 글");
        assertThat(result.unverifiedNumbers()).containsExactly("삼백 통");
        assertThat(result.missingMarks()).containsExactly("[손바닥 펼침]");
        assertThat(result.shortenedRatio()).isEqualTo(0.87);
        assertThat(result.changedConditions()).isNull(); // 칸이 없는 옛 응답 (W-E2 전)
    }

    @Test
    void AI로_고치기_응답의_바뀐_조건을_읽음() { // W3 C7 changed_conditions
        server.expect(requestTo("http://engine/api/projects/p1/script/rewrite"))
                .andRespond(withSuccess("""
                        {"text": "고친 글", "unverified_numbers": [], "missing_marks": [], "shortened_ratio": null,
                         "changed_conditions": ["이상 → 미만"]}
                        """, MediaType.APPLICATION_JSON));

        assertThat(engineClient.rewriteScriptSlide("p1", 3, "글", "REWRITE").changedConditions())
                .containsExactly("이상 → 미만");
    }

    @Test
    void AI로_고치기_엔진_413이면_SCRIPT_REWRITE_TOO_LONG() {
        server.expect(requestTo("http://engine/api/projects/p1/script/rewrite"))
                .andRespond(withStatus(HttpStatus.CONTENT_TOO_LARGE));

        assertError(() -> engineClient.rewriteScriptSlide("p1", 3, "글", "REWRITE"), ErrorCode.SCRIPT_REWRITE_TOO_LONG);
    }

    @Test
    void AI로_고치기_시간_초과면_ENGINE_TIMEOUT() {
        server.expect(requestTo("http://engine/api/projects/p1/script/rewrite")).andRespond(request -> {
            throw new HttpTimeoutException("request timed out");
        });

        assertError(() -> engineClient.rewriteScriptSlide("p1", 3, "글", "REWRITE"), ErrorCode.ENGINE_TIMEOUT);
    }

    @Test
    void AI로_고치기_엔진_404_403_503_빈_글이면_SCRIPT_REWRITE_UNAVAILABLE() { // 404: 엔진 배포 전(주소 없음)도 여기
        String url = "http://engine/api/projects/p1/script/rewrite";
        server.expect(requestTo(url)).andRespond(withStatus(HttpStatus.NOT_FOUND));
        server.expect(requestTo(url)).andRespond(withStatus(HttpStatus.FORBIDDEN));
        server.expect(requestTo(url)).andRespond(withStatus(HttpStatus.SERVICE_UNAVAILABLE));
        server.expect(requestTo(url)).andRespond(withSuccess("{\"text\": \" \", \"unverified_numbers\": []}", MediaType.APPLICATION_JSON));

        for (int i = 0; i < 4; i++) {
            assertError(() -> engineClient.rewriteScriptSlide("p1", 3, "글", "REWRITE"), ErrorCode.SCRIPT_REWRITE_UNAVAILABLE);
        }
    }

    @Test
    void AI로_고치기_엔진_400이면_이유가_보이는_SCRIPT_REWRITE_REJECTED() {
        server.expect(requestTo("http://engine/api/projects/p1/script/rewrite"))
                .andRespond(withStatus(HttpStatus.BAD_REQUEST).contentType(MediaType.APPLICATION_JSON)
                        .body("{\"detail\": \"text는 5000자 이하의 글이어야 합니다\"}"));

        assertError(() -> engineClient.rewriteScriptSlide("p1", 3, "글", "REWRITE"), ErrorCode.SCRIPT_REWRITE_REJECTED);
    }

    private static void assertError(ThrowableAssert.ThrowingCallable call, ErrorCode expected) {
        assertThatThrownBy(call)
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(expected);
    }
}
