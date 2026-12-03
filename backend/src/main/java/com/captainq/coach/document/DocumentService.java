package com.captainq.coach.document;

import com.captainq.coach.document.dto.DocumentResponse;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.transaction.AfterCommit;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.function.IntFunction;

@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class DocumentService {

    // 종류별로 올릴 수 있는 확장자 — 프론트 pages/Documents/documentRows.ts의 accept와 같아야 함
    // .hwp·.hwpx는 엔진 /api/extract가 글을 뽑음 (12/1 은주 님. 배포용·암호 문서는 엔진이 못 읽음)
    private static final Map<DocumentType, List<String>> ALLOWED_EXTENSIONS = Map.of(
            DocumentType.RFP, List.of(".pdf", ".docx", ".hwp", ".hwpx"),
            DocumentType.PROPOSAL_DOC, List.of(".pdf", ".docx", ".hwp", ".hwpx"),
            DocumentType.SLIDES, List.of(".pdf", ".pptx"));

    private final DocumentRepository documentRepository;
    private final ProposalRepository proposalRepository;
    private final DocumentStorage documentStorage;
    private final ObjectStorage objectStorage; // 장표 그림 (문서 원본은 DocumentStorage가 같은 저장소에 둠)

    // 개요 화면 - 이 제안에 올린 문서 목록. 없으면 빈 리스트 (쪽 수를 세기 전에 올린 파일은 DocumentUploader가 먼저 셈)
    public List<DocumentResponse> getDocuments(Long proposalId) {
        getProposalEntity(proposalId); // 없는 제안이면 404
        return documentRepository.findAllByProposalId(proposalId)
                .stream()
                .map(DocumentResponse::from)
                .toList();
    }

    /**
     * 개요 화면 - 문서 업로드. 같은 종류를 다시 올리면 줄을 새로 만들지 않고 버전만 올린다.
     * 확장자 검사(validateFile)와 쪽 수 세기는 DocumentUploader가 트랜잭션 전에 끝내고 pageCount로 넘김
     * (큰 파일을 여는 동안 DB 연결을 붙잡지 않게). 셀 수 없는 파일이면 pageCount는 null
     */
    @Transactional
    public DocumentResponse uploadDocument(Long proposalId, DocumentType type, MultipartFile file, Integer pageCount) {
        return record(lockProposal(proposalId), type, file.getOriginalFilename(), pageCount,
                version -> documentStorage.save(proposalId, type, version, file));
    }

    /**
     * 자료 올리기 - 업로드 완료. DocumentUploader가 확인해서 최종 키(storageKey)에 저장한 파일을 이 종류의 최신 버전으로 기록한다.
     * 키 모양·크기·쪽 수는 DocumentUploader가 트랜잭션 전에 확인함.
     * 같은 키로 완료를 두 번 불러도(응답이 끊겨 다시 부름, 동시에 두 번) 버전을 또 올리지 않고 그대로 돌려줌 —
     * 늘 있는 제안 줄을 먼저 잠가서, 처음 올리는 종류(잠글 문서 줄이 아직 없음)여도 두 요청이 차례로 판단함 (#175 지원 님 P1)
     */
    @Transactional
    public DocumentResponse completeUpload(Long proposalId, DocumentType type, String fileName, String storageKey,
                                           Integer pageCount) {
        Proposal proposal = lockProposal(proposalId);
        Optional<Document> same = documentRepository.findByProposalIdAndTypeForUpdate(proposalId, type)
                .filter(document -> storageKey.equals(document.getStorageKey()));
        if (same.isPresent()) {
            return DocumentResponse.from(same.get());
        }
        return record(proposal, type, fileName, pageCount, version -> storageKey);
    }

    // 그 제안의 이 종류 문서가 지금 이 키면 그 문서 (업로드 완료를 다시 부른 것인지 볼 때). 아니면 빈 Optional
    public Optional<DocumentResponse> findCurrent(Long proposalId, DocumentType type, String storageKey) {
        return documentRepository.findByProposalIdAndType(proposalId, type)
                .filter(document -> storageKey.equals(document.getStorageKey()))
                .map(DocumentResponse::from);
    }

    // 새 파일을 이 종류의 문서로 기록. 같은 종류가 있으면 줄을 새로 만들지 않고 버전만 올림
    // keyFor: 새 버전 번호 → 파일의 저장소 키 (multipart는 이때 저장하고, 업로드 완료는 이미 올라간 키)
    // proposal: 부르는 쪽이 먼저 잠근 제안 (lockProposal) — 처음 올리는 종류는 잠글 문서 줄이 없어서,
    // 두 요청이 같이 새 줄을 만들다 유일 제약(제안+종류)에 걸리지 않게 제안 줄로 차례를 세움
    private DocumentResponse record(Proposal proposal, DocumentType type, String originalName, Integer pageCount,
                                    IntFunction<String> keyFor) {
        Long proposalId = proposal.getId();
        // 줄을 잠그고 읽음 — 장표 그림 수 저장과 차례를 세워서 옛 그림이 저장소에 남지 않게 (DocumentRepository 주석)
        Optional<Document> found = documentRepository.findByProposalIdAndTypeForUpdate(proposalId, type);

        Document document;
        if (found.isPresent()) {
            // DB에서 꺼낸 객체라 값을 바꾸면 트랜잭션이 끝날 때 자동 저장됨 (save를 다시 부르지 않음)
            document = found.get();
            String previousKey = document.getStorageKey();
            SlidePreview previousPreview = previewOf(document); // 버전을 올리기 전에 꺼내 둠
            String storageKey = keyFor.apply(document.getVersion() + 1);
            document.replaceFile(originalName, storageKey);

            // 순서: 새 파일 저장 → DB 커밋 → 이전 파일 삭제. 이전 파일을 먼저 지우면 커밋이 실패했을 때 둘 다 잃음
            // 이전 키가 새 키와 같으면(같은 파일) 지우지 않음 — 지우면 방금 기록한 원본이 사라짐
            AfterCommit.run(() -> {
                if (!previousKey.equals(storageKey)) {
                    documentStorage.delete(previousKey);
                }
                deletePreviewImages(previousPreview);
            });
        } else {
            String storageKey = keyFor.apply(1);
            document = documentRepository.save(Document.uploaded(proposal, type, originalName, storageKey));
        }
        document.markExtracted(pageCount);
        proposal.touch(); // 내 제안 목록이 최근 작업순이라, 문서를 올린 제안이 위로 올라오게
        return DocumentResponse.from(document);
    }

    // 없는 제안이면 404 (업로드 주소를 주기 전에 확인)
    public void requireProposal(Long proposalId) {
        getProposalEntity(proposalId);
    }

    /**
     * 자료 올리기 화면 ✕ — 문서를 지움. 그 종류는 다시 "안 올림"이 되고, 다시 올리면 v1부터.
     * 다른 제안의 문서 번호면 없는 것처럼 404 (주소의 제안과 문서가 맞는지).
     * 파일은 커밋 뒤에 지움 (uploadDocument와 같은 순서: DB가 실패하면 파일은 남아 있게).
     * 엔진 발표 건이 있으면 제안에 표시 → 다음 분석이나 AI 추천(둘 다 EngineProjectLinker) 때 엔진에서도 비움
     * (ProposalRepository.markEngine*Removed — 그 칸만 바꾸는 쿼리)
     */
    @Transactional
    public void deleteDocument(Long proposalId, Long documentId) {
        Proposal proposal = lockProposal(proposalId); // 올리기와 같은 순서(제안 → 문서)로 잠가서 서로 기다리다 멈추지 않게
        Document document = documentRepository.findByIdForUpdate(documentId) // 잠그는 이유는 uploadDocument와 같음
                .filter(found -> found.getProposal().getId().equals(proposalId))
                .orElseThrow(() -> new BusinessException(ErrorCode.DOCUMENT_NOT_FOUND));
        String storageKey = document.getStorageKey();
        SlidePreview preview = previewOf(document);
        documentRepository.delete(document);
        proposal.touch(); // 아래 쿼리가 먼저 저장(flush)함. Proposal은 DynamicUpdate라 updatedAt만 씀
        switch (document.getType()) {
            case SLIDES -> proposalRepository.markEngineSlidesRemoved(proposalId);
            case RFP -> proposalRepository.markEngineRfpRemoved(proposalId);
            case PROPOSAL_DOC -> proposalRepository.markEngineProposalDocRemoved(proposalId);
        }
        AfterCommit.run(() -> {
            documentStorage.delete(storageKey);
            deletePreviewImages(preview);
        });
    }

    /**
     * 그 제안의 발표 자료와 장표 그림 정보 (그림을 만들 때 SlidePreviewQueue가 봄). 발표 자료를 안 올렸으면 빈 Optional.
     * 파일은 읽지 않음 — 읽고 바꾸는 일은 트랜잭션 밖에서
     */
    public Optional<SlidePreviewSource> findSlidePreviewSource(Long proposalId) {
        return documentRepository.findByProposalIdAndType(proposalId, DocumentType.SLIDES)
                .map(document -> new SlidePreviewSource(previewOf(document), document.getFileName(),
                        document.getStorageKey(), document.getPageCount()));
    }

    // 그 제안의 발표 자료에 만들어 둔 장표 그림 (스크립트 화면이 그림 주소를 만들 때 봄). 발표 자료를 안 올렸으면 빈 Optional
    public Optional<SlidePreview> findSlidePreview(Long proposalId) {
        return documentRepository.findByProposalIdAndType(proposalId, DocumentType.SLIDES)
                .map(DocumentService::previewOf);
    }

    /**
     * 만든 그림 수를 저장하고 true. 만드는 사이에 자료를 다시 올렸거나(버전이 다름) 지웠으면 저장하지 않고 false
     * → 부른 쪽이 방금 올린 그림을 지움. 확인과 저장은 쿼리 하나 (DocumentRepository.markPreviewReady)
     */
    @Transactional
    public boolean saveSlidePreview(Long documentId, int version, int pages) {
        return documentRepository.markPreviewReady(documentId, version, pages) == 1;
    }

    private static SlidePreview previewOf(Document document) {
        return new SlidePreview(document.getProposal().getId(), document.getId(), document.getVersion(),
                document.getPreviewPages());
    }

    // 만들어 둔 장표 그림을 지움 (자료를 지우거나 다시 올릴 때, 커밋 뒤). ObjectStorage.delete는 못 지워도 던지지 않음
    // ※ 그림을 만드는 도중이었으면 pages가 null이라 여기서는 지울 것이 없고, 만들던 쪽(SlidePreviewQueue)이 버전이 바뀐 것을 보고 지움
    private void deletePreviewImages(SlidePreview preview) {
        preview.keys().forEach(objectStorage::delete);
    }

    /**
     * 쪽 수를 세기 전에 올린 문서(PENDING) — 이 기능 전에 올린 파일. 없는 제안이면 404.
     * DocumentUploader가 이 목록의 파일을 트랜잭션 밖에서 세고 saveCount·saveCountFailed로 저장함
     */
    public List<UncountedDocument> findUncounted(Long proposalId) {
        getProposalEntity(proposalId);
        return documentRepository.findAllByProposalId(proposalId).stream()
                .filter(document -> document.getExtractStatus() == ExtractStatus.PENDING)
                .map(document -> new UncountedDocument(document.getId(), document.getVersion(),
                        document.getFileName(), document.getStorageKey()))
                .toList();
    }

    // 센 쪽 수를 저장. 세는 사이에 새 파일로 바뀌었으면(버전이 다름) 그 파일은 올릴 때 이미 셌으니 건드리지 않음
    @Transactional
    public void saveCount(Long documentId, int version, Integer pageCount) {
        findStillUncounted(documentId, version).ifPresent(document -> document.markExtracted(pageCount));
    }

    // 파일을 열지 못함 → FAILED("올리기 실패" 칩). 버전 확인은 saveCount와 같음
    @Transactional
    public void saveCountFailed(Long documentId, int version) {
        findStillUncounted(documentId, version).ifPresent(Document::markExtractFailed);
    }

    private Optional<Document> findStillUncounted(Long documentId, int version) {
        return documentRepository.findById(documentId)
                .filter(document -> document.getVersion() == version
                        && document.getExtractStatus() == ExtractStatus.PENDING);
    }

    /**
     * 그 제안에 올린 그 종류 문서의 최신 버전 번호만 (파일은 읽지 않음). 올린 적 없으면 빈 Optional.
     * 엔진에 이미 보낸 버전과 같으면 파일을 읽을 필요가 없어서, 버전을 먼저 보고 다를 때만 findLatestFile을 부름
     */
    public Optional<Integer> findLatestVersion(Long proposalId, DocumentType type) {
        return documentRepository.findByProposalIdAndType(proposalId, type)
                .map(Document::getVersion);
    }

    // 그 제안에 올린 그 종류 문서가 어느 파일인지 (문서 줄 번호 + 버전, 파일은 읽지 않음). 올린 적 없으면 빈 Optional
    public Optional<DocumentRef> findLatestRef(Long proposalId, DocumentType type) {
        return documentRepository.findByProposalIdAndType(proposalId, type)
                .map(document -> new DocumentRef(document.getId(), document.getVersion()));
    }

    /**
     * 그 제안에 올린 그 종류 문서의 최신 파일 (같은 종류는 한 줄이고 다시 올리면 버전만 올라가서, 그 한 줄이 최신).
     * 올린 적 없으면 빈 Optional. 엔진 발표 건에 발표 자료(SLIDES)를 보낼 때 씀 (안건 6 ②)
     * DB 줄만 읽고 파일은 DocumentStorage가 임시 파일로 받음 (300MB까지라 메모리에 올리지 않음). 받은 DocumentFile은 꼭 close로 지움.
     * 트랜잭션 없이 돎(NOT_SUPPORTED): 큰 파일을 받는 동안 DB 연결을 붙잡지 않게
     */
    @Transactional(propagation = Propagation.NOT_SUPPORTED)
    public Optional<DocumentFile> findLatestFile(Long proposalId, DocumentType type) {
        return documentRepository.findByProposalIdAndType(proposalId, type)
                .map(document -> {
                    DocumentTempFile content = documentStorage.readToTempFile(document.getStorageKey());
                    return new DocumentFile(document.getFileName(), document.getVersion(), content.path());
                });
    }

    // 올릴 수 있는 파일인지 검사. 문제가 있으면 예외를 던져서 업로드를 멈춘다 (DocumentUploader가 쪽 수를 세기 전에 부름)
    static void validateFile(DocumentType type, MultipartFile file) {
        if (file.isEmpty()) {
            throw new BusinessException(ErrorCode.DOCUMENT_INVALID_FORMAT);
        }

        validateFileName(type, file.getOriginalFilename());
    }

    // 이 종류로 올릴 수 있는 파일 이름(확장자)인지. 업로드 주소를 줄 때·완료할 때도 씀
    static void validateFileName(DocumentType type, String fileName) {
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

    // 제안 줄을 잠그고 읽음 (select ... for update). 문서 올리기·지우기는 늘 이것부터 → 같은 제안의 문서 일은 한 번에 하나씩
    private Proposal lockProposal(Long proposalId) {
        return proposalRepository.findByIdForUpdate(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
    }

    private Proposal getProposalEntity(Long proposalId) {
        return proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
    }
}
