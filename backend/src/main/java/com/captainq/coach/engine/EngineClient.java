package com.captainq.coach.engine;

import com.captainq.coach.engine.dto.EngineJob;
import com.captainq.coach.engine.dto.EngineReportRow;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

import java.util.List;
import java.util.Map;

// 분석 엔진 호출만 담당 — 서비스에서 트랜잭션 밖에서 부르기 (5절)
@Slf4j
@Component
@RequiredArgsConstructor
public class EngineClient {

    private final RestClient engineRestClient; // RestClientConfig의 빈 이름과 맞춤

    // 엔진 리포트 목록 (요약). 엔진이 빈 본문을 주면 빈 리스트 (null을 돌려주지 않음, 2-1)
    public List<EngineReportRow> fetchReports() {
        try {
            List<EngineReportRow> rows = engineRestClient.get()
                    .uri("/api/reports")
                    .retrieve()
                    .body(new ParameterizedTypeReference<List<EngineReportRow>>() {});
            return rows == null ? List.of() : rows;
        } catch (RestClientException e) {
            log.warn("엔진 리포트 목록 호출 실패", e);
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    /**
     * 분석 요청 (POST /api/analyze) — 엔진은 접수만 하고 바로 id를 돌려준다. 분석은 엔진 작업 줄에서 차례대로.
     * 영상은 파일 대신 저장소 받기 주소(video_url)로 넘기고, 엔진이 자기 차례에 그 주소에서 받는다.
     * 돌려받은 id가 곧 리포트 id (GET /api/reports/{id}).
     */
    public String requestAnalysis(String videoUrl, String timelineJson, String title, Long attemptId) {
        MultiValueMap<String, Object> form = new LinkedMultiValueMap<>();
        form.add("video_url", textPart(videoUrl));
        form.add("timeline", textPart(timelineJson));   // 엔진은 파일이 아니라 글자 칸으로 받음
        form.add("title", textPart(title));
        form.add("attempt_id", textPart(String.valueOf(attemptId))); // 리포트의 attemptId로 그대로 돌아옴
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

    // 리포트 전체 원본 — Attempt.reportJson에 그대로 저장할 문자열 (6절)
    // 엔진이 404면 "없는 리포트"(사용자가 고를 수 있는 문제)라 404로 구분하고, 그 밖의 실패(401·5xx·연결 실패·시간 초과)는 502
    public String fetchReport(String engineReportId) {
        try {
            return engineRestClient.get()
                    .uri("/api/reports/{id}", engineReportId)
                    .retrieve()
                    .onStatus(status -> status.isSameCodeAs(HttpStatus.NOT_FOUND), (request, response) -> {
                        throw new BusinessException(ErrorCode.ENGINE_REPORT_NOT_FOUND);
                    })
                    .body(String.class);
        } catch (RestClientException e) {
            log.warn("엔진 리포트 원본 호출 실패: engineReportId={}", engineReportId, e); // 리포트 내용은 찍지 않음 (7절)
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }
}
