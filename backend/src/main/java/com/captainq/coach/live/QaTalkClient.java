package com.captainq.coach.live;

import lombok.extern.slf4j.Slf4j;
import org.springframework.http.MediaType;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.util.StringUtils;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import tools.jackson.databind.JsonNode;

import java.net.http.HttpClient;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 꼬리질문(Q&A) 서버로 발표 글을 넘김 (요청 형식: 12/1 시훈 님). 순서: /api/talk/start → /api/talk/chunk(seq 0부터) → /api/talk/end,
 * 질문 재료는 /api/qa_materials. talk_id = 엔진 받아쓰기 세션 번호(liveId) — 모두 같은 발표로 묶음.
 * 보내기가 실패해도 녹화·분석은 계속: 예외를 던지지 않고 false + 로그 (Q&A는 부가 기능). 글 내용은 로그에 안 남김 (보안 가이드 7절)
 */
@Slf4j
@Component
public class QaTalkClient {

    private static final Duration CONNECT_TIMEOUT = Duration.ofSeconds(3);
    // 발표 중에 조각마다 부름 → 오래 기다리면 다음 조각 받아쓰기가 밀림. Q&A가 질문을 만드는 동안 기다리지 않게 짧게
    private static final Duration READ_TIMEOUT = Duration.ofSeconds(10);

    private final RestClient restClient; // baseUrl이 비어 있으면 null (보내지 않음)
    private final QaTalkProperties properties;

    public QaTalkClient(RestClient.Builder builder, QaTalkProperties properties) {
        this.properties = properties;
        if (!StringUtils.hasText(properties.baseUrl())) {
            this.restClient = null;
            return;
        }
        HttpClient httpClient = HttpClient.newBuilder().connectTimeout(CONNECT_TIMEOUT).build();
        JdkClientHttpRequestFactory requestFactory = new JdkClientHttpRequestFactory(httpClient);
        requestFactory.setReadTimeout(READ_TIMEOUT);
        builder.baseUrl(properties.baseUrl()).requestFactory(requestFactory);
        if (StringUtils.hasText(properties.token())) {
            builder.defaultHeader(QaTalkProperties.TOKEN_HEADER, properties.token());
        }
        this.restClient = builder.build();
    }

    public boolean isEnabled() {
        return restClient != null;
    }

    // 발표 시작 (조각보다 먼저): RFP·제안서 글과 Q&A 쪽 설정. 성공하면 true
    public boolean start(String talkId, String rfpText, String proposalText) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("talk_id", talkId);
        body.put("rfp_text", rfpText);
        body.put("proposal_text", proposalText);
        body.put("llm", blankToNull(properties.llm()));
        body.put("helper", blankToNull(properties.helper()));
        return post("/api/talk/start", talkId, body);
    }

    // 녹화 중 새로 확정된 글. seq는 0부터 1씩, 다시 보낼 때는 같은 값 (Q&A 쪽 규칙). 성공하면 true
    public boolean sendChunk(String talkId, int seq, String text) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("talk_id", talkId);
        body.put("seq", seq);
        body.put("text", text);
        return post("/api/talk/chunk", talkId, body);
    }

    // 녹화가 끝나 받아쓰기까지 끝남: 최종 전사 전체 (영상 업로드·분석을 기다리지 않음)
    public boolean sendEnd(String talkId, String text) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("talk_id", talkId);
        body.put("text", text);
        return post("/api/talk/end", talkId, body);
    }

    // 질문 재료 (행 모양은 엔진 리포트 1.8 qa_materials[]와 같음). 발표 전 문서끼리(엔진 #150)와 분석 뒤 리포트 것 두 번 옴 — Q&A가 key로 합침
    public boolean sendQaMaterials(String talkId, JsonNode qaMaterials) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("talk_id", talkId);
        body.put("qa_materials", qaMaterials);
        return post("/api/qa_materials", talkId, body);
    }

    private boolean post(String path, String talkId, Map<String, Object> body) {
        if (restClient == null) {
            return false;
        }
        try {
            restClient.post().uri(path).contentType(MediaType.APPLICATION_JSON).body(body).retrieve().toBodilessEntity();
            return true;
        } catch (RestClientException e) {
            log.warn("Q&A 서버로 보내지 못함: path={} talkId={} error={}", path, talkId, e.getClass().getSimpleName());
            return false;
        }
    }

    private static String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value;
    }
}
