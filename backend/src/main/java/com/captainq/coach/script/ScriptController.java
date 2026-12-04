package com.captainq.coach.script;

import com.captainq.coach.script.dto.ScriptImportResponse;
import com.captainq.coach.script.dto.ScriptRewriteRequest;
import com.captainq.coach.script.dto.ScriptRewriteResponse;
import com.captainq.coach.script.dto.ScriptSlideUpdateRequest;
import com.captainq.coach.script.dto.ScriptView;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestPart;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

@Tag(name = "발표 스크립트")
@RestController
@RequestMapping("/api/proposals/{proposalId}/script")
@RequiredArgsConstructor
public class ScriptController {

    private final ScriptLoader scriptLoader;
    private final ScriptService scriptService;
    private final ScriptRewriteService scriptRewriteService;
    private final ScriptImporter scriptImporter;
    private final ScriptKeywordIds scriptKeywordIds; // 키워드에 엔진 메시지 ID (#330 사전 코칭)

    // 처음 열면 올려 둔 발표 자료를 읽어 장마다 줄을 만듦 (발표자 노트가 처음 글). 발표 자료가 없으면 slides가 빈 리스트.
    // 발표 자료가 바뀌었으면 있던 줄을 지우고 다시 만듦.
    // 저장된 대본 조회와 문서 동기화를 분리한다.
    @Operation(summary = "발표 스크립트 화면 (장별 글 · 키워드 반영 · 예상 시간)")
    @GetMapping
    public ScriptView getScript(@PathVariable Long proposalId) {
        return scriptKeywordIds.attach(proposalId, scriptService.getScript(proposalId));
    }

    @PostMapping("/sync")
    public ScriptView syncScript(@PathVariable Long proposalId) {
        return scriptKeywordIds.attach(proposalId, scriptLoader.getScript(proposalId));
    }

    @Operation(summary = "한 장의 스크립트 글 바꾸기 (최대 5000자) — 바뀐 화면 전체를 돌려줌")
    @PutMapping("/slides/{slideNo}")
    public ScriptView updateSlide(@PathVariable Long proposalId, @PathVariable int slideNo,
                                  @Valid @RequestBody ScriptSlideUpdateRequest request) {
        // 화면은 이 응답으로 스크립트 값을 통째로 덮어써서 여기도 메시지 ID를 붙임 (안 붙이면 저장할 때마다 사전 코칭이 사라짐)
        return scriptKeywordIds.attach(proposalId, scriptService.updateSlide(proposalId, slideNo, request));
    }

    // 저장된 그 장 글을 엔진이 고쳐 돌려줌 (저장 안 함). 하루 한도는 코치와 따로 셈 (SCRIPT_REWRITE_DAILY_LIMIT)
    @Operation(summary = "AI로 한 장 고치기 (다시 쓰기 · 더 짧게 · 말투 바꾸기) — 고친 장을 돌려주고 저장은 안 함")
    @PostMapping("/slides/{slideNo}/rewrite")
    public ScriptRewriteResponse rewriteSlide(@PathVariable Long proposalId, @PathVariable int slideNo,
                                            @Valid @RequestBody ScriptRewriteRequest request) {
        return scriptRewriteService.rewrite(proposalId, slideNo, request.mode());
    }

    // 대본 파일(txt·docx·pdf)의 글을 장마다 나눠 넣음. 파일은 저장하지 않음. 발표 자료가 없으면 409 SCRIPT_IMPORT_NO_SLIDES
    @Operation(summary = "발표 대본 올리기 — 대본 글을 장마다 나눠 스크립트에 넣음 (장 표시가 없으면 문단을 차례대로)")
    @PostMapping(value = "/import", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ScriptImportResponse importScript(@PathVariable Long proposalId, @RequestPart("file") MultipartFile file) {
        return scriptImporter.importScript(proposalId, file);
    }

    // 자료 올리기 '발표 대본' 줄의 ✕. 대본 기록을 지우고 모든 장의 스크립트 글을 비움 (되돌릴 수 없음 — 화면이 먼저 물어봄)
    @Operation(summary = "발표 대본 지우기 — 올린 대본 기록을 지우고 모든 장의 스크립트 글을 비움")
    @DeleteMapping("/import")
    public ResponseEntity<Void> deleteImport(@PathVariable Long proposalId) {
        scriptService.clearImport(proposalId);
        return ResponseEntity.noContent().build();
    }
}
