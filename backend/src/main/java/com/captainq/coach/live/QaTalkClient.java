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
 * 꼬리질문(Q&A) 서버로 발표 글을 넘김 (12/1 시훈 님). 받는 쪽: /api/talk/chunk · /api/talk/end · /api/qa_materials
 * talk_id = 엔진 받아쓰기 세션 번호(live_id) — 조각·최종 전사·질문 재료를 같은 발표로 묶음
 * 보내기가 실패해도 녹화·분석은 계속: 예외를 던지지 않고 로그만 (Q&A는 부가 기능). 글 내용은 로그에 안 남김 (보안 가이드 7절)
 * ※ 요청 칸 이름은 Q&A 쪽 API에 맞춰 확정 필요 (시훈 님 확인 중)
 */
@Slf4j
@Component
public class QaTalkClient {

    private static final Duration CONNECT_TIMEOUT = Duration.ofSeconds(3);
    // 발표 중에 조각마다 부름 → 오래 기다리면 다음 조각 받아쓰기가 밀림. Q&A가 질문을 만드는 동안 기다리지 않게 짧게
    private static final Duration READ_TIMEOUT = Duration.ofSeconds(10);

    private final RestClient restClient; // baseUrl이 비어 있으면 null (보내지 않음)

    public QaTalkClient(RestClient.Builder builder, QaTalkProperties properties) {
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

    // 녹화 중 새로 확정된 글 (since~until초 = 녹화 시작부터 이 글이 나온 구간)
    public void sendChunk(String talkId, String text, double since, Double until) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("talk_id", talkId);
        body.put("text", text);
        body.put("start", since);
        body.put("end", until);
        post("/api/talk/chunk", talkId, body);
    }

    /**
     * 녹화가 끝나 받아쓰기까지 끝남: 최종 전사 전체 (영상 업로드·분석을 기다리지 않음) + 받아쓰기 실패·누락 확인용 숫자
     * missing = 엔진이 받지 못한 구간, quiet = 받았는데 8초 넘게 단어가 없는 구간, receivedUntil = 받은 음성의 끝(초)
     */
    public void sendEnd(String talkId, String transcript, LiveStats stats) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("talk_id", talkId);
        body.put("transcript", transcript);
        body.put("chunks", stats.chunks());
        body.put("failed_chunks", stats.failedChunks());
        body.put("skipped_chunks", stats.skippedChunks());
        body.put("recorded_sec", stats.recordedSec());
        body.put("received_until", stats.receivedUntil());
        body.put("missing", stats.missing());
        body.put("quiet", stats.quiet());
        post("/api/talk/end", talkId, body);
    }

    /**
     * 질문 재료 (행 모양은 엔진 리포트 1.8 qa_materials[]와 같음). stage: "document" = 발표 전 문서끼리(엔진 #150),
     * "report" = 분석이 끝난 리포트의 것. 두 번 오면 Q&A가 key가 같은 행끼리 합침 (은주 님 안내)
     */
    public void sendQaMaterials(String talkId, String stage, JsonNode qaMaterials) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("talk_id", talkId);
        body.put("stage", stage);
        body.put("qa_materials", qaMaterials);
        post("/api/qa_materials", talkId, body);
    }

    // 최종 전사와 같이 보내는 숫자 (글 내용은 없음)
    public record LiveStats(int chunks, int failedChunks, int skippedChunks, Double recordedSec, Double receivedUntil,
                            java.util.List<java.util.List<Double>> missing, java.util.List<java.util.List<Double>> quiet) {
    }

    private void post(String path, String talkId, Map<String, Object> body) {
        if (restClient == null) {
            return;
        }
        try {
            restClient.post().uri(path).contentType(MediaType.APPLICATION_JSON).body(body).retrieve().toBodilessEntity();
        } catch (RestClientException e) {
            log.warn("Q&A 서버로 보내지 못함: path={} talkId={} error={}", path, talkId, e.getClass().getSimpleName());
        }
    }
}
