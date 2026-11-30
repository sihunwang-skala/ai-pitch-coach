package com.captainq.coach.document;

import com.captainq.coach.document.dto.DocumentResponse;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.transaction.AfterCommit;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.util.List;
import java.util.Map;
import java.util.Optional;

@Slf4j
@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class DocumentService {

    // 종류별로 올릴 수 있는 확장자 — 프론트 pages/Overview/documentMeta.ts의 accept와 같아야 함
    private static final Map<DocumentType, List<String>> ALLOWED_EXTENSIONS = Map.of(
            DocumentType.RFP, List.of(".pdf", ".docx"),
            DocumentType.PROPOSAL_DOC, List.of(".pdf", ".docx"),
            DocumentType.SLIDES, List.of(".pdf", ".pptx"));

    private final DocumentRepository documentRepository;
    private final ProposalRepository proposalRepository;
    private final DocumentStorage documentStorage;
    private final DocumentPageCounter documentPageCounter;

    // 개요 화면 - 이 제안에 올린 문서 목록. 없으면 빈 리스트
    // 쪽 수를 세기 전에 올린 파일(PENDING)은 여기서 한 번 세서 저장 → 예전에 올린 파일이 계속 "준비 중"으로 남지 않게
    @Transactional
    public List<DocumentResponse> getDocuments(Long proposalId) {
        getProposalEntity(proposalId); // 없는 제안이면 404
        List<Document> documents = documentRepository.findAllByProposalId(proposalId);
        for (Document document : documents) {
            if (document.getExtractStatus() == ExtractStatus.PENDING) {
                countSavedFile(document);
            }
        }
        return documents.stream()
                .map(DocumentResponse::from)
                .toList();
    }

    // 개요 화면 - 문서 업로드. 같은 종류를 다시 올리면 줄을 새로 만들지 않고 버전만 올린다
    @Transactional
    public DocumentResponse uploadDocument(Long proposalId, DocumentType type, MultipartFile file) {
        Proposal proposal = getProposalEntity(proposalId);
        validateFile(type, file);

        String originalName = file.getOriginalFilename();
        // 저장하기 전에 열어 봄: 못 여는 파일이면 여기서 DOCUMENT_BROKEN으로 멈춰서, 이전에 올린 파일이 그대로 남음
        Integer pageCount = documentPageCounter.count(originalName, readBytes(file));
        Optional<Document> found = documentRepository.findByProposalIdAndType(proposalId, type);

        Document document;
        if (found.isPresent()) {
            // DB에서 꺼낸 객체라 값을 바꾸면 트랜잭션이 끝날 때 자동 저장됨 (save를 다시 부르지 않음)
            document = found.get();
            String previousKey = document.getStorageKey();
            String storageKey = documentStorage.save(proposalId, type, document.getVersion() + 1, file);
            document.replaceFile(originalName, storageKey);

            // 순서: 새 파일 저장 → DB 커밋 → 이전 파일 삭제. 이전 파일을 먼저 지우면 커밋이 실패했을 때 둘 다 잃음
            AfterCommit.run(() -> documentStorage.delete(previousKey));
        } else {
            String storageKey = documentStorage.save(proposalId, type, 1, file);
            document = documentRepository.save(Document.uploaded(proposal, type, originalName, storageKey));
        }
        document.markExtracted(pageCount);
        proposal.touch(); // 내 제안 목록이 최근 작업순이라, 문서를 올린 제안이 위로 올라오게
        return DocumentResponse.from(document);
    }

    /**
     * 그 제안에 올린 그 종류 문서의 최신 버전 번호만 (파일은 읽지 않음). 올린 적 없으면 빈 Optional.
     * 엔진에 이미 보낸 버전과 같으면 파일을 읽을 필요가 없어서, 버전을 먼저 보고 다를 때만 findLatestFile을 부름
     */
    public Optional<Integer> findLatestVersion(Long proposalId, DocumentType type) {
        return documentRepository.findByProposalIdAndType(proposalId, type)
                .map(Document::getVersion);
    }

    /**
     * 그 제안에 올린 그 종류 문서의 최신 파일 (같은 종류는 한 줄이고 다시 올리면 버전만 올라가서, 그 한 줄이 최신).
     * 올린 적 없으면 빈 Optional. 엔진 발표 건에 발표 자료(SLIDES)를 보낼 때 씀 (안건 6 ②)
     * DB 줄만 읽고 파일은 DocumentStorage가 읽음 → 나중에 저장소를 S3로 바꿔도 이 메서드는 그대로
     */
    public Optional<DocumentFile> findLatestFile(Long proposalId, DocumentType type) {
        return documentRepository.findByProposalIdAndType(proposalId, type)
                .map(document -> new DocumentFile(document.getFileName(), document.getVersion(),
                        documentStorage.read(document.getStorageKey())));
    }

    // 올릴 수 있는 파일인지 검사. 문제가 있으면 예외를 던져서 업로드를 멈춘다
    private void validateFile(DocumentType type, MultipartFile file) {
        if (file.isEmpty()) {
            throw new BusinessException(ErrorCode.DOCUMENT_INVALID_FORMAT);
        }

        String fileName = file.getOriginalFilename();
        if (fileName == null) {
            throw new BusinessException(ErrorCode.DOCUMENT_INVALID_FORMAT);
        }

        String lowerName = fileName.toLowerCase(); // ".PDF"도 ".pdf"로 맞춰서 비교
        boolean allowed = false;
        for (String extension : ALLOWED_EXTENSIONS.get(type)) {
            if (lowerName.endsWith(extension)) {
                allowed = true;
            }
        }
        if (!allowed) {
            throw new BusinessException(ErrorCode.DOCUMENT_INVALID_FORMAT);
        }
    }

    // 예전에 올린 파일을 저장소에서 읽어 쪽 수를 셈. 못 열면 FAILED("올리기 실패" 칩)
    // 저장소에서 못 읽은 것(DOCUMENT_READ_FAILED)은 파일 문제가 아닐 수 있어서 PENDING 그대로 두고 다음에 다시 셈
    private void countSavedFile(Document document) {
        try {
            byte[] content = documentStorage.read(document.getStorageKey());
            document.markExtracted(documentPageCounter.count(document.getFileName(), content));
        } catch (BusinessException e) {
            if (e.getErrorCode() == ErrorCode.DOCUMENT_BROKEN) {
                document.markExtractFailed();
            } else {
                log.warn("예전에 올린 문서의 쪽 수를 세지 못함: documentId={} error={}", document.getId(), e.getErrorCode());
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

    private Proposal getProposalEntity(Long proposalId) {
        return proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
    }
}
