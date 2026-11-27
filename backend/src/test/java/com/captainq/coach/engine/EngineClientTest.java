package com.captainq.coach.engine;

import com.captainq.coach.document.DocumentFile;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withServerError;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

// 엔진 응답 → 우리 에러 코드로 바꾸는 규칙 (실제 엔진 대신 가짜 응답 서버 MockRestServiceServer)
class EngineClientTest {

    private final RestClient.Builder builder = RestClient.builder().baseUrl("http://engine");
    private final MockRestServiceServer server = MockRestServiceServer.bindTo(builder).build();
    private final EngineClient engineClient = new EngineClient(builder.build());

    private final DocumentFile rfp = new DocumentFile("제안요청서.pdf", 1, new byte[]{1});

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
}
