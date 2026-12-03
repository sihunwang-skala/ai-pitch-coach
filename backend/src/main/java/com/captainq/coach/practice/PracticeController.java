package com.captainq.coach.practice;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.exception.ErrorResponse;
import com.captainq.coach.practice.dto.PracticeAudioResponse;
import com.captainq.coach.practice.dto.PracticeCreateRequest;
import com.captainq.coach.practice.dto.PracticeCreateResponse;
import com.captainq.coach.practice.dto.PracticeUploadUrlResponse;
import com.captainq.coach.practice.dto.PracticeView;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

// 부분 연습 (이 문장 다시 말하기, 작업 문서 W3 C6). 제안 소유는 ProposalAccessInterceptor가 봄 (/api/proposals/*/** 아래)
@RestController
@RequiredArgsConstructor
@RequestMapping("/api/proposals/{proposalId}/attempts/{attemptId}/practices")
public class PracticeController {

    static final String ENGINE_BUSY_RETRY_AFTER_SEC = "30";

    private final PracticeService practiceService;

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public PracticeCreateResponse create(@PathVariable Long proposalId, @PathVariable Long attemptId,
                                         @Valid @RequestBody PracticeCreateRequest request) {
        return practiceService.create(proposalId, attemptId, request);
    }

    @PostMapping("/{practiceId}/upload-url")
    public PracticeUploadUrlResponse reissueUploadUrl(@PathVariable Long proposalId, @PathVariable Long attemptId,
                                                      @PathVariable Long practiceId) {
        return practiceService.reissueUploadUrl(proposalId, attemptId, practiceId);
    }

    // 끝난 연습(DONE·FAILED)·새로 끝낸 분석은 200, 같은 연습이 아직 분석 중이면 202 (목록으로 상태를 다시 봄)
    @PostMapping("/{practiceId}/analyze")
    public ResponseEntity<PracticeView> analyze(@PathVariable Long proposalId, @PathVariable Long attemptId,
                                                @PathVariable Long practiceId) {
        PracticeView view = practiceService.analyze(proposalId, attemptId, practiceId);
        HttpStatus status = view.status() == PracticeStatus.ANALYZING ? HttpStatus.ACCEPTED : HttpStatus.OK;
        return ResponseEntity.status(status).body(view);
    }

    @GetMapping
    public List<PracticeView> list(@PathVariable Long proposalId, @PathVariable Long attemptId,
                                   @RequestParam String messageId) {
        return practiceService.list(proposalId, attemptId, messageId);
    }

    @GetMapping("/{practiceId}/audio")
    public PracticeAudioResponse audio(@PathVariable Long proposalId, @PathVariable Long attemptId,
                                       @PathVariable Long practiceId) {
        return practiceService.audio(proposalId, attemptId, practiceId);
    }

    // 응답 모양은 GlobalExceptionHandler와 같고, 엔진 바쁨(503)에만 Retry-After: 30을 붙임 (C6)
    @ExceptionHandler(BusinessException.class)
    public ResponseEntity<ErrorResponse> handleBusiness(BusinessException e) {
        ErrorCode code = e.getErrorCode();
        ResponseEntity.BodyBuilder response = ResponseEntity.status(code.getStatus());
        if (code == ErrorCode.ENGINE_BUSY) {
            response.header(HttpHeaders.RETRY_AFTER, ENGINE_BUSY_RETRY_AFTER_SEC);
        }
        return response.body(new ErrorResponse(code.name(), e.getMessage()));
    }
}
