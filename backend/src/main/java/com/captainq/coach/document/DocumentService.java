package com.captainq.coach.document;

import com.captainq.coach.document.dto.DocumentResponse;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.springframework.web.multipart.MultipartFile;

import java.util.List;
import java.util.Map;
import java.util.Optional;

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

    // 개요 화면 - 이 제안에 올린 문서 목록. 없으면 빈 리스트
    public List<DocumentResponse> getDocuments(Long proposalId) {
        getProposalEntity(proposalId); // 없는 제안이면 404
        return documentRepository.findAllByProposalId(proposalId)
                .stream()
                .map(DocumentResponse::from)
                .toList();
    }

    // 개요 화면 - 문서 업로드. 같은 종류를 다시 올리면 줄을 새로 만들지 않고 버전만 올린다
    @Transactional
    public DocumentResponse uploadDocument(Long proposalId, DocumentType type, MultipartFile file) {
        Proposal proposal = getProposalEntity(proposalId);
        validateFile(type, file);

        String originalName = file.getOriginalFilename();
        Optional<Document> found = documentRepository.findByProposalIdAndType(proposalId, type);

        Document document;
        if (found.isPresent()) {
            // DB에서 꺼낸 객체라 값을 바꾸면 트랜잭션이 끝날 때 자동 저장됨 (save를 다시 부르지 않음)
            document = found.get();
            String previousKey = document.getStorageKey();
            String storageKey = documentStorage.save(proposalId, type, document.getVersion() + 1, file);
            document.replaceFile(originalName, storageKey);

            // 순서: 새 파일 저장 → DB 커밋 → 이전 파일 삭제. 이전 파일을 먼저 지우면 커밋이 실패했을 때 둘 다 잃음
            deleteAfterCommit(previousKey);
        } else {
            String storageKey = documentStorage.save(proposalId, type, 1, file);
            document = documentRepository.save(Document.uploaded(proposal, type, originalName, storageKey));
        }
        proposal.touch(); // 내 제안 목록이 최근 작업순이라, 문서를 올린 제안이 위로 올라오게
        return DocumentResponse.from(document);
    }

    // 트랜잭션이 커밋된 뒤에만 파일을 지운다. 커밋이 실패(롤백)하면 지우지 않아서 이전 파일이 남는다
    private void deleteAfterCommit(String storageKey) {
        if (!TransactionSynchronizationManager.isSynchronizationActive()) {
            documentStorage.delete(storageKey); // 트랜잭션 없이 불렸으면 기다릴 커밋이 없어서 바로 지움
            return;
        }
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override
            public void afterCommit() {
                documentStorage.delete(storageKey);
            }
        });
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

    private Proposal getProposalEntity(Long proposalId) {
        return proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
    }
}
