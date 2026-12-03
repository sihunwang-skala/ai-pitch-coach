package com.captainq.coach.live;

import com.captainq.coach.live.QaTalkClient.QaResult;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.web.client.RestClient;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicInteger;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Q&A 서버와 실제 HTTP로 주고받기 (가짜 서버: JDK HttpServer, 의존성 추가 없음, #157 인서 님).
 * unknown_talk를 읽어야 발표를 다시 만들 수 있어서, 오류 본문의 code를 제대로 읽는지와 토큰 헤더·다시 보내기를 봄
 */
class QaTalkClientTest {

    private static final JsonMapper JSON = JsonMapper.builder().build();

    private HttpServer server;
    private final List<String> requests = new CopyOnWriteArrayList<>(); // "경로 토큰 본문"
    private final List<String> methods = new CopyOnWriteArrayList<>();
    private final AtomicInteger chunkCalls = new AtomicInteger();
    private QaTalkClient client;

    @BeforeEach
    void startServer() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/talk/start", exchange -> reply(exchange, 200, "{\"ok\": true}"));
        server.createContext("/api/talk/chunk", exchange -> {
            if (chunkCalls.incrementAndGet() == 1) { // 처음 한 번은 서버 오류 → 같은 내용으로 다시
                reply(exchange, 503, "{\"ok\": false, \"code\": \"busy\"}");
            } else {
                reply(exchange, 200, "{\"ok\": true}");
            }
        });
        server.createContext("/api/talk/end", exchange ->
                reply(exchange, 409, "{\"ok\": false, \"code\": \"unknown_talk\", \"error\": \"시작되지 않은 발표예요\"}"));
        server.createContext("/api/talk/delivery", exchange ->
                reply(exchange, 200, "{\"ok\": true, \"received\": 1, \"ignored\": 0}"));
        server.createContext("/api/talk/abc123/ticket", exchange ->
                reply(exchange, 200, "{\"ticket\": \"t-1\", \"expires_in\": 120}"));
        server.createContext("/api/talk/lost/ticket", exchange ->
                reply(exchange, 409, "{\"ok\": false, \"code\": \"unknown_talk\"}"));
        server.createContext("/api/talk/abc123/report", exchange ->
                reply(exchange, 200, "{\"ok\": true, \"practice\": 2, \"status\": \"grading\"}"));
        server.createContext("/api/talk/none/report", exchange ->
                reply(exchange, 404, "{\"ok\": false, \"code\": \"no_report\"}"));
        server.createContext("/api/talk/lost/report", exchange ->
                reply(exchange, 409, "{\"ok\": false, \"code\": \"unknown_talk\"}"));
        server.createContext("/api/talk/abc123/next_round", exchange ->
                reply(exchange, 200, "{\"ok\": true, \"coming_back\": {\"next\": []}, \"review_state\": {\"practice\": 2}}"));
        server.createContext("/api/talk/abc123", exchange -> reply(exchange, 200, "{\"ok\": true, \"talk_id\": \"abc123\"}"));
        server.createContext("/api/talk/gone", exchange ->
                reply(exchange, 409, "{\"ok\": false, \"code\": \"unknown_talk\", \"error\": \"없는 발표예요\"}"));
        server.start();
        String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
        client = new QaTalkClient(RestClient.builder(), new QaTalkProperties(baseUrl, "secret-token-1234", "", ""), JSON);
    }

    @AfterEach
    void stopServer() {
        server.stop(0);
    }

    @Test
    void 시작은_토큰_헤더와_함께_보내고_비어_있는_llm_helper는_안_보냄() {
        assertThat(client.start(42L, "abc123", "RFP", "제안서", List.of("메시지"), null, 1)).isEqualTo(QaResult.OK);

        assertThat(requests).hasSize(1);
        assertThat(requests.getFirst()).startsWith("/api/talk/start secret-token-1234 ")
                .contains("\"account_id\":\"42\"").contains("\"proposal_text\":\"제안서\"").contains("\"messages\":[\"메시지\"]")
                .doesNotContain("llm").doesNotContain("helper");
    }

    @Test
    void 제안서_글이_없어도_빈_글로_시작을_보냄() { // Q&A가 RFP·발표 전사로 질문을 만듦 (#272)
        assertThat(client.start(42L, "abc123", "RFP", null, List.of(), null, 1)).isEqualTo(QaResult.OK);

        assertThat(requests).hasSize(1);
        assertThat(requests.getFirst()).contains("\"proposal_text\":\"\"");
    }

    @Test
    void 서버_오류면_같은_내용으로_다시_보냄() {
        assertThat(client.sendChunk("abc123", "글", 0, 12.5, 2)).isEqualTo(QaResult.OK);

        assertThat(requests).hasSize(2);
        assertThat(requests.get(0)).isEqualTo(requests.get(1));
    }

    @Test
    void 오류_본문의_unknown_talk를_읽음() { // 이걸 못 읽으면 Q&A가 다시 켜졌을 때 발표를 다시 만들지 못함
        assertThat(client.sendEnd("abc123", "전체", 0, 0, 3)).isEqualTo(QaResult.UNKNOWN_TALK);
        assertThat(requests).hasSize(1); // 4xx는 다시 보내도 같아서 한 번만
    }

    @Test
    void 접속권을_받고_발표를_모르면_UNKNOWN_TALK() {
        QaTalkClient.QaTicket ticket = client.requestTicket("abc123");
        assertThat(ticket.result()).isEqualTo(QaResult.OK);
        assertThat(ticket.ticket()).isEqualTo("t-1");
        assertThat(ticket.expiresIn()).isEqualTo(120);

        assertThat(client.requestTicket("lost").result()).isEqualTo(QaResult.UNKNOWN_TALK);
    }

    @Test
    void 시작할_때_다시_출제_기록이_있으면_그대로_넘김() { // 안 넘기면 새 발표에서 틀렸던 질문이 다시 안 나옴 (#188)
        assertThat(client.start(42L, "abc123", "RFP", "제안서", List.of(), JSON.readTree("{\"practice\": 3, \"items\": {}}"), 1))
                .isEqualTo(QaResult.OK);

        assertThat(requests.getFirst()).contains("\"review_state\":{\"practice\":3,\"items\":{}}");
    }

    @Test
    void 리포트는_본문을_그대로_받고_끝난_연습이_없거나_발표를_모르면_따로_알림() {
        QaTalkClient.QaReply grading = client.fetchReport("abc123");
        assertThat(grading.result()).isEqualTo(QaResult.OK);
        assertThat(grading.body().path("status").asString()).isEqualTo("grading");

        assertThat(client.fetchReport("abc123", 2).result()).isEqualTo(QaResult.OK);
        assertThat(requests.get(1)).startsWith("/api/talk/abc123/report?practice=2 ");
        assertThat(client.fetchReport("none").result()).isEqualTo(QaResult.NO_REPORT);
        assertThat(client.fetchReport("lost").result()).isEqualTo(QaResult.UNKNOWN_TALK);
    }

    @Test
    void 다음_연습_질문은_add_remove로_보내고_기록을_받음() {
        QaTalkClient.QaReply reply = client.nextRound("abc123", List.of("보안 인증은요?"), List.of());

        assertThat(reply.result()).isEqualTo(QaResult.OK);
        assertThat(reply.body().path("review_state").path("practice").asInt()).isEqualTo(2);
        assertThat(requests.getFirst()).startsWith("/api/talk/abc123/next_round secret-token-1234 ")
                .contains("\"add\":[\"보안 인증은요?\"]").contains("\"remove\":[]");
    }

    @Test
    void 발표_미흡_지적은_findings로_그대로_보내고_한도를_넘으면_앞에서부터_자름() throws Exception { // 넘기면 Q&A가 422 (#300)
        assertThat(client.sendDelivery("abc123",
                JSON.readTree("[{\"code\": \"SLOW_SPEECH\", \"quote\": \"기본 단계에 35퍼센트\"}]"), 1))
                .isEqualTo(QaResult.OK);
        assertThat(requests.getFirst()).startsWith("/api/talk/delivery secret-token-1234 ")
                .contains("\"talk_id\":\"abc123\"")
                .contains("\"findings\":[{\"code\":\"SLOW_SPEECH\",\"quote\":\"기본 단계에 35퍼센트\"}]");

        StringBuilder many = new StringBuilder("[");
        for (int i = 0; i < QaTalkClient.MAX_FINDINGS + 3; i++) {
            many.append(i == 0 ? "" : ",").append("{\"n\": ").append(i).append('}');
        }
        client.sendDelivery("abc123", JSON.readTree(many.append(']').toString()), 1);
        String body = requests.get(1).substring(requests.get(1).indexOf('{'));
        JsonNode sent = JSON.readTree(body).path("findings");
        assertThat(sent).hasSize(QaTalkClient.MAX_FINDINGS);
        assertThat(sent.get(0).path("n").asInt()).isZero();
    }

    @Test
    void 주소가_없으면_보내지_않음() {
        QaTalkClient disabled = new QaTalkClient(RestClient.builder(), new QaTalkProperties("", "", "", ""), JSON);

        assertThat(disabled.isEnabled()).isFalse();
        assertThat(disabled.sendChunk("abc123", "글", 0, 1, 1)).isEqualTo(QaResult.DISABLED);
    }

    @Test
    void 발표_지우기는_DELETE로_보내고_이미_없는_발표도_OK() { // 제안 삭제 때 Q&A 메모리에 남은 발표 글을 치움
        assertThat(client.deleteTalk("abc123")).isEqualTo(QaResult.OK);
        assertThat(client.deleteTalk("gone")).isEqualTo(QaResult.OK); // 지웠거나 Q&A가 다시 켜짐

        assertThat(methods).containsExactly("DELETE", "DELETE");
        assertThat(requests.getFirst()).startsWith("/api/talk/abc123 secret-token-1234 ");
    }

    private void reply(HttpExchange exchange, int status, String body) throws IOException {
        String request = new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
        methods.add(exchange.getRequestMethod());
        requests.add(exchange.getRequestURI() + " " + exchange.getRequestHeaders().getFirst("X-QA-Token") + " " + request);
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().add("Content-Type", "application/json");
        exchange.sendResponseHeaders(status, bytes.length);
        exchange.getResponseBody().write(bytes);
        exchange.close();
    }
}
