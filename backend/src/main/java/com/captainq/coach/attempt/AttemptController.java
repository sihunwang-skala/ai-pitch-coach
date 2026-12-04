package com.captainq.coach.attempt;

import com.captainq.coach.live.ExternalAiConsent;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.document.MultipartUploadFilter;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.web.bind.annotation.RequestHeader;
import com.captainq.coach.attempt.dto.AttemptCreateRequest;
import com.captainq.coach.attempt.dto.AttemptImportRequest;
import com.captainq.coach.attempt.dto.AttemptImportResponse;
import com.captainq.coach.attempt.dto.AttemptStatusResponse;
import com.captainq.coach.attempt.dto.AttemptSummaryResponse;
import com.captainq.coach.attempt.dto.ImportCandidateResponse;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RequestPart;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.http.MediaType;

import java.util.List;

@Tag(name = "회차")
@RestController
@RequestMapping("/api/proposals/{proposalId}/attempts")
@RequiredArgsConstructor
public class AttemptController {

    private final AttemptImportService attemptImportService;
    private final AttemptService attemptService;
    private final AttemptAnalysisService attemptAnalysisService;

    @Operation(summary = "회차 만들기 (영상 올리기 전에 먼저)")
    @PostMapping
    public ResponseEntity<AttemptStatusResponse> createAttempt(@PathVariable Long proposalId,
                                                               @Valid @RequestBody AttemptCreateRequest request,
                                                               @RequestParam(defaultValue = "false") boolean storeOnly) {
        // 오늘 분석 자리가 없으면 영상을 올리기 전에 429 ANALYSIS_DAILY_LIMIT (#139 인서 님 1)
        if (!storeOnly) attemptService.checkAnalysisRoom(proposalId);
        return ResponseEntity.status(HttpStatus.CREATED)
                .body(attemptService.createAttempt(proposalId, request.videoSource()));
    }

    @Operation(summary = "회차 목록 (회차 번호순 — 리포트 회차 선택, 홈의 회차별 그래프)")
    @GetMapping
    public List<AttemptSummaryResponse> getAttempts(@PathVariable Long proposalId) {
        return attemptService.getAttempts(proposalId);
    }

    @Operation(summary = "영상을 보관하고 브라우저 감지 결과를 저장")
    @PostMapping(value = "/{attemptId}/recording", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public AttemptStatusResponse saveRecording(@PathVariable Long proposalId, @PathVariable Long attemptId,
                                              @RequestParam Long videoId, @RequestPart("timeline") MultipartFile timeline) {
        return attemptAnalysisService.saveRecording(proposalId, attemptId, videoId, timeline);
    }

    @Operation(summary = "분석 시작 (올리기가 끝난 영상 + 브라우저 감지 결과 timeline)")
    @PostMapping(value = "/{attemptId}/analyze", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public AttemptStatusResponse startAnalysis(@PathVariable Long proposalId, @PathVariable Long attemptId,
                                               @RequestParam Long videoId,
                                               @RequestPart(value = "timeline", required = false) MultipartFile timeline,
                                               @RequestHeader(name = ExternalAiConsent.HEADER, defaultValue = "false") boolean consent,
                                               HttpServletRequest request) {
        ExternalAiConsent.require(consent);
        return attemptAnalysisService.startAnalysis(proposalId, attemptId, videoId, timeline,
                () -> MultipartUploadFilter.releaseConsumedParts(request));
    }

    @Operation(summary = "회차 상태 (분석 중 화면이 5초마다 — 분석 중이면 엔진 진행도 확인)")
    @GetMapping("/{attemptId}")
    public AttemptStatusResponse getAttemptStatus(@PathVariable Long proposalId, @PathVariable Long attemptId) {
        return attemptAnalysisService.refreshStatus(proposalId, attemptId);
    }

    @Operation(summary = "회차 취소 (업로드 중·실패한 회차만)")
    @DeleteMapping("/{attemptId}")
    public ResponseEntity<Void> cancelAttempt(@PathVariable Long proposalId, @PathVariable Long attemptId) {
        attemptService.cancelAttempt(proposalId, attemptId);
        return ResponseEntity.noContent().build();
    }

    @Operation(summary = "엔진 결과 불러오기 - 가져올 수 있는 최근 리포트 목록",
            description = "기본 50건, 최대 100건. X-Next-Report-Cursor가 있으면 빈 목록이어도 다음 cursor로 조회할 수 있습니다.")
    @GetMapping("/import-candidates")
    public ResponseEntity<List<ImportCandidateResponse>> getImportCandidates(
            @PathVariable Long proposalId, @RequestParam(defaultValue = "50") int limit,
            @RequestParam(required = false) String cursor) {
        AttemptImportService.CandidatePage page = attemptImportService.getImportCandidates(proposalId, limit, cursor);
        var response = ResponseEntity.ok();
        if (page.nextCursor() != null) {
            response.header(EngineClient.NEXT_REPORT_CURSOR_HEADER, page.nextCursor());
        }
        return response.body(page.candidates());
    }

    @Operation(summary = "엔진 리포트 가져오기 (새 회차로 저장)")
    @PostMapping("/import")
    public ResponseEntity<AttemptImportResponse> importFromEngine(@PathVariable Long proposalId,
                                                                  @Valid @RequestBody AttemptImportRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED)
                .body(attemptImportService.importFromEngine(proposalId, request));
    }
}
