package com.captainq.coach.engine;

import com.captainq.coach.engine.dto.EngineReportRow;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.core.ParameterizedTypeReference;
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

    // 엔진 리포트 목록 (요약)
    public List<EngineReportRow> fetchReports() {
        try {
            return engineRestClient.get()
                    .uri("/api/reports")
                    .retrieve()
                    .body(new ParameterizedTypeReference<List<EngineReportRow>>() {});
        } catch (RestClientException e) {
            log.warn("엔진 리포트 목록 호출 실패", e);
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }

    // 리포트 전체 원본 — Attempt.reportJson에 그대로 저장할 문자열 (6절)
    public String fetchReport(String engineReportId) {
        try {
            return engineRestClient.get()
                    .uri("/api/reports/{id}", engineReportId)
                    .retrieve()
                    .body(String.class);
        } catch (RestClientException e) {
            log.warn("엔진 리포트 원본 호출 실패: engineReportId={}", engineReportId, e); // 리포트 내용은 찍지 않음 (7절)
            throw new BusinessException(ErrorCode.ENGINE_UNAVAILABLE);
        }
    }
}
