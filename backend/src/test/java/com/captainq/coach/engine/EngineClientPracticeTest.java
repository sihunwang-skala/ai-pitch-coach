package com.captainq.coach.engine;

import com.captainq.coach.engine.dto.EnginePracticeOutcome;
import com.captainq.coach.engine.dto.EnginePracticeRequest;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;

import java.net.ConnectException;
import java.net.http.HttpTimeoutException;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.content;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

// 부분 연습 엔진 호출 (POST /api/reports/{sid}/practice, W3 C6). 확정 실패·바쁨·미확정을 나눔
class EngineClientPracticeTest {

    private static final String URL = "http://engine/api/reports/r1/practice";
    private static final EnginePracticeRequest REQUEST =
            new EnginePracticeRequest("https://s3/get", "M1", "기준은 95% 이상입니다", "12", "practice-12");

    private final RestClient.Builder builder = RestClient.builder().baseUrl("http://engine");
    private final MockRestServiceServer server = MockRestServiceServer.bindTo(builder).build();
    private final RestClient restClient = builder.build();
    private final EngineClient engineClient = new EngineClient(restClient, restClient);

    @Test
    void 요청은_snake_case로_보내고_결과를_받음() {
        server.expect(requestTo(URL)).andExpect(method(HttpMethod.POST))
                .andExpect(content().json("""
                        {"audio_url": "https://s3/get", "message_id": "M1", "line": "기준은 95% 이상입니다",
                         "practice_id": "12", "idempotency_key": "practice-12"}"""))
                .andRespond(withSuccess("""
                        {"said_text": "기준은 95% 달성입니다", "duration_sec": 4.2,
                         "content": {"ok": false, "missing": [], "changed": ["95% 이상"]},
                         "line_check": {"ok": true, "missing": [], "changed": []},
                         "pause_comparison": {"status": "COMPARABLE", "original_sec": 0.2, "current_sec": 0.8, "delta_sec": 0.6},
                         "pauses": [{"after_text": "기준은", "sec": 0.8}], "rate_sps": 5.1, "gesture": "NOT_MEASURED",
                         "original": null}""", MediaType.APPLICATION_JSON));

        EnginePracticeOutcome outcome = engineClient.requestPractice("r1", REQUEST);

        assertThat(outcome.isDone()).isTrue();
        assertThat(outcome.result().saidText()).isEqualTo("기준은 95% 달성입니다");
        assertThat(outcome.result().content().ok()).isFalse();
        assertThat(outcome.result().content().changed()).containsExactly("95% 이상");
        assertThat(outcome.result().pauseComparison().deltaSec()).isEqualTo(0.6);
        assertThat(outcome.result().pauses().getFirst().afterText()).isEqualTo("기준은");
        assertThat(outcome.result().original()).isNull();
    }

    @Test
    void 엔진_400은_확정_실패_AUDIO_REJECTED() { // 60초 초과·음원 오류 → 같은 녹음으로 다시 해도 같음
        server.expect(requestTo(URL)).andRespond(withStatus(HttpStatus.BAD_REQUEST));

        EnginePracticeOutcome outcome = engineClient.requestPractice("r1", REQUEST);

        assertThat(outcome.isDone()).isFalse();
        assertThat(outcome.failReason()).isEqualTo(EnginePracticeOutcome.AUDIO_REJECTED);
    }

    @Test
    void 엔진_404는_확정_실패_SOURCE_NOT_FOUND() { // 리포트·메시지 없음
        server.expect(requestTo(URL)).andRespond(withStatus(HttpStatus.NOT_FOUND));

        assertThat(engineClient.requestPractice("r1", REQUEST).failReason())
                .isEqualTo(EnginePracticeOutcome.SOURCE_NOT_FOUND);
    }

    @Test
    void 엔진_503은_ENGINE_BUSY() { // 엔진 분석 잠금이 바쁨 → 같은 녹음으로 다시
        server.expect(requestTo(URL)).andRespond(withStatus(HttpStatus.SERVICE_UNAVAILABLE).header("Retry-After", "30"));

        assertThatThrownBy(() -> engineClient.requestPractice("r1", REQUEST))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_BUSY);
    }

    @Test
    void 시간_초과는_ENGINE_TIMEOUT() { // 엔진은 계속 만들 수 있어 결과 미확정
        server.expect(requestTo(URL)).andRespond(request -> {
            throw new HttpTimeoutException("request timed out");
        });

        assertThatThrownBy(() -> engineClient.requestPractice("r1", REQUEST))
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_TIMEOUT);
    }

    @Test
    void 연결_실패와_다른_5xx는_ENGINE_UNAVAILABLE() {
        server.expect(requestTo(URL)).andRespond(request -> {
            throw new ConnectException("refused");
        });
        assertThatThrownBy(() -> engineClient.requestPractice("r1", REQUEST))
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);

        server.reset();
        server.expect(requestTo(URL)).andRespond(withStatus(HttpStatus.INTERNAL_SERVER_ERROR));
        assertThatThrownBy(() -> engineClient.requestPractice("r1", REQUEST))
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
    }
}
