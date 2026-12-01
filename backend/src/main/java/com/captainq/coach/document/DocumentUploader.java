package com.captainq.coach.document;

import com.captainq.coach.document.dto.DocumentCompleteRequest;
import com.captainq.coach.document.dto.DocumentResponse;
import com.captainq.coach.document.dto.DocumentUploadRequest;
import com.captainq.coach.document.dto.DocumentUploadResponse;
import com.captainq.coach.global.storage.PresignedUpload;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.List;

/**
 * 문서 올리기·목록 (DocumentController가 부름). 파일을 열어 쪽 수를 세는 일은 여기서 트랜잭션 밖에서 하고,
 * DB 일만 DocumentService(트랜잭션)에 맡김 — 50MB PDF·pptx를 여는 동안 DB 연결을 붙잡지 않게 (#130 리뷰, KeyMessageSuggester와 같은 구조)
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class DocumentUploader {

    private static final ZoneId SEOUL = ZoneId.of("Asia/Seoul");

    private final DocumentService documentService;
    private final DocumentStorage documentStorage;
    private final DocumentPageCounter documentPageCounter;
    private final SlidePreviewQueue slidePreviewQueue;

    // 개요 화면 - 문서 업로드. 저장하기 전에 열어 봄: 못 여는 파일이면 DOCUMENT_BROKEN으로 멈춰서 이전에 올린 파일이 그대로 남음
    public DocumentResponse uploadDocument(Long proposalId, DocumentType type, MultipartFile file) {
        DocumentService.validateFile(type, file);
        Integer pageCount = documentPageCounter.count(file.getOriginalFilename(), readBytes(file));
        DocumentResponse response = documentService.uploadDocument(proposalId, type, file, pageCount);
        if (type == DocumentType.SLIDES) {
            slidePreviewQueue.request(proposalId); // 저장(커밋)이 끝난 뒤. 장표 그림은 뒤에서 만들고 응답은 기다리지 않음
        }
        return response;
    }

    /**
     * 자료 올리기 1단계 — 업로드 주소 발급. 브라우저가 이 주소로 S3에 직접 PUT 함 (백엔드를 거치지 않음, 12/1 인서 님)
     * DB에는 아직 아무것도 쓰지 않음: 다 올린 뒤 completeUpload에서 기록. 형식·크기는 여기서 먼저 막음
     */
    public DocumentUploadResponse requestUpload(Long proposalId, DocumentUploadRequest request) {
        documentService.requireProposal(proposalId);
        DocumentService.validateFileName(request.type(), request.fileName());
        if (request.sizeBytes() > DocumentStorage.MAX_SIZE_BYTES) {
            throw new BusinessException(ErrorCode.DOCUMENT_TOO_LARGE);
        }
        String key = documentStorage.newUploadKey(proposalId, request.type(), request.fileName());
        PresignedUpload upload = documentStorage.createUploadUrl(key, request.sizeBytes());
        return new DocumentUploadResponse(key, upload.url(), upload.headers(),
                LocalDateTime.ofInstant(upload.expiresAt(), SEOUL));
    }

    /**
     * 자료 올리기 2단계 — 업로드 완료. 브라우저가 "다 올렸어요"라고 해도 믿지 않고 저장소에서 확인함:
     * 우리가 발급한 키인지 → 올라갔는지·크기 → 파일을 열어 쪽 수 세기(못 열면 DOCUMENT_BROKEN) → 문서로 기록.
     * 너무 크거나 못 여는 파일은 저장소에서 지우고 거절해서, 이전에 올린 파일이 그대로 남음
     */
    public DocumentResponse completeUpload(Long proposalId, DocumentCompleteRequest request) {
        DocumentType type = request.type();
        String fileName = request.fileName();
        String key = request.uploadKey();
        DocumentService.validateFileName(type, fileName);
        if (!documentStorage.isUploadKey(proposalId, type, fileName, key)) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        long size = documentStorage.findSize(key)
                .orElseThrow(() -> new BusinessException(ErrorCode.DOCUMENT_UPLOAD_INCOMPLETE));
        if (size > DocumentStorage.MAX_SIZE_BYTES) { // S3는 서명한 크기를 지키지만 로컬 가짜 저장소는 막지 않음
            documentStorage.delete(key);
            throw new BusinessException(ErrorCode.DOCUMENT_TOO_LARGE);
        }
        Integer pageCount;
        try {
            pageCount = documentPageCounter.count(fileName, documentStorage.read(key));
        } catch (BusinessException e) {
            if (e.getErrorCode() == ErrorCode.DOCUMENT_BROKEN) {
                documentStorage.delete(key); // 못 여는 파일은 남기지 않음
            }
            throw e;
        }
        DocumentResponse response = documentService.completeUpload(proposalId, type, fileName, key, pageCount);
        if (type == DocumentType.SLIDES) {
            slidePreviewQueue.request(proposalId); // 저장(커밋)이 끝난 뒤. 장표 그림은 뒤에서 만들고 응답은 기다리지 않음
        }
        return response;
    }

    // 개요 화면 - 올린 문서 목록. 쪽 수를 세기 전에 올린 파일(PENDING)은 먼저 한 번 세서 저장 → 계속 "준비 중"으로 남지 않게
    public List<DocumentResponse> getDocuments(Long proposalId) {
        for (UncountedDocument document : documentService.findUncounted(proposalId)) {
            countSavedFile(document);
        }
        return documentService.getDocuments(proposalId);
    }

    // 예전에 올린 파일을 저장소에서 읽어 쪽 수를 셈. 못 열면 FAILED("올리기 실패" 칩)
    // 저장소에서 못 읽은 것(DOCUMENT_READ_FAILED)은 파일 문제가 아닐 수 있어서 PENDING 그대로 두고 다음에 다시 셈
    private void countSavedFile(UncountedDocument document) {
        try {
            byte[] content = documentStorage.read(document.storageKey());
            Integer pageCount = documentPageCounter.count(document.fileName(), content);
            documentService.saveCount(document.id(), document.version(), pageCount);
        } catch (BusinessException e) {
            if (e.getErrorCode() == ErrorCode.DOCUMENT_BROKEN) {
                documentService.saveCountFailed(document.id(), document.version());
            } else {
                log.warn("예전에 올린 문서의 쪽 수를 세지 못함: documentId={} error={}", document.id(), e.getErrorCode());
            }
        }
    }

    private byte[] readBytes(MultipartFile file) {
        try {
            return file.getBytes();
        } catch (IOException e) {
            throw new BusinessException(ErrorCode.DOCUMENT_UPLOAD_FAILED);
        }
    }
}
