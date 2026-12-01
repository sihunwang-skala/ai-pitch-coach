package com.captainq.coach.live;

import com.captainq.coach.live.QaTalkClient.QaResult;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.web.client.RestClient;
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
        server.createContext("/api/talk/abc123/ticket", exchange ->
                reply(exchange, 200, "{\"ticket\": \"t-1\", \"expires_in\": 120}"));
        server.createContext("/api/talk/lost/ticket", exchange ->
                reply(exchange, 409, "{\"ok\": false, \"code\": \"unknown_talk\"}"));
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
        assertThat(client.start("abc123", "RFP", "제안서", List.of("메시지"), 1)).isEqualTo(QaResult.OK);

        assertThat(requests).hasSize(1);
        assertThat(requests.getFirst()).startsWith("/api/talk/start secret-token-1234 ")
                .contains("\"proposal_text\":\"제안서\"").contains("\"messages\":[\"메시지\"]")
                .doesNotContain("llm").doesNotContain("helper");
    }

    @Test
    void 제안서_글이_없으면_보내지_않음() { // Q&A 필수 칸
        assertThat(client.start("abc123", "RFP", " ", List.of(), 1)).isEqualTo(QaResult.NO_PROPOSAL);
        assertThat(requests).isEmpty();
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
    void 주소가_없으면_보내지_않음() {
        QaTalkClient disabled = new QaTalkClient(RestClient.builder(), new QaTalkProperties("", "", "", ""), JSON);

        assertThat(disabled.isEnabled()).isFalse();
        assertThat(disabled.sendChunk("abc123", "글", 0, 1, 1)).isEqualTo(QaResult.DISABLED);
    }

    private void reply(HttpExchange exchange, int status, String body) throws IOException {
        String request = new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
        requests.add(exchange.getRequestURI().getPath() + " " + exchange.getRequestHeaders().getFirst("X-QA-Token") + " " + request);
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().add("Content-Type", "application/json");
        exchange.sendResponseHeaders(status, bytes.length);
        exchange.getResponseBody().write(bytes);
        exchange.close();
    }
}
