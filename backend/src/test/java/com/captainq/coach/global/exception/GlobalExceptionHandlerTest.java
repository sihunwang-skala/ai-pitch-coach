package com.captainq.coach.global.exception;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;

import static org.assertj.core.api.Assertions.assertThat;

// 업무 예외 → 응답: 코드·상태는 ErrorCode, 문장은 예외에 따로 준 안내가 있으면 그것 (#291)
class GlobalExceptionHandlerTest {

    private final GlobalExceptionHandler handler = new GlobalExceptionHandler();

    @Test
    void 안내를_따로_주면_코드와_상태는_그대로_문장만_바꿈() {
        ResponseEntity<ErrorResponse> response = handler.handleBusiness(
                new BusinessException(ErrorCode.ANALYSIS_QUEUE_FULL, "이미 분석 중인 영상이 있어요"));

        assertThat(response.getStatusCode()).isEqualTo(HttpStatus.TOO_MANY_REQUESTS);
        assertThat(response.getBody()).isEqualTo(new ErrorResponse("ANALYSIS_QUEUE_FULL", "이미 분석 중인 영상이 있어요"));
    }

    @Test
    void 안내를_안_주면_ErrorCode의_문장() {
        ResponseEntity<ErrorResponse> response = handler.handleBusiness(new BusinessException(ErrorCode.ANALYSIS_QUEUE_FULL));

        assertThat(response.getBody()).isEqualTo(ErrorResponse.of(ErrorCode.ANALYSIS_QUEUE_FULL));
    }
}
