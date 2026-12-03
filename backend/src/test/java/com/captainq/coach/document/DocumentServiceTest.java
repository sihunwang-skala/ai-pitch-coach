package com.captainq.coach.document;

import com.captainq.coach.document.dto.DocumentResponse;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.InOrder;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class DocumentServiceTest {

    private final DocumentRepository documentRepository = mock(DocumentRepository.class);
    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final DocumentStorage documentStorage = mock(DocumentStorage.class);
    private final ObjectStorage objectStorage = mock(ObjectStorage.class);
    private final DocumentService service = new DocumentService(documentRepository, proposalRepository, documentStorage,
            objectStorage);

    private final Proposal proposal = mock(Proposal.class);

    @BeforeEach
    void setUp() {
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(proposalRepository.findByIdForUpdate(7L)).thenReturn(Optional.of(proposal)); // 올리기·지우기는 제안 줄부터 잠금
        when(proposal.getId()).thenReturn(7L);
        when(documentRepository.save(any(Document.class))).thenAnswer(call -> call.getArgument(0));
        // 잠그고 읽는 쿼리는 여기서는 그냥 읽는 것과 같게 (잠금 자체는 SlidePreviewSaveTest가 실제 DB로 확인)
        when(documentRepository.findByProposalIdAndTypeForUpdate(any(), any())).thenAnswer(call ->
                documentRepository.findByProposalIdAndType(call.getArgument(0), call.getArgument(1)));
        when(documentRepository.findByIdForUpdate(any())).thenAnswer(call ->
                documentRepository.findById(call.getArgument(0)));
        when(documentStorage.save(any(), any(), anyInt(), any())).thenAnswer(call -> "proposals/7/RFP/v" + call.getArgument(2) + ".pdf");
    }

    @Test
    void 처음_올리면_버전_1로_저장() {
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.RFP)).thenReturn(Optional.empty());

        DocumentResponse response = service.uploadDocument(7L, DocumentType.RFP, file("제안요청서.pdf"), 42);

        assertThat(response.fileName()).isEqualTo("제안요청서.pdf");
        assertThat(response.version()).isEqualTo(1);
        assertThat(response.extractStatus()).isEqualTo(ExtractStatus.DONE); // DocumentUploader가 센 쪽 수를 받아 바로 완료
        assertThat(response.pageCount()).isEqualTo(42);
        verify(documentStorage).save(eq(7L), eq(DocumentType.RFP), eq(1), any());
        verify(documentRepository).save(any(Document.class));
        verify(documentStorage, never()).delete(any()); // 처음 올릴 땐 지울 이전 파일이 없음
        verify(proposal).touch();
    }

    @Test
    void 업로드_완료_확인한_최종_키로_버전을_올리고_이전_파일은_커밋_뒤에_지움() {
        Document existing = Document.uploaded(proposal, DocumentType.RFP, "예전.pdf", "proposals/7/RFP/v1.pdf");
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.RFP)).thenReturn(Optional.of(existing));
        String key = "proposals/7/RFP/0f8c1a2b-0000-4000-8000-000000000001/original.hwp";

        DocumentResponse response = service.completeUpload(7L, DocumentType.RFP, "공고문.hwp", key, null);

        assertThat(response.version()).isEqualTo(2);
        assertThat(response.fileName()).isEqualTo("공고문.hwp");
        assertThat(existing.getStorageKey()).isEqualTo(key);
        verify(proposalRepository).findByIdForUpdate(7L); // 제안 줄부터 잠금 (P1)
        verify(documentStorage, never()).save(any(), any(), anyInt(), any()); // 파일은 이미 저장소에 있음
        verify(documentStorage).delete("proposals/7/RFP/v1.pdf"); // 트랜잭션 밖이라 바로 (AfterCommit)
    }

    @Test
    void 업로드_완료를_같은_키로_두_번_불러도_버전을_또_올리지_않음() {
        String key = "proposals/7/RFP/0f8c1a2b-0000-4000-8000-000000000001/original.pdf";
        Document existing = Document.uploaded(proposal, DocumentType.RFP, "공고문.pdf", key);
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.RFP)).thenReturn(Optional.of(existing));

        DocumentResponse response = service.completeUpload(7L, DocumentType.RFP, "공고문.pdf", key, 3);

        assertThat(response.version()).isEqualTo(1);
        verify(documentStorage, never()).delete(any());
        verify(proposal, never()).touch();
    }

    @Test
    void RFP_제안서는_hwp_hwpx도_받고_발표_자료는_안_받음() {
        DocumentService.validateFileName(DocumentType.RFP, "공고문.HWP");
        DocumentService.validateFileName(DocumentType.PROPOSAL_DOC, "제안서.hwpx");
        assertThatThrownBy(() -> DocumentService.validateFileName(DocumentType.SLIDES, "발표.hwp"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_INVALID_FORMAT);
    }

    @Test
    void 같은_종류를_다시_올리면_줄을_늘리지_않고_버전만_올림() {
        Document existing = Document.uploaded(proposal, DocumentType.RFP, "예전.pdf", "proposals/7/RFP/v1.pdf");
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.RFP)).thenReturn(Optional.of(existing));

        DocumentResponse response = service.uploadDocument(7L, DocumentType.RFP, file("새거.PDF"), 42);

        assertThat(response.fileName()).isEqualTo("새거.PDF");
        assertThat(response.version()).isEqualTo(2);
        assertThat(existing.getStorageKey()).isEqualTo("proposals/7/RFP/v2.pdf");
        assertThat(response.extractStatus()).isEqualTo(ExtractStatus.DONE);
        assertThat(response.pageCount()).isEqualTo(42);
        verify(documentRepository, never()).save(any(Document.class));
        verify(proposal).touch();

        // 새 파일 저장 → 이전 파일 삭제 순서
        InOrder order = inOrder(documentStorage);
        order.verify(documentStorage).save(eq(7L), eq(DocumentType.RFP), eq(2), any());
        order.verify(documentStorage).delete("proposals/7/RFP/v1.pdf");
    }

    @Test
    void 이전_파일은_커밋된_뒤에만_지움() {
        Document existing = Document.uploaded(proposal, DocumentType.RFP, "예전.pdf", "proposals/7/RFP/v1.pdf");
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.RFP)).thenReturn(Optional.of(existing));

        TransactionSynchronizationManager.initSynchronization(); // 트랜잭션 안에서 불린 상황을 흉내 냄
        try {
            service.uploadDocument(7L, DocumentType.RFP, file("새거.pdf"), 42);

            verify(documentStorage, never()).delete(any()); // 아직 커밋 전이라 지우지 않음 (롤백되면 그대로 남음)

            TransactionSynchronizationManager.getSynchronizations().forEach(TransactionSynchronization::afterCommit);
            verify(documentStorage).delete("proposals/7/RFP/v1.pdf");
        } finally {
            TransactionSynchronizationManager.clearSynchronization();
        }
    }

    // ── 지우기 (자료 올리기 ✕) ──

    @Test
    void 지우면_줄을_지우고_엔진에_보낸_표시를_하고_파일은_커밋_뒤에_지움() {
        when(proposal.getId()).thenReturn(7L);
        Document slides = Document.uploaded(proposal, DocumentType.SLIDES, "발표자료.pptx", "proposals/7/SLIDES/v2.pptx");
        when(documentRepository.findById(5L)).thenReturn(Optional.of(slides));

        TransactionSynchronizationManager.initSynchronization(); // 트랜잭션 안에서 불린 상황을 흉내 냄
        try {
            service.deleteDocument(7L, 5L);

            verify(documentRepository).delete(slides);
            verify(proposalRepository).markEngineSlidesRemoved(7L); // 다음 분석·AI 추천 때 엔진에서도 비우게 (그 칸만 바꾸는 쿼리)
            verify(proposal).touch();
            verify(documentStorage, never()).delete(any()); // 커밋 전 (롤백되면 파일은 그대로)

            TransactionSynchronizationManager.getSynchronizations().forEach(TransactionSynchronization::afterCommit);
            verify(documentStorage).delete("proposals/7/SLIDES/v2.pptx");
        } finally {
            TransactionSynchronizationManager.clearSynchronization();
        }
    }

    @Test
    void 다른_제안의_문서를_지우려면_404() { // 주소의 제안과 문서가 안 맞음
        Proposal other = mock(Proposal.class);
        when(other.getId()).thenReturn(8L);
        Document otherRfp = Document.uploaded(other, DocumentType.RFP, "남의것.pdf", "proposals/8/RFP/v1.pdf");
        when(documentRepository.findById(5L)).thenReturn(Optional.of(otherRfp));

        assertThatThrownBy(() -> service.deleteDocument(7L, 5L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_NOT_FOUND);
        verify(documentRepository, never()).delete(any(Document.class));
    }

    @Test
    void 없는_문서를_지우려면_404() {
        when(documentRepository.findById(5L)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.deleteDocument(7L, 5L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_NOT_FOUND);
    }

    @Test
    void 없는_제안이면_404() {
        when(proposalRepository.findById(99L)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.uploadDocument(99L, DocumentType.RFP, file("a.pdf"), 42))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);
    }

    // ── 장표 그림 (SlidePreview) ──

    @Test
    void 발표_자료를_다시_올리면_그림_수를_비우고_옛_그림은_커밋_뒤에_지움() {
        when(proposal.getId()).thenReturn(7L);
        Document slides = Document.uploaded(proposal, DocumentType.SLIDES, "발표.pptx", "proposals/7/SLIDES/v1.pptx");
        slides.markPreviewReady(2);
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slides));

        TransactionSynchronizationManager.initSynchronization();
        try {
            service.uploadDocument(7L, DocumentType.SLIDES, file("새 발표.pptx"), 3);

            assertThat(slides.getPreviewPages()).isNull(); // 새 파일의 그림은 아직 없음
            verify(objectStorage, never()).delete(any());

            TransactionSynchronizationManager.getSynchronizations().forEach(TransactionSynchronization::afterCommit);
            verify(objectStorage).delete("slides/7/null-v1/1.jpg"); // 문서 번호는 DB가 매겨서 여기서는 null
            verify(objectStorage).delete("slides/7/null-v1/2.jpg");
        } finally {
            TransactionSynchronizationManager.clearSynchronization();
        }
    }

    @Test
    void 발표_자료를_지우면_그림도_지움_그림이_없으면_아무것도_안_지움() {
        when(proposal.getId()).thenReturn(7L);
        Document slides = Document.uploaded(proposal, DocumentType.SLIDES, "발표.pptx", "proposals/7/SLIDES/v1.pptx");
        slides.markPreviewReady(1);
        Document rfp = Document.uploaded(proposal, DocumentType.RFP, "rfp.pdf", "proposals/7/RFP/v1.pdf");
        when(documentRepository.findById(5L)).thenReturn(Optional.of(slides));
        when(documentRepository.findById(6L)).thenReturn(Optional.of(rfp));

        service.deleteDocument(7L, 6L);
        verify(objectStorage, never()).delete(any());

        service.deleteDocument(7L, 5L);
        verify(objectStorage).delete("slides/7/null-v1/1.jpg");
    }

    @Test
    void 그림_수는_조건부_쿼리_하나로_저장하고_바뀐_줄이_없으면_false() { // 실제 DB 동작은 SlidePreviewSaveTest
        when(documentRepository.markPreviewReady(5L, 1, 4)).thenReturn(1);
        when(documentRepository.markPreviewReady(5L, 2, 4)).thenReturn(0); // 버전이 다르거나 지워짐

        assertThat(service.saveSlidePreview(5L, 1, 4)).isTrue();
        assertThat(service.saveSlidePreview(5L, 2, 4)).isFalse();
        verify(documentRepository, never()).findById(any()); // 엔티티를 읽어 고치지 않음 (모든 칸을 다시 쓰게 됨)
    }

    @Test
    void 그림을_만들_자료는_발표_자료만_파일을_읽지_않고() {
        when(proposal.getId()).thenReturn(7L);
        Document slides = Document.uploaded(proposal, DocumentType.SLIDES, "발표.pptx", "proposals/7/SLIDES/v1.pptx");
        slides.markExtracted(12);
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slides));

        assertThat(service.findSlidePreviewSource(7L)).hasValueSatisfying(source -> {
            assertThat(source.fileName()).isEqualTo("발표.pptx");
            assertThat(source.storageKey()).isEqualTo("proposals/7/SLIDES/v1.pptx");
            assertThat(source.pageCount()).isEqualTo(12);
            assertThat(source.preview().pages()).isNull();
            assertThat(source.preview().key(3)).isEqualTo("slides/7/null-v1/3.jpg");
        });
        verify(documentStorage, never()).readToTempFile(any());
    }

    private MockMultipartFile file(String name) {
        return new MockMultipartFile("file", name, "application/octet-stream", "내용".getBytes());
    }

    @Test
    void 쪽_수를_세지_않은_문서만_세는_데_필요한_값으로() {
        Document pending = Document.uploaded(proposal, DocumentType.SLIDES, "발표.pptx", "proposals/7/SLIDES/v1.pptx");
        Document done = Document.uploaded(proposal, DocumentType.RFP, "rfp.pdf", "proposals/7/RFP/v1.pdf");
        done.markExtracted(3);
        when(documentRepository.findAllByProposalId(7L)).thenReturn(List.of(pending, done));

        assertThat(service.findUncounted(7L))
                .containsExactly(new UncountedDocument(null, 1, "발표.pptx", "proposals/7/SLIDES/v1.pptx"));
    }

    @Test
    void 센_쪽_수는_그사이_새_파일로_바뀌지_않았을_때만_저장() {
        Document pending = Document.uploaded(proposal, DocumentType.SLIDES, "발표.pptx", "proposals/7/SLIDES/v1.pptx");
        Document replaced = Document.uploaded(proposal, DocumentType.RFP, "예전.pdf", "proposals/7/RFP/v1.pdf");
        replaced.replaceFile("새거.pdf", "proposals/7/RFP/v2.pdf"); // 세는 사이에 다시 올림 → 버전 2
        replaced.markExtracted(9); // 새 파일은 올릴 때 이미 셈
        when(documentRepository.findById(1L)).thenReturn(Optional.of(pending));
        when(documentRepository.findById(2L)).thenReturn(Optional.of(replaced));

        service.saveCount(1L, 1, 18);
        service.saveCountFailed(2L, 1); // 버전 1을 셌던 결과라 버림

        assertThat(pending.getExtractStatus()).isEqualTo(ExtractStatus.DONE);
        assertThat(pending.getPageCount()).isEqualTo(18);
        assertThat(replaced.getExtractStatus()).isEqualTo(ExtractStatus.DONE);
        assertThat(replaced.getPageCount()).isEqualTo(9);
    }

    @Test
    void 최신_파일_올린_적_있으면_파일_이름_버전_임시_파일을_돌려주고_close하면_지움(
            @org.junit.jupiter.api.io.TempDir java.nio.file.Path dir) throws Exception {
        Document slides = Document.uploaded(proposal, DocumentType.SLIDES, "발표자료.pptx", "proposals/7/SLIDES/v1.pptx");
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slides));
        java.nio.file.Path temp = java.nio.file.Files.write(dir.resolve("document-1.pptx"), new byte[]{1, 2});
        when(documentStorage.readToTempFile("proposals/7/SLIDES/v1.pptx")).thenReturn(new DocumentTempFile(temp));

        Optional<DocumentFile> file = service.findLatestFile(7L, DocumentType.SLIDES);

        assertThat(file).hasValueSatisfying(found -> {
            assertThat(found.fileName()).isEqualTo("발표자료.pptx");
            assertThat(found.version()).isEqualTo(1);
            assertThat(found.path()).hasBinaryContent(new byte[]{1, 2});
        });
        file.get().close(); // 쓰는 쪽이 다 쓰면 닫음 → 임시 파일이 지워짐
        assertThat(temp).doesNotExist();
    }

    @Test
    void 최신_파일_올린_적_없으면_빈_값이고_파일을_읽지_않음() {
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.SLIDES)).thenReturn(Optional.empty());

        assertThat(service.findLatestFile(7L, DocumentType.SLIDES)).isEmpty();
        verify(documentStorage, never()).readToTempFile(any());
    }

    @Test
    void 최신_버전은_파일을_읽지_않고_DB_줄의_버전만_돌려줌() {
        Document slides = Document.uploaded(proposal, DocumentType.SLIDES, "발표자료.pptx", "proposals/7/SLIDES/v1.pptx");
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slides));

        assertThat(service.findLatestVersion(7L, DocumentType.SLIDES)).contains(1);
        verify(documentStorage, never()).readToTempFile(any());
    }
}
