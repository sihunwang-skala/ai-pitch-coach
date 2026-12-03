package com.captainq.coach.document;

import com.captainq.coach.document.dto.DocumentCompleteRequest;
import com.captainq.coach.document.dto.DocumentResponse;
import com.captainq.coach.document.dto.DocumentUploadRequest;
import com.captainq.coach.document.dto.DocumentUploadResponse;
import jakarta.validation.Valid;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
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

import java.util.List;

@Tag(name = "문서")
@RestController
@RequestMapping("/api/proposals/{proposalId}/documents")
@RequiredArgsConstructor
public class DocumentController {

    private final DocumentUploader documentUploader; // 쪽 수 세기(트랜잭션 밖) → DocumentService(트랜잭션)
    private final DocumentService documentService;

    @Operation(summary = "개요 - 올린 문서 목록")
    @GetMapping
    public List<DocumentResponse> getDocuments(@PathVariable Long proposalId) {
        return documentUploader.getDocuments(proposalId);
    }

    // 화면은 이 두 단계로 올림: 업로드 주소 받기 → 브라우저가 S3에 직접 PUT → 업로드 완료 (영상 올리기와 같은 방식)
    @Operation(summary = "자료 올리기 - 업로드 주소 받기 (브라우저가 이 주소로 S3에 직접 PUT)")
    @PostMapping("/uploads")
    public ResponseEntity<DocumentUploadResponse> requestUpload(@PathVariable Long proposalId,
                                                                @Valid @RequestBody DocumentUploadRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(documentUploader.requestUpload(proposalId, request));
    }

    // 같은 종류 재업로드는 새로 만드는 게 아니라 교체라서 200
    @Operation(summary = "자료 올리기 - 업로드 완료 (서버가 저장소에서 확인하고 쪽 수를 세서 기록, 같은 종류면 버전 올림)")
    @PostMapping("/complete")
    public DocumentResponse completeUpload(@PathVariable Long proposalId,
                                           @Valid @RequestBody DocumentCompleteRequest request) {
        return documentUploader.completeUpload(proposalId, request);
    }

    // 예전 방식 (파일을 백엔드로 보냄). 화면은 위 두 단계를 쓰고, 이건 Swagger로 시험할 때 씀
    // 프론트가 FormData로 type·file 두 칸을 보냄
    // 같은 종류 재업로드는 새로 만드는 게 아니라 교체라서 201이 아니라 200
    @Operation(summary = "개요 - 문서 업로드 (예전 방식, 같은 종류면 버전 올림)",
            description = "화면은 /uploads → S3 PUT → /complete를 씀 (300MB까지). 이 API는 파일이 백엔드를 거쳐서 "
                    + "multipart 한도와 배포 인그레스 요청 크기 한도 때문에 50MB까지만 됨")
    @PostMapping(consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public DocumentResponse uploadDocument(@PathVariable Long proposalId,
                                           @RequestParam DocumentType type,
                                           @RequestPart("file") MultipartFile file) {
        return documentUploader.uploadDocument(proposalId, type, file);
    }

    @Operation(summary = "자료 올리기 - 문서 지우기 (그 종류는 다시 '안 올림')")
    @DeleteMapping("/{documentId}")
    public ResponseEntity<Void> deleteDocument(@PathVariable Long proposalId, @PathVariable Long documentId) {
        documentService.deleteDocument(proposalId, documentId);
        return ResponseEntity.noContent().build();
    }
}
