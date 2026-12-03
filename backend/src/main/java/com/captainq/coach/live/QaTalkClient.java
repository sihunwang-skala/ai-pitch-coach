package com.captainq.coach.live;

import lombok.extern.slf4j.Slf4j;
import org.springframework.http.MediaType;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.util.StringUtils;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.net.http.HttpClient;
import java.time.Duration;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * 꼬리질문(Q&A) 서버로 발표 글을 넘김 (ai/qa-lab/docs/QA_SERVICE_API.md, 12/1 시훈 님).
 * 순서: /api/talk/start(반드시 먼저) → /api/talk/chunk(발표 중) → /api/talk/end(녹화 끝), 질문 재료 /api/qa_materials(시작 뒤 아무 때나),
 * 발표 미흡 지적 /api/talk/delivery(분석이 끝난 뒤).
 * talk_id = 엔진 받아쓰기 세션 번호(liveId). Q&A는 같은 요청을 다시 받으면 무시해서, 실패하면 같은 내용 그대로 다시 보냄.
 * 보내기가 실패해도 녹화·분석은 계속: 예외를 던지지 않고 결과만 돌려줌 (Q&A는 부가 기능). 글 내용은 로그에 안 남김 (보안 가이드 7절)
 */
@Slf4j
@Component
public class QaTalkClient {

    private static final Duration CONNECT_TIMEOUT = Duration.ofSeconds(3);
    // 발표 중에 조각마다 부름 → 오래 기다리면 다음 조각 받아쓰기가 밀림. Q&A는 접수만 하고 질문은 뒤에서 만들어서 짧게
    private static final Duration READ_TIMEOUT = Duration.ofSeconds(10);
    private static final long RETRY_WAIT_MS = 500;
    // Q&A 서버의 글 길이 한도 (QA_SERVICE_API.md, talks.py LIMITS). 넘으면 413이라 미리 자름
    static final int MAX_DOC_CHARS = 200_000;
    static final int MAX_MESSAGES = 20;
    static final int MAX_FINDINGS = 500; // 발표 미흡 지적 수 한도 (talks.py LIMITS rows)

    private final RestClient restClient; // baseUrl이 비어 있으면 null (보내지 않음)
    private final JsonMapper jsonMapper;
    private final String llm;    // 비어 있으면 안 보냄 → Q&A 기본값 (openai:gpt-6-luna)
    private final String helper; // 비어 있으면 안 보냄 → Q&A 기본값 (same)

    public QaTalkClient(RestClient.Builder builder, QaTalkProperties properties, JsonMapper jsonMapper) {
        this.jsonMapper = jsonMapper;
        this.llm = blankToNull(properties.llm());
        this.helper = blankToNull(properties.helper());
        if (!StringUtils.hasText(properties.baseUrl())) {
            this.restClient = null;
            return;
        }
        // HTTP/1.1 고정: Java HttpClient는 평문(http)에 HTTP/2 전환 요청을 붙이는데, Q&A 서버(uvicorn)가 그때 본문을 잃음 (시훈 님 안내)
        HttpClient httpClient = HttpClient.newBuilder()
                .version(HttpClient.Version.HTTP_1_1)
                .connectTimeout(CONNECT_TIMEOUT)
                .build();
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

    /**
     * 발표 시작 (조각보다 먼저). 제안서 글이 없으면 빈 글로 보냄 — Q&A가 RFP와 발표 전사로 질문을 만듦 (#272, proposal_missing).
     * 발표 자료 글을 제안서 자리에 넣지 않음: Q&A가 그 글을 제안서로 알고 "제안서에는 ~"처럼 물을 수 있어서.
     * 같은 자료로 다시 보내면 Q&A가 "이미 시작함"으로 받아 줘서, 실패하면 같은 내용으로 다시 보냄
     * reviewState: 지난 연습들의 다시 출제 기록 (Q&A가 리포트·next_round 때 준 것 그대로, #188). 없으면 안 보냄.
     * Q&A는 이 칸을 같은 자료 확인(docs hash)에 넣지 않아서 다시 보내도 "다른 자료"로 거절되지 않음
     */
    public QaResult start(long accountId, String talkId, String rfpText, String proposalText, List<String> messages, JsonNode reviewState,
                          int attempts) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("talk_id", talkId);
        body.put("account_id", Long.toString(accountId));
        body.put("rfp_text", cut(rfpText == null ? "" : rfpText));
        body.put("proposal_text", cut(proposalText == null ? "" : proposalText));
        if (llm != null) {
            body.put("llm", llm);
        }
        if (helper != null) {
            body.put("helper", helper);
        }
        body.put("messages", messages.stream().limit(MAX_MESSAGES).toList());
        if (reviewState != null) {
            body.put("review_state", reviewState);
        }
        return post("/api/talk/start", talkId, body, attempts);
    }

    // 녹화 중 새로 확정된 글. start~end = 녹화 시작부터 이 글이 나온 구간(초) — 같은 구간을 다시 보내면 Q&A가 무시
    public QaResult sendChunk(String talkId, String text, double start, double end, int attempts) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("talk_id", talkId);
        body.put("text", text);
        body.put("start", start);
        body.put("end", end);
        return post("/api/talk/chunk", talkId, body, attempts);
    }

    // 녹화 끝: 최종 전사 전체 (영상 업로드·분석을 기다리지 않음). 빠진 조각이 있으면 Q&A가 "발표에서 빠뜨렸다" 질문을 안 만듦
    public QaResult sendEnd(String talkId, String text, int failedChunks, int skippedChunks, int attempts) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("talk_id", talkId);
        body.put("text", text);
        body.put("failed_chunks", failedChunks);
        body.put("skipped_chunks", skippedChunks);
        return post("/api/talk/end", talkId, body, attempts);
    }

    // 질문 재료 (엔진 qa_materials[] 그대로). 발표 전 문서끼리(엔진 #150)와 분석 뒤 리포트 것 두 번 옴 — Q&A가 key로 합침
    public QaResult sendQaMaterials(String talkId, JsonNode qaMaterials, int attempts) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("talk_id", talkId);
        body.put("qa_materials", qaMaterials);
        return post("/api/qa_materials", talkId, body, attempts);
    }

    /**
     * 발표평가의 미흡한 순간 (POST /api/talk/delivery, #300 시훈 님). 엔진 리포트 findings[] 그대로 — 지적마다 그때 말하던 문장(quote)이
     * 붙어 옴(엔진 #309). Q&A가 말 관련 개선 지적만 골라 그 순간의 핵심을 묻는 질문·꼬리질문으로 만들고, 나머지(시선·몸짓 등)는 ignored로 셈.
     * 같은 지적은 Q&A가 걸러서 다시 보내도 됨. Q&A 한도(MAX_FINDINGS)를 넘으면 422라 앞에서부터 자름
     */
    public QaResult sendDelivery(String talkId, JsonNode findings, int attempts) {
        List<JsonNode> rows = new ArrayList<>();
        for (JsonNode finding : findings) {
            if (rows.size() >= MAX_FINDINGS) {
                break;
            }
            rows.add(finding);
        }
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("talk_id", talkId);
        body.put("findings", rows);
        return post("/api/talk/delivery", talkId, body, attempts);
    }

    /**
     * 화면이 음성 문답(wss …/qa/ws/voice)에 붙을 일회용 접속권 (12/1 지원 님). 서버 토큰(QA_TOKEN)은 화면에 주지 않고 이걸 줌.
     * Q&A가 발표를 모르면(409 unknown_talk) UNKNOWN_TALK → 부르는 쪽이 발표를 다시 만든 뒤 다시 부름
     */
    public QaTicket requestTicket(String talkId) {
        if (restClient == null) {
            return QaTicket.of(QaResult.DISABLED);
        }
        try {
            JsonNode response = restClient.post().uri("/api/talk/{talkId}/ticket", talkId)
                    .contentType(MediaType.APPLICATION_JSON).body(Map.of())
                    .retrieve().body(JsonNode.class);
            JsonNode ticket = response == null ? null : response.path("ticket");
            if (ticket == null || !ticket.isString() || ticket.asString().isBlank()) {
                log.warn("Q&A 접속권 응답에 ticket이 없음: talkId={}", talkId);
                return QaTicket.of(QaResult.FAILED);
            }
            JsonNode expiresIn = response.path("expires_in");
            return new QaTicket(QaResult.OK, ticket.asString(), expiresIn.isNumber() ? expiresIn.asInt() : null);
        } catch (HttpClientErrorException e) {
            String code = errorCode(e);
            log.warn("Q&A가 접속권을 거절함: talkId={} status={} code={}", talkId, e.getStatusCode().value(), code);
            return QaTicket.of("unknown_talk".equals(code) ? QaResult.UNKNOWN_TALK : QaResult.REJECTED);
        } catch (RestClientException e) {
            log.warn("Q&A 접속권을 받지 못함: talkId={} error={}", talkId, e.getClass().getSimpleName());
            return QaTicket.of(QaResult.FAILED);
        }
    }

    /**
     * 질의응답 연습의 리포트 (GET /api/talk/{talk_id}/report, 마지막 연습, #188). 본문은 그대로 돌려줌 (질문·답 글이라 로그에 안 남김).
     * 본문 status: ready(다 만듦, coming_back·review_state 같이 옴) · grading(채점 중, 1~2초 뒤 다시) · failed(못 만듦)
     * 404 no_report(끝난 연습 없음) → NO_REPORT · 409 unknown_talk(Q&A가 발표를 모름) → UNKNOWN_TALK
     */
    public QaReply fetchReport(String talkId) {
        return fetchReport(talkId, null);
    }

    public QaReply fetchReport(String talkId, Integer practice) {
        if (restClient == null) {
            return QaReply.of(QaResult.DISABLED);
        }
        try {
            JsonNode body = restClient.get().uri(builder -> builder.path("/api/talk/{talkId}/report")
                    .queryParamIfPresent("practice", Optional.ofNullable(practice)).build(talkId))
                    .retrieve().body(JsonNode.class);
            return body == null ? QaReply.of(QaResult.FAILED) : new QaReply(QaResult.OK, body);
        } catch (HttpClientErrorException e) {
            String code = errorCode(e);
            if ("no_report".equals(code)) {
                return QaReply.of(QaResult.NO_REPORT);
            }
            if ("unknown_talk".equals(code)) {
                return QaReply.of(QaResult.UNKNOWN_TALK);
            }
            log.warn("Q&A가 리포트 요청을 거절함: talkId={} status={} code={}", talkId, e.getStatusCode().value(), code);
            return QaReply.of(QaResult.REJECTED);
        } catch (RestClientException e) {
            log.warn("Q&A 리포트를 받지 못함: talkId={} error={}", talkId, e.getClass().getSimpleName());
            return QaReply.of(QaResult.FAILED);
        }
    }

    /**
     * 다음 연습에 질문 넣기·빼기 (POST /api/talk/{talk_id}/next_round, 리포트의 + 버튼, #188). 응답: coming_back, review_state.
     * 409 unknown_talk → UNKNOWN_TALK. 질문 글은 로그에 안 남김
     */
    public QaReply nextRound(String talkId, List<String> add, List<String> remove) {
        if (restClient == null) {
            return QaReply.of(QaResult.DISABLED);
        }
        try {
            JsonNode body = restClient.post().uri("/api/talk/{talkId}/next_round", talkId)
                    .contentType(MediaType.APPLICATION_JSON).body(Map.of("add", add, "remove", remove))
                    .retrieve().body(JsonNode.class);
            return body == null ? QaReply.of(QaResult.FAILED) : new QaReply(QaResult.OK, body);
        } catch (HttpClientErrorException e) {
            String code = errorCode(e);
            if ("unknown_talk".equals(code)) {
                return QaReply.of(QaResult.UNKNOWN_TALK);
            }
            log.warn("Q&A가 다음 연습 질문을 거절함: talkId={} status={} code={}", talkId, e.getStatusCode().value(), code);
            return QaReply.of(QaResult.REJECTED);
        } catch (RestClientException e) {
            log.warn("Q&A로 다음 연습 질문을 보내지 못함: talkId={} error={}", talkId, e.getClass().getSimpleName());
            return QaReply.of(QaResult.FAILED);
        }
    }

    /**
     * 발표 지우기 (DELETE /api/talk/{talk_id}) — 제안을 지울 때 Q&A 서버 메모리에 남은 발표 글·문답을 같이 치움 (커밋 뒤).
     * 409 unknown_talk(이미 없음: 지웠거나 Q&A가 다시 켜짐)는 지울 것이 없어 OK. 실패해도 예외 없이 로그만 (Q&A가 6시간 뒤 알아서 지움)
     */
    public QaResult deleteTalk(String talkId) {
        if (restClient == null) {
            return QaResult.DISABLED;
        }
        try {
            restClient.delete().uri("/api/talk/{talkId}", talkId).retrieve().toBodilessEntity();
            return QaResult.OK;
        } catch (HttpClientErrorException e) {
            String code = errorCode(e);
            if ("unknown_talk".equals(code)) {
                return QaResult.OK;
            }
            log.warn("Q&A가 발표 지우기를 거절함: talkId={} status={} code={}", talkId, e.getStatusCode().value(), code);
            return QaResult.REJECTED;
        } catch (RestClientException e) {
            log.warn("Q&A 발표를 지우지 못함: talkId={} error={}", talkId, e.getClass().getSimpleName());
            return QaResult.FAILED;
        }
    }

    // 본문이 있는 Q&A 응답. body는 OK일 때만
    public record QaReply(QaResult result, JsonNode body) {
        static QaReply of(QaResult result) {
            return new QaReply(result, null);
        }
    }

    // 접속권 결과. ticket은 화면에 그대로 넘김 (로그에 안 남김)
    public record QaTicket(QaResult result, String ticket, Integer expiresIn) {
        static QaTicket of(QaResult result) {
            return new QaTicket(result, null, null);
        }
    }

    // 연결 실패·5xx·429는 같은 내용으로 다시 (Q&A가 중복을 무시). 4xx는 다시 보내도 같아서 바로 돌려줌
    private QaResult post(String path, String talkId, Map<String, Object> body, int attempts) {
        if (restClient == null) {
            return QaResult.DISABLED;
        }
        for (int attempt = 1; ; attempt++) {
            try {
                restClient.post().uri(path).contentType(MediaType.APPLICATION_JSON).body(body).retrieve().toBodilessEntity();
                return QaResult.OK;
            } catch (HttpClientErrorException e) {
                if (e.getStatusCode().value() == 429 && "account_limit".equals(errorCode(e))) {
                    return QaResult.ACCOUNT_LIMIT;
                }
                if (e.getStatusCode().value() != 429) {
                    String code = errorCode(e);
                    if ("ended".equals(code)) {
                        // 이미 끝난 발표에 end를 또 보냄 — 접속권 줄 때마다 한 번 더 보내서(ensureEnded) 정상인 경우라 INFO
                        log.info("Q&A가 이미 끝난 발표라 넘김: path={} talkId={}", path, talkId);
                    } else {
                        log.warn("Q&A 서버가 거절함: path={} talkId={} status={} code={}", path, talkId,
                                e.getStatusCode().value(), code);
                    }
                    return "unknown_talk".equals(code) ? QaResult.UNKNOWN_TALK : QaResult.REJECTED;
                }
                if (attempt >= attempts) {
                    log.warn("Q&A 서버가 바쁨(429): path={} talkId={}", path, talkId);
                    return QaResult.FAILED;
                }
            } catch (RestClientException e) {
                if (attempt >= attempts) {
                    log.warn("Q&A 서버로 보내지 못함: path={} talkId={} error={}", path, talkId, e.getClass().getSimpleName());
                    return QaResult.FAILED;
                }
            }
            if (!sleep(RETRY_WAIT_MS * attempt)) {
                return QaResult.FAILED;
            }
        }
    }

    // Q&A 오류 본문 {"ok": false, "code": "...", "error": "..."}의 code (읽지 못하면 null)
    private String errorCode(HttpClientErrorException e) {
        try {
            JsonNode code = jsonMapper.readTree(e.getResponseBodyAsString()).path("code");
            return code.isString() ? code.asString() : null;
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private static boolean sleep(long millis) {
        try {
            Thread.sleep(millis);
            return true;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return false;
        }
    }

    private static String cut(String text) {
        return text.length() <= MAX_DOC_CHARS ? text : text.substring(0, MAX_DOC_CHARS);
    }

    private static String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value;
    }

    // OK: 받음 · UNKNOWN_TALK: 시작을 모름(Q&A가 다시 켜짐 → start부터 다시) · REJECTED: 형식·모순으로 거절(다시 보내도 같음)
    // NO_REPORT: 끝난 연습이 없어 리포트 없음 · FAILED: 연결 실패·5xx · DISABLED: QA_BASE_URL 없음
    public enum QaResult {
        OK, UNKNOWN_TALK, REJECTED, NO_REPORT, ACCOUNT_LIMIT, FAILED, DISABLED
    }
}
