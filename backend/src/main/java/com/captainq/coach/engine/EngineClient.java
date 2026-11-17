package com.captainq.coach.engine;

import com.captainq.coach.engine.dto.EngineReportRow;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

import java.util.List;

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
