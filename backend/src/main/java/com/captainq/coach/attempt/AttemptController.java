package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.AttemptImportRequest;
import com.captainq.coach.attempt.dto.AttemptImportResponse;
import com.captainq.coach.attempt.dto.ImportCandidateResponse;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@Tag(name = "회차")
@RestController
@RequestMapping("/api/proposals/{proposalId}/attempts")
@RequiredArgsConstructor
public class AttemptController {

    private final AttemptImportService attemptImportService;

    @Operation(summary = "엔진 결과 불러오기 - 가져올 수 있는 리포트 목록")
    @GetMapping("/import-candidates")
    public List<ImportCandidateResponse> getImportCandidates(@PathVariable Long proposalId) {
        return attemptImportService.getImportCandidates(proposalId);
    }

    @Operation(summary = "엔진 리포트 가져오기 (새 회차로 저장)")
    @PostMapping("/import")
    public ResponseEntity<AttemptImportResponse> importFromEngine(@PathVariable Long proposalId,
                                                                  @Valid @RequestBody AttemptImportRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED)
                .body(attemptImportService.importFromEngine(proposalId, request));
    }
}
