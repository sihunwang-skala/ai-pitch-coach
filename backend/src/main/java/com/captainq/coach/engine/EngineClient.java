package com.captainq.coach.engine;

import com.captainq.coach.document.DocumentFile;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.engine.dto.EngineCoachAnswer;
import com.captainq.coach.engine.dto.EngineCoachOpener;
import com.captainq.coach.engine.dto.EngineCoachingPlanRequest;
import com.captainq.coach.engine.dto.EngineCoachingPlanSuggestion;
import com.captainq.coach.engine.dto.EngineJob;
import com.captainq.coach.engine.dto.EngineLiveText;
import com.captainq.coach.engine.dto.EngineLiveTranscript;
import com.captainq.coach.engine.dto.EnginePracticeOutcome;
import com.captainq.coach.engine.dto.EnginePracticeRequest;
import com.captainq.coach.engine.dto.EnginePracticeResult;
import com.captainq.coach.engine.dto.EngineMessage;
import com.captainq.coach.engine.dto.EngineProjectMessages;
import com.captainq.coach.engine.dto.EngineProjectTexts;
import com.captainq.coach.engine.dto.EngineMessageSuggestions;
import com.captainq.coach.engine.dto.EngineReportRow;
import com.captainq.coach.engine.dto.EngineScriptRewrite;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.keymessage.dto.KeyMessageSuggestionResponse;
import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.core.io.FileSystemResource;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.HttpServerErrorException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClientException;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.net.SocketTimeoutException;
import java.net.http.HttpConnectTimeoutException;
import java.net.http.HttpTimeoutException;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.function.Supplier;

// 분석 엔진 호출만 담당 — 서비스에서 트랜잭션 밖에서 부르기 (5절)
@Slf4j
@Component
@RequiredArgsConstructor
public class EngineClient {

    // 분석 엔진의 MAX_REPORT_BYTES와 함께 유지한다.
    static final int MAX_REPORT_BYTES = 32 * 1024 * 1024;
    private static final int MAX_REPORT_LIST_BYTES = 2 * 1024 * 1024;
    private static final JsonMapper REPORT_LIST_JSON = JsonMapper.builder().build();
    public static final String NEXT_REPORT_CURSOR_HEADER = "X-Next-Report-Cursor";

    // RestClientConfig의 빈 이름과 맞춤 (RestClient 빈이 둘이라 Spring이 생성자 인자 이름으로 고름)
    private final RestClient engineRestClient;      // 보통 호출 (응답 30초)
    private final RestClient engineSlowRestClient;  // 오래 걸리는 호출 (응답 2분): 메시지 자동 추출, AI 코치, 문서 글 뽑기

    public record ReportPage(List<EngineReportRow> rows, String nextCursor) {}

    // 엔진 리포트 목록 한 페이지. 업그레이드 전 엔진이 페이지를 무시해도 응답 크기와 반환 행 수를 제한한다.
    public ReportPage fetchReports(String projectId, int limit, String cursor) {
        try {
            return engineRestClient.get()
                    .uri(builder -> builder.path("/api/projects/{pid}/reports")
                            .queryParam("limit", limit)
                            .queryParamIfPresent("cursor", Optional.ofNullable(cursor))
                            .build(projectId))
                    .exchange((request, response) -> {
                        if (response.getStatusCode().isSameCodeAs(HttpStatus.BAD_REQUEST)) {
                            throw new BusinessException(ErrorCode.REPORT_CURSOR_INVALID);
                        }
                        if (!response.getStatusCode().is2xxSuccessful()
                                || response.getHeaders().getContentLength() > MAX_REPORT_LIST_BYTES) {
                            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
                        }
                        byte[] body = response.getBody().readNBytes(MAX_REPORT_LIST_BYTES + 1);
                        if (body.length > MAX_REPORT_LIST_BYTES) {
                            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
                        }
                        List<EngineReportRow> rows = body.length == 0 ? List.of()
                                : REPORT_LIST_JSON.readValue(body, new TypeReference<List<EngineReportRow>>() {});
                        if (rows == null) rows = List.of();
                        if (rows.size() > limit) {
                            rows = rows.stream().sorted(Comparator.comparing(EngineReportRow::createdAt,
                                            Comparator.nullsLast(Comparator.reverseOrder())))
                                    .limit(limit).toList();
                        }
                        return new ReportPage(rows, response.getHeaders().getFirst(NEXT_REPORT_CURSOR_HEADER));
                    });
        } catch (RestClientException | tools.jackson.core.JacksonException e) {
            log.warn("엔진 리포트 목록 호출 실패: {}", e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * 분석 요청 (POST /api/analyze) — 엔진은 접수만 하고 바로 id를 돌려준다. 분석은 엔진 작업 줄에서 차례대로.
     * 영상은 파일 대신 저장소 받기 주소(video_url)로 넘기고, 엔진이 자기 차례에 그 주소에서 받는다.
     * 돌려받은 id가 곧 리포트 id (GET /api/reports/{id}).
     */
    // idempotencyKey: 같은 접수를 다시 보내면 엔진이 기존 작업 id를 돌려줌 (Attempt.nextAnalysisRequestKey, #133).
    // 이 칸을 모르는 엔진은 무시함 (그때는 다시 보내면 작업이 하나 더 생김)
    public String requestAnalysis(String videoUrl, String timelineJson, String title, Long attemptId,
                                  String idempotencyKey) {
        MultiValueMap<String, Object> form = new LinkedMultiValueMap<>();
        form.add("video_url", textPart(videoUrl));
        form.add("timeline", textPart(timelineJson));   // 엔진은 파일이 아니라 글자 칸으로 받음
        form.add("title", textPart(title));
        form.add("attempt_id", textPart(String.valueOf(attemptId))); // 리포트의 attemptId로 그대로 돌아옴
        form.add("idempotency_key", textPart(idempotencyKey));
        try {
            Map<?, ?> accepted = engineRestClient.post()
                    .uri("/api/analyze")
                    .contentType(MediaType.MULTIPART_FORM_DATA)
                    .body(form)
                    .retrieve()
                    .body(Map.class);
            Object engineReportId = accepted == null ? null : accepted.get("id");
            if (engineReportId == null) {
                throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
            }
            return engineReportId.toString();
        } catch (RestClientException e) {
            log.warn("엔진 분석 요청 실패: attemptId={}", attemptId, e); // 영상 주소(서명)는 찍지 않음
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    // 한글(제목·대본)이 깨지지 않게 글자 칸마다 UTF-8을 적어 둠
    private HttpEntity<String> textPart(String value) {
        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(new MediaType(MediaType.TEXT_PLAIN, java.nio.charset.StandardCharsets.UTF_8));
        return new HttpEntity<>(value, headers);
    }

    // 분석 진행 상태 (GET /api/jobs/{id})
    public EngineJob fetchJob(String engineReportId) {
        try {
            EngineJob job = engineRestClient.get()
                    .uri("/api/jobs/{id}", engineReportId)
                    .retrieve()
                    .onStatus(status -> status.isSameCodeAs(HttpStatus.NOT_FOUND), (request, response) -> {
                        throw new BusinessException(ErrorCode.ENGINE_REPORT_NOT_FOUND);
                    })
                    .body(EngineJob.class);
            if (job == null) {
                throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
            }
            return job;
        } catch (RestClientException e) {
            log.warn("엔진 진행 상태 호출 실패: engineReportId={}", engineReportId, e);
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * 엔진 리포트를 통째로 지움 (DELETE /api/reports/{id}) — 영상·리포트·전사·채점까지.
     * 우리 회차·제안을 지운 뒤(커밋 뒤) 부르는 정리 작업이라, 실패해도 예외를 던지지 않고 로그만 남긴다.
     * 이미 없으면(404) 지운 것과 같음. 엔진이 아직 분석 중이면 409를 주는데, 우리는 분석 중인 회차를 지우지 않으므로
     * 드문 경우(분석 제한 시간이 지나 실패 처리했는데 엔진은 아직 도는 등)라 로그만 남기고 넘어간다.
     */
    public boolean deleteReport(String id) {
        return deleteResource("/api/reports/{id}", id);
    }

    // ── 엔진 발표 건 (제안 하나의 "정답지": 꼭 전달할 메시지·슬라이드·스크립트·제한 시간) ──

    // 발표 건 만들기 (POST /api/projects). 돌려받은 id를 제안의 engineProjectId로 저장
    public String createProject(String title, Integer timeLimitMin) {
        try {
            Map<?, ?> created = engineRestClient.post()
                    .uri("/api/projects")
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(projectBody(title, timeLimitMin))
                    .retrieve()
                    .body(Map.class);
            Object engineProjectId = created == null ? null : created.get("id");
            if (engineProjectId == null) {
                throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
            }
            return engineProjectId.toString();
        } catch (RestClientException e) {
            log.warn("엔진 발표 건 만들기 실패", e);
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    public enum ProjectSync { MISSING, LINKED, NEEDS_SLIDE_REEXTRACTION }

    @JsonIgnoreProperties(ignoreUnknown = true)
    private record ParserStatus(@JsonProperty("slides_reextract_required") Boolean slidesReextractRequired) {}

    // 제목·제한 시간을 맞추면서 엔진이 실제 보관한 슬라이드의 추출 상태도 읽는다.
    // 구 엔진은 이 필드를 보내지 않으므로 기존 업로드 버전 규칙을 그대로 사용한다.
    public ProjectSync updateProject(String engineProjectId, String title, Integer timeLimitMin) {
        try {
            ParserStatus status = engineRestClient.put()
                    .uri("/api/projects/{id}", engineProjectId)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(projectBody(title, timeLimitMin))
                    .retrieve()
                    .body(ParserStatus.class);
            return status != null && Boolean.TRUE.equals(status.slidesReextractRequired())
                    ? ProjectSync.NEEDS_SLIDE_REEXTRACTION : ProjectSync.LINKED;
        } catch (HttpClientErrorException.NotFound e) {
            return ProjectSync.MISSING;
        } catch (RestClientException e) {
            log.warn("엔진 발표 건 맞추기 실패: engineProjectId={}", engineProjectId, e);
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * 발표 건에 발표 자료(pptx·pdf)를 올림 (POST /api/projects/{id}/slides). 엔진이 슬라이드 글자·제목을 뽑고, pptx 노트는 스크립트로 넣음.
     * replace_script=true: 우리 앱은 스크립트를 노트에서만 받아서, 새 버전을 보내면 스크립트도 새 노트로 바꿈
     * (엔진 기본값은 "이미 있는 스크립트는 그대로"라 안 주면 첫 버전 노트가 계속 남음)
     * 파일 이름은 확장자만 살려 "slides.pptx"로 보냄: 엔진은 확장자로만 구분하고, 한글 이름이 multipart에서 깨지지 않게
     * 엔진 400(pptx·pdf가 아님, 망가진 파일, 글꼴이 깨진 PDF, #100)은 사용자 파일 문제라 DOCUMENT_TEXT_UNREADABLE
     * (extractText와 같은 코드 — 같은 파일을 다시 보내도 또 400). 그 밖의 실패는 ENGINE_UNAVAILABLE.
     * 400이면 엔진 발표 건은 바뀌지 않음 → 예전 버전 슬라이드가 남아 있으니 부르는 쪽이 clearSlides로 비움
     */
    public void uploadSlides(String engineProjectId, DocumentFile file) {
        sendSlides(engineProjectId, file, "replace_script");
    }

    // 같은 문서 버전의 본문만 재추출한다. 다른 요청이 먼저 끝났으면 엔진에서 건너뛴다.
    public void reextractSlides(String engineProjectId, DocumentFile file) {
        sendSlides(engineProjectId, file, "refresh_only");
    }

    private void sendSlides(String engineProjectId, DocumentFile file, String option) {
        String fileName = "slides" + extensionOf(file.fileName());
        MultiValueMap<String, Object> form = new LinkedMultiValueMap<>();
        form.add("file", new FileSystemResource(file.path()) { // 임시 파일에서 조금씩 읽어 보냄 (300MB까지라 메모리에 올리지 않음)
            @Override
            public String getFilename() { // multipart에 파일 이름이 있어야 엔진이 파일 칸으로 받음
                return fileName;
            }
        });
        try {
            retryBusyDocument(() -> engineSlowRestClient.post()
                    .uri(builder -> builder.path("/api/projects/{id}/slides")
                            .queryParam(option, true)
                            .build(engineProjectId))
                    .contentType(MediaType.MULTIPART_FORM_DATA)
                    .body(form)
                    .retrieve()
                    .toBodilessEntity());
        } catch (HttpClientErrorException.BadRequest e) {
            log.warn("엔진이 발표 자료를 읽지 못함 (사용자 파일 문제): engineProjectId={}", engineProjectId);
            throw new BusinessException(ErrorCode.DOCUMENT_TEXT_UNREADABLE);
        } catch (RestClientException e) {
            log.warn("엔진 발표 건에 발표 자료를 올리지 못함: engineProjectId={}", engineProjectId, e);
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * 발표 건의 발표 자료를 비움 (PUT /api/projects/{id}). 발표 자료 올리기가 채우는 칸은 이 셋뿐 (#100 은주님 답)
     * 읽지 못하는 새 버전을 올렸을 때, 엔진에 남은 예전 버전 슬라이드·노트 대본으로 분석하지 않게 하려고 씀
     */
    public void clearSlides(String engineProjectId) {
        try {
            engineRestClient.put()
                    .uri("/api/projects/{id}", engineProjectId)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(Map.of("slides_text", "", "slide_titles", "", "script_text", ""))
                    .retrieve()
                    .toBodilessEntity();
        } catch (RestClientException e) {
            log.warn("엔진 발표 건의 발표 자료를 비우지 못함: engineProjectId={}", engineProjectId, e);
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * RFP·제안서 파일에서 글자를 뽑음 (POST /api/extract, #91). 엔진은 파일을 저장하지 않고 글만 돌려줌.
     * 엔진이 확장자(.pdf·.docx·.hwp·.hwpx — hwp는 12/1 은주 님이 넣는 중)로 형식을 골라서, 이름은 "document.pdf"처럼 확장자만 살려 보냄 (uploadSlides와 같은 이유)
     * 엔진 400(스캔 PDF·깨진 파일·hwp 등)은 사용자 파일 문제라 DOCUMENT_TEXT_UNREADABLE, 그 밖의 실패는 ENGINE_UNAVAILABLE
     * 뽑은 글(RFP·제안서 본문)은 로그에 찍지 않음
     */
    public String extractText(DocumentFile file) {
        String fileName = "document" + extensionOf(file.fileName());
        MultiValueMap<String, Object> form = new LinkedMultiValueMap<>();
        form.add("file", new FileSystemResource(file.path()) { // 임시 파일에서 조금씩 읽어 보냄
            @Override
            public String getFilename() {
                return fileName;
            }
        });
        try {
            // 2분짜리로: 300MB까지 받게 되면서(#311) 큰 PDF·HWP는 쪽마다 뽑는 데 30초를 넘길 수 있음. 넘기면 ENGINE_UNAVAILABLE이라
            // 버전을 기록하지 않아 ensureProject를 부를 때마다(분석·질의응답 시작·코치…) 다시 받고 다시 보냄 (#311 승민 님)
            Map<?, ?> extracted = retryBusyDocument(() -> engineSlowRestClient.post()
                    .uri("/api/extract")
                    .contentType(MediaType.MULTIPART_FORM_DATA)
                    .body(form)
                    .retrieve()
                    .body(Map.class));
            Object text = extracted == null ? null : extracted.get("text");
            if (text == null) {
                throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
            }
            return text.toString();
        } catch (HttpClientErrorException.BadRequest e) {
            log.warn("엔진이 문서 글자를 읽지 못함 (사용자 파일 문제)");
            throw new BusinessException(ErrorCode.DOCUMENT_TEXT_UNREADABLE);
        } catch (RestClientException e) {
            log.warn("엔진 문서 글자 뽑기 실패", e);
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    // 엔진이 문서 처리 자리를 배정하기 전에 보낸 503만 한 번 다시 보낸다.
    // 같은 임시 파일을 다시 열 수 있다. 타임아웃처럼 처리 여부가 모호한 경우에는 재전송하지 않는다.
    private <T> T retryBusyDocument(Supplier<T> request) {
        for (int attempt = 1; ; attempt++) {
            try {
                return request.get();
            } catch (HttpServerErrorException.GatewayTimeout timeout) {
                throw new BusinessException(ErrorCode.ENGINE_TIMEOUT,
                        "문서를 읽는 시간이 초과됐어요. 잠시 뒤 같은 자료로 다시 시도해 주세요.");
            } catch (HttpServerErrorException.ServiceUnavailable busy) {
                HttpHeaders headers = busy.getResponseHeaders();
                String delay = headers == null ? null : headers.getFirst(HttpHeaders.RETRY_AFTER);
                if (delay == null || !delay.matches("[0-5]")) throw busy;
                if (attempt == 2) throw new BusinessException(ErrorCode.DOCUMENT_PROCESSING_BUSY);
                try {
                    Thread.sleep(Duration.ofSeconds(Integer.parseInt(delay)));
                } catch (InterruptedException interrupted) {
                    Thread.currentThread().interrupt();
                    throw new BusinessException(ErrorCode.DOCUMENT_PROCESSING_BUSY);
                }
            }
        }
    }

    // 발표 건에 RFP 글(rfp_text)·제안서 글(proposal_text)을 넣음 (PUT, 보낸 칸만 바뀜)
    public void updateProjectText(String engineProjectId, DocumentType type, String text) {
        String field = switch (type) {
            case RFP -> "rfp_text";
            case PROPOSAL_DOC -> "proposal_text";
            default -> throw new IllegalArgumentException("글로 보내는 문서가 아님: " + type);
        };
        try {
            engineRestClient.put()
                    .uri("/api/projects/{id}", engineProjectId)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(Map.of(field, text))
                    .retrieve()
                    .toBodilessEntity();
        } catch (RestClientException e) {
            log.warn("엔진 발표 건에 문서 글을 넣지 못함: engineProjectId={} field={}", engineProjectId, field, e);
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * 발표 건의 스크립트(script_text)를 스크립트 화면의 글로 바꿈 (PUT /api/projects/{id}, 이 칸만).
     * 발표 자료를 올리면 엔진이 pptx 노트로 이 칸을 채우는데, 사용자가 스크립트 화면에서 고친 글은 여기로만 넘어감.
     * 엔진은 이 글로 장 넘김 시각을 추정하고, 스크립트대로 말했는지 보고, 메시지를 추천함
     * 스크립트 글은 로그에 찍지 않음 (사용자가 적은 제안 내용) — 길이만
     */
    public void updateProjectScript(String engineProjectId, String scriptText) {
        try {
            engineRestClient.put()
                    .uri("/api/projects/{id}", engineProjectId)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(Map.of("script_text", scriptText))
                    .retrieve()
                    .toBodilessEntity();
        } catch (RestClientException e) {
            log.warn("엔진 발표 건에 스크립트를 넣지 못함: engineProjectId={} length={}",
                    engineProjectId, scriptText.length(), e);
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * 발표 건의 꼭 전달할 메시지를 우리 목록으로 바꿈 (PUT /api/projects/{id}, messages 칸만).
     * 엔진은 보낸 순서대로 M1, M2 …로 번호를 매기고, 분석 때 이 메시지를 말했는지 판정함. 빈 목록이면 엔진 메시지도 비움
     * 메시지 글은 로그에 찍지 않음 (사용자가 적은 제안 내용)
     */
    public void updateProjectMessages(String engineProjectId, List<KeyMessage> messages) {
        List<Map<String, String>> body = messages.stream()
                .map(message -> {
                    Map<String, String> item = new LinkedHashMap<>();
                    item.put("text", message.getText());
                    item.put("source", message.getSource().engineLabel());
                    item.put("why", message.getWhy() == null ? "" : message.getWhy()); // 엔진은 why가 없으면 ""로 둠
                    return item;
                })
                .toList();
        try {
            engineRestClient.put()
                    .uri("/api/projects/{id}", engineProjectId)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(Map.of("messages", body))
                    .retrieve()
                    .toBodilessEntity();
        } catch (RestClientException e) {
            log.warn("엔진 발표 건에 메시지를 넣지 못함: engineProjectId={} count={}", engineProjectId, messages.size(), e);
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * 꼭 전달할 메시지 자동 추출 (POST /api/projects/{id}/messages/auto). 엔진 AI가 발표 자료·스크립트에서 3~5개를 뽑음.
     * 엔진 400 = 발표 자료·스크립트가 없음 → KEY_MESSAGE_NEEDS_SLIDES.
     * 엔진 503 = ENGINE_BUSY: 엔진은 분석과 AI를 겹쳐 쓰지 않음. #129부터는 분석 중이면 기다리지 않고 바로 503 (아무것도 안 뽑음).
     * 2분 초과 = ENGINE_TIMEOUT: 엔진은 계속 뽑고 있음 → 하루 한도에서 돌려주지 않으려고 503과 나눔 (#139 인서 님 2).
     * 그 밖의 실패(AI 오류 500 등)는 ENGINE_UNAVAILABLE
     * 오래 걸려서 engineSlowRestClient로 부름
     */
    public List<KeyMessageSuggestionResponse> suggestMessages(String engineProjectId) {
        EngineMessageSuggestions response;
        try {
            response = engineSlowRestClient.post()
                    // save=false: 후보만 받고 엔진 발표 건 메시지는 그대로 (사용자가 고른 것만 PUT으로 저장).
                    // 엔진 기본값이 버전마다 달라서(#123 저장 안 함 / #129 save 기본 true) 백엔드가 늘 직접 정함. 모르는 엔진은 무시
                    .uri("/api/projects/{id}/messages/auto?save=false", engineProjectId)
                    .retrieve()
                    .body(EngineMessageSuggestions.class);
        } catch (HttpClientErrorException.BadRequest e) {
            // 엔진 400 두 가지(자료가 하나도 없음 / RFP만 있음, 엔진 #131) → 문구 하나로 둘 다 안내
            throw new BusinessException(ErrorCode.KEY_MESSAGE_NEEDS_SLIDES);
        } catch (HttpClientErrorException e) {
            if (e.getStatusCode().value() == 413) { // 나눠도 모델 입력 한도에 못 넣음 (엔진 #126). 다시 보내도 같아서 자료를 줄이라고 안내
                throw new BusinessException(ErrorCode.KEY_MESSAGE_SOURCE_TOO_LONG);
            }
            log.warn("엔진 메시지 자동 추출 실패: engineProjectId={} status={}", engineProjectId, e.getStatusCode().value());
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        } catch (HttpServerErrorException.ServiceUnavailable e) {
            // 엔진이 리허설 분석 중 (#129, Retry-After 30초). 발표 건 메시지는 그대로라 잠시 뒤 다시 누르면 됨
            throw new BusinessException(ErrorCode.ENGINE_BUSY);
        } catch (ResourceAccessException e) {
            if (isTimeout(e)) {
                log.warn("엔진 메시지 자동 추출 시간 초과: engineProjectId={}", engineProjectId);
                throw new BusinessException(ErrorCode.ENGINE_TIMEOUT);
            }
            log.warn("엔진 메시지 자동 추출 실패: engineProjectId={}", engineProjectId, e);
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        } catch (RestClientException e) {
            log.warn("엔진 메시지 자동 추출 실패: engineProjectId={}", engineProjectId, e);
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
        if (response == null || response.messages() == null) {
            return List.of();
        }
        return response.messages().stream()
                .filter(item -> item.text() != null && !item.text().isBlank())
                .map(item -> new KeyMessageSuggestionResponse(item.text().strip(), item.why(), item.slide()))
                .toList();
    }

    // 응답을 기다리다 제한 시간이 지났는지. RestClient는 I/O 오류를 ResourceAccessException으로 감싸서, 원인을 따라가며 찾음
    // (JDK HttpClient = HttpTimeoutException, 다른 요청 팩토리 = SocketTimeoutException)
    // 연결 시간 초과(HttpConnectTimeoutException)는 HttpTimeoutException의 하위 타입이지만 엔진에 아예 못 닿은 것이라
    // "다른 분석 중"(ENGINE_BUSY)이 아님 → 빼서 ENGINE_UNAVAILABLE로
    /**
     * 부분 연습 분석 (POST /api/reports/{sid}/practice, W3 C6 · 엔진 W-E3). 응답 2분까지 기다림 (C6: 엔진 호출 제한 120초).
     * 400(60초 초과·음원 오류)·404(리포트·메시지 없음)는 확정 실패로 돌려줌. 503 = 엔진 분석 잠금이 바쁨 → ENGINE_BUSY,
     * 시간 초과 → ENGINE_TIMEOUT (엔진은 계속 만들 수 있어 결과 미확정), 그 밖 → ENGINE_UNAVAILABLE.
     * 받기 주소·대사·전사는 로그에 안 남김
     */
    public EnginePracticeOutcome requestPractice(String engineReportId, EnginePracticeRequest request) {
        try {
            EnginePracticeResult result = engineSlowRestClient.post()
                    .uri("/api/reports/{sid}/practice", engineReportId)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(request)
                    .retrieve()
                    .body(EnginePracticeResult.class);
            if (result == null) {
                log.warn("엔진 부분 연습 응답이 비어 있음: engineReportId={} practiceId={}", engineReportId, request.practiceId());
                throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
            }
            return EnginePracticeOutcome.done(result);
        } catch (HttpClientErrorException.BadRequest e) {
            return EnginePracticeOutcome.failed(EnginePracticeOutcome.AUDIO_REJECTED);
        } catch (HttpClientErrorException.NotFound e) {
            return EnginePracticeOutcome.failed(EnginePracticeOutcome.SOURCE_NOT_FOUND);
        } catch (HttpServerErrorException.ServiceUnavailable e) {
            throw new BusinessException(ErrorCode.ENGINE_BUSY);
        } catch (ResourceAccessException e) {
            if (isTimeout(e)) {
                log.warn("엔진 부분 연습 시간 초과: engineReportId={} practiceId={}", engineReportId, request.practiceId());
                throw new BusinessException(ErrorCode.ENGINE_TIMEOUT);
            }
            log.warn("엔진 부분 연습 연결 실패: engineReportId={} practiceId={} error={}", engineReportId,
                    request.practiceId(), e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        } catch (RestClientException e) {
            log.warn("엔진 부분 연습 실패: engineReportId={} practiceId={} error={}", engineReportId,
                    request.practiceId(), e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    private static boolean isTimeout(Throwable error) {
        for (Throwable cause = error; cause != null; cause = cause.getCause()) {
            if (cause instanceof HttpConnectTimeoutException) {
                return false;
            }
            if (cause instanceof HttpTimeoutException || cause instanceof SocketTimeoutException) {
                return true;
            }
        }
        return false;
    }

    // "발표자료.PPTX" → ".pptx". 확장자가 없으면 빈 글자 (엔진이 400으로 거절함)
    private String extensionOf(String fileName) {
        int dot = fileName == null ? -1 : fileName.lastIndexOf('.');
        return dot < 0 ? "" : fileName.substring(dot).toLowerCase();
    }

    // 발표 건 지우기 (DELETE /api/projects/{id}). deleteReport와 같이 커밋 뒤 정리 작업이라 실패해도 로그만
    public boolean deleteProject(String id) {
        return deleteResource("/api/projects/{id}", id);
    }

    private boolean deleteResource(String route, String id) {
        try {
            var response = engineRestClient.delete().uri(route, id).retrieve()
                    .onStatus(status -> status.isSameCodeAs(HttpStatus.NOT_FOUND), (request, ignored) -> {})
                    .toBodilessEntity();
            return response.getStatusCode().is2xxSuccessful() || response.getStatusCode().isSameCodeAs(HttpStatus.NOT_FOUND);
        } catch (RestClientException e) {
            log.warn("엔진 삭제 재시도 필요: route={} error={}", route, e.getClass().getSimpleName());
            return false;
        }
    }

    // 발표 건 요청 본문. 제한 시간을 안 정한 제안은 null로 보내 엔진도 비워 둠 (Map.of는 null을 못 넣어서 LinkedHashMap)
    private Map<String, Object> projectBody(String title, Integer timeLimitMin) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("title", title);
        body.put("time_limit_min", timeLimitMin);
        return body;
    }

    // 리포트 전체 원본 — Attempt.reportJson에 그대로 저장할 문자열 (6절)
    // 엔진이 404면 "없는 리포트"(사용자가 고를 수 있는 문제)라 404로 구분하고, 그 밖의 실패(401·5xx·연결 실패·시간 초과)는 502
    public String fetchReport(String engineReportId) {
        return readReport(engineRestClient.get().uri("/api/reports/{id}", engineReportId));
    }

    public String fetchProjectReport(String projectId, String reportId) {
        return readReport(engineRestClient.get().uri("/api/projects/{pid}/reports/{id}", projectId, reportId));
    }

    private String readReport(RestClient.RequestHeadersSpec<?> requestSpec) {
        try {
            return requestSpec.exchange((request, response) -> {
                if (response.getStatusCode().isSameCodeAs(HttpStatus.NOT_FOUND)) {
                    throw new BusinessException(ErrorCode.ENGINE_REPORT_NOT_FOUND);
                }
                if (!response.getStatusCode().is2xxSuccessful()) {
                    throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
                }
                if (response.getHeaders().getContentLength() > MAX_REPORT_BYTES) {
                    throw new BusinessException(ErrorCode.ENGINE_REPORT_TOO_LARGE);
                }
                byte[] body = response.getBody().readNBytes(MAX_REPORT_BYTES + 1);
                if (body.length > MAX_REPORT_BYTES) {
                    throw new BusinessException(ErrorCode.ENGINE_REPORT_TOO_LARGE);
                }
                return body.length == 0 ? null : new String(body, StandardCharsets.UTF_8);
            });
        } catch (RestClientException e) {
            log.warn("엔진 리포트 원본 호출 실패", e); // 리포트 내용은 찍지 않음 (7절)
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * AI 코치에게 묻기 (POST /api/reports/{id}/ask, 엔진 #125). 보통 2~3초인데 LLM 동시 요청 제한에 걸리면 기다려서 느린 클라이언트로.
     * 엔진 오류 → 사용자 문구: 413(리포트+질문이 모델 한도 초과) → COACH_INPUT_TOO_LONG / 404 → ENGINE_REPORT_NOT_FOUND
     * 그 밖(403 토큰 꺼짐·503 LLM 실패·시간 초과·연결 실패)은 사용자가 할 수 있는 게 "잠시 뒤 다시"뿐이라 COACH_UNAVAILABLE 하나로
     * 질문·답·인용은 로그에 찍지 않음 (전사문이 섞임, 보안 가이드 7절)
     */
    public EngineCoachAnswer askCoach(String engineReportId, String question) {
        return postCoach("/api/reports/{id}/ask", engineReportId, question, ErrorCode.ENGINE_REPORT_NOT_FOUND);
    }

    /**
     * 리허설 전 AI 코치 (POST /api/projects/{id}/ask, 엔진 #189). 발표 건 자료(스크립트·장표·RFP·제안서·메시지)를 근거로 답함.
     * 응답 모양·오류 규칙은 askCoach와 같고 404만 다름: 발표 건 없음(ensureProject 바로 뒤라 드묾)이나 엔진 #189 배포 전(주소 없음)이라
     * "리포트를 찾을 수 없어요"는 리허설 전에 어색함 → COACH_UNAVAILABLE ("잠시 뒤 다시", #192 인서 님 1)
     */
    public EngineCoachAnswer askProjectCoach(String engineProjectId, String question) {
        return postCoach("/api/projects/{id}/ask", engineProjectId, question, ErrorCode.COACH_UNAVAILABLE);
    }

    // 두 코치 주소 공통. notFound: 엔진 404일 때의 우리 오류. 질문 글은 로그에 찍지 않음 (사용자가 적은 제안 내용)
    private EngineCoachAnswer postCoach(String path, String engineId, String question, ErrorCode notFound) {
        try {
            EngineCoachAnswer answer = engineSlowRestClient.post()
                    .uri(path, engineId)
                    .body(Map.of("question", question))
                    .retrieve()
                    .body(EngineCoachAnswer.class);
            if (answer == null) {
                throw new BusinessException(ErrorCode.COACH_UNAVAILABLE);
            }
            return answer;
        } catch (HttpClientErrorException.NotFound e) {
            if (notFound != ErrorCode.ENGINE_REPORT_NOT_FOUND) {
                log.warn("AI 코치 주소·발표 건을 엔진이 모름(404): path={} engineId={}", path, engineId);
            }
            throw new BusinessException(notFound);
        } catch (HttpClientErrorException e) {
            if (e.getStatusCode().value() == 413) {
                throw new BusinessException(ErrorCode.COACH_INPUT_TOO_LONG);
            }
            log.warn("AI 코치 호출 실패: path={} engineId={} status={}", path, engineId, e.getStatusCode().value());
            throw new BusinessException(ErrorCode.COACH_UNAVAILABLE);
        } catch (ResourceAccessException e) {
            if (isTimeout(e)) { // 엔진은 답을 끝까지 만들고 있음 → 하루 한도에서 돌려주지 않게 따로 (#139 인서 님 2)
                log.warn("AI 코치 시간 초과: path={} engineId={}", path, engineId);
                throw new BusinessException(ErrorCode.ENGINE_TIMEOUT);
            }
            log.warn("AI 코치 호출 실패: path={} engineId={} error={}", path, engineId, e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.COACH_UNAVAILABLE);
        } catch (RestClientException e) {
            log.warn("AI 코치 호출 실패: path={} engineId={} error={}", path, engineId, e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.COACH_UNAVAILABLE);
        }
    }

    /**
     * 스크립트 한 장 AI로 고치기 (POST /api/projects/{id}/script/rewrite, 엔진 analysis/script_rewrite.py). LLM이라 느린 클라이언트로.
     * 엔진 오류 → 우리 오류: 413(글이 모델 한도 초과) → SCRIPT_REWRITE_TOO_LONG / 시간 초과 → ENGINE_TIMEOUT(하루 한도 안 돌려줌)
     * 그 밖(404 발표 건 없음·엔진 배포 전 주소 없음, 403 토큰 꺼짐, 400, 503 LLM 실패, 연결 실패, 빈 응답)은 사용자가 할 수 있는 게
     * "잠시 뒤 다시"뿐이라 SCRIPT_REWRITE_UNAVAILABLE 하나로. 스크립트 글은 로그에 찍지 않음 (발표 내용, 7절)
     */
    public EngineScriptRewrite rewriteScriptSlide(String engineProjectId, int slideNo, String text, String mode) {
        try {
            EngineScriptRewrite result = engineSlowRestClient.post()
                    .uri("/api/projects/{id}/script/rewrite", engineProjectId)
                    .body(Map.of("slide_no", slideNo, "text", text, "mode", mode))
                    .retrieve()
                    .body(EngineScriptRewrite.class);
            if (result == null || result.text() == null || result.text().isBlank()) {
                throw new BusinessException(ErrorCode.SCRIPT_REWRITE_UNAVAILABLE);
            }
            return result;
        } catch (HttpClientErrorException e) {
            if (e.getStatusCode().value() == 413) {
                throw new BusinessException(ErrorCode.SCRIPT_REWRITE_TOO_LONG);
            }
            if (e.getStatusCode().value() == 400) { // 엔진 detail은 확인 규칙 문장(글 내용 없음)이라 로그에 남김
                log.warn("AI로 고치기를 엔진이 받지 않음(400): engineProjectId={} slideNo={} detail={}",
                        engineProjectId, slideNo, e.getResponseBodyAsString());
                throw new BusinessException(ErrorCode.SCRIPT_REWRITE_REJECTED);
            }
            log.warn("AI로 고치기 호출 실패: engineProjectId={} slideNo={} status={}", engineProjectId, slideNo, e.getStatusCode().value());
            throw new BusinessException(ErrorCode.SCRIPT_REWRITE_UNAVAILABLE);
        } catch (ResourceAccessException e) {
            if (isTimeout(e)) {
                log.warn("AI로 고치기 시간 초과: engineProjectId={} slideNo={}", engineProjectId, slideNo);
                throw new BusinessException(ErrorCode.ENGINE_TIMEOUT);
            }
            log.warn("AI로 고치기 호출 실패: engineProjectId={} slideNo={} error={}", engineProjectId, slideNo, e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.SCRIPT_REWRITE_UNAVAILABLE);
        } catch (RestClientException e) {
            log.warn("AI로 고치기 호출 실패: engineProjectId={} slideNo={} error={}", engineProjectId, slideNo, e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.SCRIPT_REWRITE_UNAVAILABLE);
        }
    }

    /**
     * AI 코치 첫 말 (GET /api/projects/{id}/coach_opener?sid=, 엔진 #189). LLM을 안 불러서 하루 한도와 상관없음.
     * engineReportId가 있으면(리포트 화면에서 열 때) 그 회차까지만 셈.
     * 첫 말은 없어도 되는 기능이라 엔진 오류·404(그 회차가 이 발표 건 것이 아님)·null 응답 모두 빈 Optional → 화면 기본 인사
     */
    public Optional<EngineCoachOpener> fetchCoachOpener(String engineProjectId, String engineReportId) {
        try {
            EngineCoachOpener opener = engineRestClient.get()
                    .uri(builder -> {
                        builder.path("/api/projects/{id}/coach_opener");
                        if (engineReportId != null) {
                            builder.queryParam("sid", engineReportId);
                        }
                        return builder.build(engineProjectId);
                    })
                    .retrieve()
                    .body(EngineCoachOpener.class);
            return Optional.ofNullable(opener).filter(found -> found.text() != null && !found.text().isBlank());
        } catch (HttpClientErrorException.NotFound e) {
            return Optional.empty();
        } catch (RestClientException e) {
            log.warn("AI 코치 첫 말을 받지 못함 (기본 인사로): engineProjectId={} error={}",
                    engineProjectId, e.getClass().getSimpleName());
            return Optional.empty();
        }
    }

    // ── 실시간 받아쓰기 (Q&A 연동, 12/1 시훈 님). 녹화 중 음성 조각 → 엔진 받아쓰기 ──

    // 녹화 시작: 엔진 받아쓰기 세션을 열고 번호(live_id)를 받음. 엔진이 분석 때 이 세션의 단어를 다시 씀(timeline.live_caption.live_id)
    public String openLiveSession(String requestId) {
        try {
            Map<?, ?> response = engineRestClient.post()
                    .uri("/api/live/sessions?request_id={requestId}", requestId)
                    .retrieve()
                    .body(Map.class);
            Object liveId = response == null ? null : response.get("live_id");
            if (!(liveId instanceof String id) || !requestId.equals(id)) {
                throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
            }
            return id;
        } catch (RestClientException e) {
            log.warn("엔진 받아쓰기 세션 열기 실패: error={}", e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * 받아쓰기 세션 지우기 (DELETE /api/live/sessions/{live_id}, 엔진 #269) — 제안을 지울 때 엔진 메모리의 녹화 중 전사를 치움.
     * 200에 deleted(true 지움 · false 이미 없음)가 오면 true. 그 밖(404·5xx·연결 실패·deleted 없는 응답)은 false → 정리 작업이 다시 시도.
     * 404는 "세션이 없음"이 아님: #269는 없는 세션에도 200 deleted=false를 줌 → 404는 이 API가 없는 옛 엔진(롤백·배포 전)이라 지운 게 아님 (#256 지원 님 리뷰)
     */
    public boolean deleteLiveSession(String liveId) {
        try {
            Map<?, ?> response = engineRestClient.delete()
                    .uri("/api/live/sessions/{liveId}", liveId)
                    .retrieve()
                    .body(Map.class);
            if (response == null || !(response.get("deleted") instanceof Boolean)) {
                log.warn("엔진 받아쓰기 세션 지우기 응답에 deleted가 없음: liveId={}", liveId);
                return false;
            }
            return true;
        } catch (RestClientException e) {
            log.warn("엔진 받아쓰기 세션을 지우지 못함: liveId={} error={}", liveId, e.getClass().getSimpleName());
            return false;
        }
    }

    /**
     * 음성 조각 하나를 받아 적음 (16kHz 모노 PCM16, offset = 녹화 시작부터 이 조각이 시작한 초). 단어는 엔진 세션에 쌓임.
     * 엔진 400 = 조각 모양이 맞지 않음 → LIVE_AUDIO_INVALID. 받아쓰기(Whisper)가 30초 조각에 몇 초 걸려서 느린 클라이언트로.
     * 음성·단어는 로그에 남기지 않음 (보안 가이드 7절)
     */
    public EngineLiveTranscript transcribeLive(String liveId, double offset, byte[] pcm) {
        try {
            EngineLiveTranscript response = engineSlowRestClient.post()
                    .uri(builder -> builder.path("/api/live/transcribe")
                            .queryParam("offset", String.format(java.util.Locale.ROOT, "%.3f", offset))
                            .queryParam("live_id", liveId)
                            .build())
                    .contentType(MediaType.APPLICATION_OCTET_STREAM)
                    .body(pcm)
                    .retrieve()
                    .body(EngineLiveTranscript.class);
            return response == null ? new EngineLiveTranscript(List.of(), null) : response;
        } catch (HttpClientErrorException.BadRequest e) {
            throw new BusinessException(ErrorCode.LIVE_AUDIO_INVALID);
        } catch (ResourceAccessException e) {
            if (isTimeout(e)) {
                log.warn("엔진 실시간 받아쓰기 시간 초과: liveId={}", liveId);
                throw new BusinessException(ErrorCode.ENGINE_TIMEOUT);
            }
            log.warn("엔진 실시간 받아쓰기 실패: liveId={} error={}", liveId, e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        } catch (RestClientException e) {
            log.warn("엔진 실시간 받아쓰기 실패: liveId={} error={}", liveId, e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * 녹화 중 받아 적은 글 꺼내기 (엔진 #154). since 뒤로 새로 확정된 문장만, finalText면 남은 문장까지 모두.
     * 엔진 404 = 세션이 없음(2시간 안 쓰여 지워졌거나 엔진을 다시 켬) → LIVE_SESSION_NOT_FOUND. 글은 로그에 안 남김
     */
    public EngineLiveText fetchLiveTranscript(String liveId, double since, boolean finalText) {
        try {
            EngineLiveText response = engineRestClient.get()
                    .uri(builder -> builder.path("/api/live/sessions/{liveId}/transcript")
                            .queryParam("since", String.format(java.util.Locale.ROOT, "%.2f", since))
                            .queryParam("final", finalText)
                            .build(liveId))
                    .retrieve()
                    .body(EngineLiveText.class);
            if (response == null) {
                throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
            }
            return response;
        } catch (HttpClientErrorException.NotFound e) {
            throw new BusinessException(ErrorCode.LIVE_SESSION_NOT_FOUND);
        } catch (RestClientException e) {
            log.warn("엔진 받아 적은 글 꺼내기 실패: liveId={} error={}", liveId, e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * 발표 전 문서끼리 질문 재료 (엔진 #150, GET /api/projects/{pid}/qa_materials). RFP와 제안서가 둘 다 있어야 재료가 나옴.
     * 발표 말이 필요 없어서 자료를 올린 직후 만들 수 있음 (LLM 없음, 1초 안). 행 모양은 리포트의 qa_materials와 같음
     */
    public JsonNode fetchDocumentQaMaterials(String engineProjectId) {
        try {
            JsonNode response = engineRestClient.get()
                    .uri("/api/projects/{pid}/qa_materials", engineProjectId)
                    .retrieve()
                    .body(JsonNode.class);
            return response == null ? null : response.path("qa_materials");
        } catch (RestClientException e) {
            log.warn("엔진 문서 질문 재료 받기 실패: engineProjectId={} error={}", engineProjectId, e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * 사전 코칭 후보 (POST /api/projects/{pid}/coaching-plan/suggest, W3 C9 · 엔진 W-E8).
     * 엔진 404 = 아직 이 주소가 없는 엔진(W-E8 전)이거나 발표 건이 없음 → 비어 있음 (화면은 후보 없이, 저장도 안 함).
     * 503 = 엔진이 분석 중 → ENGINE_BUSY. 그 밖의 실패는 ENGINE_UNAVAILABLE. 메시지·대본 글은 로그에 안 남김
     */
    public Optional<EngineCoachingPlanSuggestion> suggestCoachingPlan(String engineProjectId,
                                                                     EngineCoachingPlanRequest request) {
        try {
            EngineCoachingPlanSuggestion response = engineRestClient.post()
                    .uri("/api/projects/{pid}/coaching-plan/suggest", engineProjectId)
                    .contentType(MediaType.APPLICATION_JSON)
                    .body(request)
                    .retrieve()
                    .body(EngineCoachingPlanSuggestion.class);
            return Optional.ofNullable(response);
        } catch (HttpClientErrorException.NotFound e) {
            return Optional.empty();
        } catch (HttpServerErrorException.ServiceUnavailable e) {
            throw new BusinessException(ErrorCode.ENGINE_BUSY);
        } catch (RestClientException e) {
            log.warn("엔진 사전 코칭 후보 받기 실패: engineProjectId={} error={}", engineProjectId, e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * 엔진 발표 건에 저장된 꼭 전달할 메시지의 고정 ID와 글 (GET /api/projects/{pid}). 스크립트 키워드에 messageId를 붙이는 데 씀.
     * ID가 없는 줄(엔진 W-E1 전 옛 발표 건)·글이 없는 줄은 뺌. 메시지 글은 로그에 안 남김
     */
    public List<EngineMessage> fetchProjectMessages(String engineProjectId) {
        EngineProjectMessages response;
        try {
            response = engineRestClient.get()
                    .uri("/api/projects/{pid}", engineProjectId)
                    .retrieve()
                    .body(EngineProjectMessages.class);
        } catch (RestClientException e) {
            log.warn("엔진 발표 건 메시지 받기 실패: engineProjectId={} error={}", engineProjectId, e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
        if (response == null || response.messages() == null) {
            return List.of();
        }
        return response.messages().stream()
                .filter(message -> message != null && message.id() != null && message.text() != null)
                .toList();
    }

    /**
     * 엔진 발표 건에 넣어 둔 RFP·제안서 글 (EngineProjectLinker가 맞춰 둔 것). 꼬리질문 시작(/api/talk/start)에 넘김.
     * 글은 로그에 안 남김
     */
    public EngineProjectTexts fetchProjectTexts(String engineProjectId) {
        try {
            EngineProjectTexts response = engineRestClient.get()
                    .uri("/api/projects/{pid}", engineProjectId)
                    .retrieve()
                    .body(EngineProjectTexts.class);
            return response == null ? new EngineProjectTexts(null, null) : response;
        } catch (RestClientException e) {
            log.warn("엔진 발표 건 글 받기 실패: engineProjectId={} error={}", engineProjectId, e.getClass().getSimpleName());
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }
}
