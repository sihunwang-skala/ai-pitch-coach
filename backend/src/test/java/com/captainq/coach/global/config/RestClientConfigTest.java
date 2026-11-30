package com.captainq.coach.global.config;

import com.captainq.coach.engine.EngineProperties;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.web.client.RestClient;

import java.net.InetSocketAddress;
import java.util.concurrent.atomic.AtomicReference;

import static org.assertj.core.api.Assertions.assertThat;

// 엔진 공유 토큰(X-Engine-Token)이 설정에 있을 때만 엔진 호출에 붙는지 (고도화 25번)
// 가짜 응답 서버(MockRestServiceServer)는 RestClientConfig가 requestFactory를 바꾸면 빠지므로, 진짜 작은 HTTP 서버로 헤더를 받아 본다
class RestClientConfigTest {

    private HttpServer server;
    private final AtomicReference<String> receivedToken = new AtomicReference<>();

    @BeforeEach
    void startServer() throws Exception {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/reports", exchange -> {
            receivedToken.set(exchange.getRequestHeaders().getFirst("X-Engine-Token"));
            byte[] body = "[]".getBytes();
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, body.length);
            exchange.getResponseBody().write(body);
            exchange.close();
        });
        server.start();
    }

    @AfterEach
    void stopServer() {
        server.stop(0);
    }

    private RestClient client(String token) {
        String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
        return new RestClientConfig().engineRestClient(RestClient.builder(),
                new EngineProperties(baseUrl, "", "", token));
    }

    @Test
    void 토큰이_있으면_모든_엔진_호출에_헤더로_붙는다() {
        client("s3cret").get().uri("/api/reports").retrieve().toBodilessEntity();

        assertThat(receivedToken.get()).isEqualTo("s3cret");
    }

    // #107에서 엔진 클라이언트가 둘(보통 30초·느린 2분)로 나뉨 → 토큰이 공통 메서드(buildEngineRestClient)에 있어야
    // 메시지 자동 추출(느린 클라이언트)도 토큰을 붙인다. 빠지면 토큰을 켠 배포에서 자동 추출만 401 (#113 리뷰, 승민)
    @Test
    void 느린_엔진_클라이언트에도_토큰이_붙는다() {
        String baseUrl = "http://127.0.0.1:" + server.getAddress().getPort();
        RestClient slow = new RestClientConfig().engineSlowRestClient(RestClient.builder(),
                new EngineProperties(baseUrl, "", "", "s3cret"));

        slow.get().uri("/api/reports").retrieve().toBodilessEntity();

        assertThat(receivedToken.get()).isEqualTo("s3cret");
    }

    @Test
    void 토큰이_비어_있으면_헤더를_붙이지_않는다() {
        client("").get().uri("/api/reports").retrieve().toBodilessEntity();

        assertThat(receivedToken.get()).isNull();
    }
}
