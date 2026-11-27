package com.captainq.coach.engine;

import com.captainq.coach.document.DocumentFile;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.client.ClientHttpRequest;
import org.springframework.mock.http.client.MockClientHttpRequest;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;
import tools.jackson.databind.json.JsonMapper;

import java.io.IOException;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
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

    // ── 발표 자료 올리기 (#100: 망가진 파일·글꼴이 깨진 PDF는 엔진 400) ──

    private final DocumentFile slides = new DocumentFile("발표자료.pdf", 2, new byte[]{1});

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

    // 가짜 서버가 받은 요청 본문(JSON)을 Map으로. 키 순서와 상관없이 비교하려고
    private static Map<?, ?> bodyOf(ClientHttpRequest request) throws IOException {
        return JSON.readValue(((MockClientHttpRequest) request).getBodyAsString(), Map.class);
    }
}
