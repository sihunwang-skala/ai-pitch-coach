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
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/**
 * 문서 올리기·목록 (DocumentController가 부름). 파일을 열어 쪽 수를 세는 일은 여기서 트랜잭션 밖에서 하고,
 * DB 일만 DocumentService(트랜잭션)에 맡김 — 큰 PDF·pptx(300MB까지)를 여는 동안 DB 연결을 붙잡지 않게 (#130 리뷰, KeyMessageSuggester와 같은 구조).
 * 파일은 byte[]로 메모리에 올리지 않고 임시 파일(DocumentTempFile)에 받아서 셈. 다 쓰면 바로 지움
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
    private final DocumentCompletionLock completionLock;
    private final DocumentUploadReservations reservations;
    private final ConcurrentHashMap<String, CompletableFuture<DocumentResponse>> completions = new ConcurrentHashMap<>();
    private final Semaphore duplicateWaiters = new Semaphore(8);

    // 개요 화면 - 문서 업로드. 저장하기 전에 열어 봄: 못 여는 파일이면 DOCUMENT_BROKEN으로 멈춰서 이전에 올린 파일이 그대로 남음
    public DocumentResponse uploadDocument(Long proposalId, DocumentType type, MultipartFile file) {
        DocumentService.validateFile(type, file);
        Integer pageCount = DocumentWorker.admitted(() -> {
            try (DocumentTempFile content = copyToTempFile(file)) {
                return documentPageCounter.count(file.getOriginalFilename(), content.path());
            }
        });
        DocumentResponse response = documentService.uploadDocument(proposalId, type, file, pageCount);
        if (type == DocumentType.SLIDES) {
            slidePreviewQueue.request(proposalId); // 저장(커밋)이 끝난 뒤. 장표 그림은 뒤에서 만들고 응답은 기다리지 않음
        }
        return response;
    }

    /**
     * 자료 올리기 1단계 — 업로드 주소 발급. 브라우저가 이 주소로 S3에 직접 PUT 함 (백엔드를 거치지 않음, 12/1 인서 님)
     * 계정별 예약을 기록하고, 다 올린 뒤 completeUpload에서 문서를 확정함. 형식·크기는 여기서 먼저 막음
     */
    public DocumentUploadResponse requestUpload(Long proposalId, DocumentUploadRequest request) {
        documentService.requireProposal(proposalId);
        DocumentService.validateFileName(request.type(), request.fileName());
        DocumentStorage.requireSize(request.type(), request.sizeBytes()); // RFP·제안서·발표 자료 모두 300MB
        String key = documentStorage.newUploadKey(proposalId, request.type(), request.fileName());
        PresignedUpload upload = documentStorage.createUploadUrl(key, request.sizeBytes());
        reservations.reserve(proposalId, key, request.sizeBytes(), upload.expiresAt());
        return new DocumentUploadResponse(key, upload.url(), upload.headers(),
                LocalDateTime.ofInstant(upload.expiresAt(), SEOUL));
    }

    /**
     * 자료 올리기 2단계 — 업로드 완료. 브라우저가 "다 올렸어요"라고 해도 믿지 않고 저장소에서 확인함:
     * 우리가 발급한 키인지 → 올라갔는지·크기 → 파일을 열어 쪽 수 세기(못 열면 DOCUMENT_BROKEN)
     * → 확인한 내용을 최종 키에 저장(브라우저가 쓸 수 없는 키, #175 지원 님 P2) → 문서로 기록 → 업로드용 키 지우기.
     * 너무 크거나 못 여는 파일은 저장소에서 지우고 거절해서, 이전에 올린 파일이 그대로 남음.
     * 이미 기록된 업로드(완료를 다시 부름)면 확인 없이 그 문서를 돌려줌
     */
    public DocumentResponse completeUpload(Long proposalId, DocumentCompleteRequest request) {
        DocumentType type = request.type();
        String fileName = request.fileName();
        String uploadKey = request.uploadKey();
        DocumentService.validateFileName(type, fileName);
        if (!documentStorage.isUploadKey(proposalId, type, fileName, uploadKey)) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        String verifiedKey = documentStorage.verifiedKeyOf(uploadKey);
        var result = new CompletableFuture<DocumentResponse>();
        var existing = completions.putIfAbsent(verifiedKey, result);
        if (existing != null) {
            return awaitSameUpload(existing);
        }
        try (var lease = completionLock.acquire(verifiedKey)) {
            DocumentResponse response = completeOnce(proposalId, type, fileName, uploadKey, verifiedKey);
            result.complete(response);
            return response;
        } catch (RuntimeException | Error e) {
            result.completeExceptionally(e);
            throw e;
        } finally {
            completions.remove(verifiedKey, result);
        }
    }

    private DocumentResponse awaitSameUpload(CompletableFuture<DocumentResponse> result) {
        if (!duplicateWaiters.tryAcquire()) throw new BusinessException(ErrorCode.DOCUMENT_PROCESSING_BUSY);
        try {
            return result.get(100, TimeUnit.SECONDS);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new BusinessException(ErrorCode.DOCUMENT_PROCESSING_BUSY);
        } catch (TimeoutException e) {
            throw new BusinessException(ErrorCode.DOCUMENT_PROCESSING_BUSY);
        } catch (ExecutionException e) {
            if (e.getCause() instanceof RuntimeException failure) throw failure;
            throw new BusinessException(ErrorCode.DOCUMENT_BROKEN);
        } finally {
            duplicateWaiters.release();
        }
    }

    private DocumentResponse completeOnce(Long proposalId, DocumentType type, String fileName, String uploadKey,
                                          String verifiedKey) {
        var done = documentService.findCurrent(proposalId, type, verifiedKey);
        if (done.isPresent()) {
            return done.get();
        }

        Integer pageCount;
        try {
            pageCount = DocumentWorker.admitted(() -> verifyAndCount(type, fileName, uploadKey, verifiedKey));
        } catch (BusinessException e) {
            if (e.getErrorCode() == ErrorCode.DOCUMENT_NOT_FOUND
                    || e.getErrorCode() == ErrorCode.DOCUMENT_UPLOAD_INCOMPLETE) {
                return documentService.findCurrent(proposalId, type, verifiedKey)
                        .orElseThrow(() -> new BusinessException(ErrorCode.DOCUMENT_UPLOAD_INCOMPLETE));
            }
            throw e;
        }
        DocumentResponse response = documentService.completeUpload(proposalId, type, fileName, verifiedKey, pageCount);
        documentStorage.delete(uploadKey); // 기록 뒤에는 필요 없음. 못 지워도 던지지 않음 (남으면 수명 주기 규칙이 지움)
        if (type == DocumentType.SLIDES) {
            slidePreviewQueue.request(proposalId); // 저장(커밋)이 끝난 뒤. 장표 그림은 뒤에서 만들고 응답은 기다리지 않음
        }
        return response;
    }

    private Integer verifyAndCount(DocumentType type, String fileName, String uploadKey, String verifiedKey) {
        // 이전 시도가 원본을 저장한 뒤 DB 커밋에 실패했어도 동일한 파일을 기준으로 복구한다.
        if (documentStorage.findSize(verifiedKey).isPresent()) {
            return countStored(fileName, verifiedKey);
        }
        long size = documentStorage.findSize(uploadKey)
                .orElseThrow(() -> new BusinessException(ErrorCode.DOCUMENT_UPLOAD_INCOMPLETE));
        // S3는 서명한 크기를 지키지만 로컬 가짜 저장소는 막지 않고, 다른 종류로 받은 주소를 쓸 수도 있어서 종류별로 다시 봄
        if (size > DocumentStorage.maxSizeBytes(type)) {
            documentStorage.delete(uploadKey);
            DocumentStorage.requireSize(type, size);
        }
        // 센 파일과 최종 키에 저장하는 파일이 같아야 해서, 한 번 받은 임시 파일로 세고 그 파일을 그대로 저장함
        try (DocumentTempFile content = documentStorage.readToTempFile(uploadKey)) {
            Integer pageCount;
            try {
                pageCount = documentPageCounter.count(fileName, content.path());
            } catch (BusinessException e) {
                if (e.getErrorCode() == ErrorCode.DOCUMENT_BROKEN) {
                    documentStorage.delete(uploadKey); // 못 여는 파일은 남기지 않음
                }
                throw e;
            }
            if (documentStorage.putVerified(verifiedKey, content.path())) {
                return pageCount;
            }
        }
        return countStored(fileName, verifiedKey);
    }

    // 저장소의 파일을 임시 파일로 받아 쪽 수를 셈. 다 세면 임시 파일은 지움
    private Integer countStored(String fileName, String storageKey) {
        try (DocumentTempFile content = documentStorage.readToTempFile(storageKey)) {
            return documentPageCounter.count(fileName, content.path());
        }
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
            Integer pageCount = countStored(document.fileName(), document.storageKey());
            documentService.saveCount(document.id(), document.version(), pageCount);
        } catch (BusinessException e) {
            if (e.getErrorCode() == ErrorCode.DOCUMENT_BROKEN) {
                documentService.saveCountFailed(document.id(), document.version());
            } else {
                log.warn("예전에 올린 문서의 쪽 수를 세지 못함: documentId={} error={}", document.id(), e.getErrorCode());
            }
        }
    }

    // 예전 multipart 방식으로 받은 파일을 임시 파일로 복사 (쪽 수 세기가 파일로 열어서).
    // transferTo는 Tomcat이 원본을 옮겨 버려 뒤의 저장(getBytes)이 못 읽을 수 있어서 스트림으로 복사
    private DocumentTempFile copyToTempFile(MultipartFile file) {
        Path temp = null;
        try (InputStream input = file.getInputStream()) {
            temp = Files.createTempFile("document-upload-", ".tmp");
            Files.copy(input, temp, StandardCopyOption.REPLACE_EXISTING);
            return new DocumentTempFile(temp);
        } catch (IOException e) {
            if (temp != null) {
                DocumentTempFile.deleteQuietly(temp);
            }
            throw new BusinessException(ErrorCode.DOCUMENT_UPLOAD_FAILED);
        }
    }
}
