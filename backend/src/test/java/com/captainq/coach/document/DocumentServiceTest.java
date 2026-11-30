package com.captainq.coach.document;

import com.captainq.coach.document.dto.DocumentResponse;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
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
    private final DocumentPageCounter documentPageCounter = mock(DocumentPageCounter.class);
    private final DocumentService service = new DocumentService(documentRepository, proposalRepository, documentStorage,
            documentPageCounter);

    private final Proposal proposal = mock(Proposal.class);

    @BeforeEach
    void setUp() {
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(documentRepository.save(any(Document.class))).thenAnswer(call -> call.getArgument(0));
        when(documentStorage.save(any(), any(), anyInt(), any())).thenAnswer(call -> "proposals/7/RFP/v" + call.getArgument(2) + ".pdf");
        when(documentPageCounter.count(any(), any())).thenReturn(42);
    }

    @Test
    void 처음_올리면_버전_1로_저장() {
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.RFP)).thenReturn(Optional.empty());

        DocumentResponse response = service.uploadDocument(7L, DocumentType.RFP, file("제안요청서.pdf"));

        assertThat(response.fileName()).isEqualTo("제안요청서.pdf");
        assertThat(response.version()).isEqualTo(1);
        assertThat(response.extractStatus()).isEqualTo(ExtractStatus.DONE); // 올릴 때 바로 쪽 수를 셈
        assertThat(response.pageCount()).isEqualTo(42);
        verify(documentStorage).save(eq(7L), eq(DocumentType.RFP), eq(1), any());
        verify(documentRepository).save(any(Document.class));
        verify(documentStorage, never()).delete(any()); // 처음 올릴 땐 지울 이전 파일이 없음
        verify(proposal).touch();
    }

    @Test
    void 같은_종류를_다시_올리면_줄을_늘리지_않고_버전만_올림() {
        Document existing = Document.uploaded(proposal, DocumentType.RFP, "예전.pdf", "proposals/7/RFP/v1.pdf");
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.RFP)).thenReturn(Optional.of(existing));

        DocumentResponse response = service.uploadDocument(7L, DocumentType.RFP, file("새거.PDF"));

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
            service.uploadDocument(7L, DocumentType.RFP, file("새거.pdf"));

            verify(documentStorage, never()).delete(any()); // 아직 커밋 전이라 지우지 않음 (롤백되면 그대로 남음)

            TransactionSynchronizationManager.getSynchronizations().forEach(TransactionSynchronization::afterCommit);
            verify(documentStorage).delete("proposals/7/RFP/v1.pdf");
        } finally {
            TransactionSynchronizationManager.clearSynchronization();
        }
    }

    @Test
    void 종류에_맞지_않는_확장자는_저장하지_않고_거절() {
        // 발표 자료는 pdf·pptx만. docx는 RFP·제안서에서만 허용
        assertInvalidFormat(DocumentType.SLIDES, file("발표.docx"));
        assertInvalidFormat(DocumentType.RFP, file("virus.exe"));
        assertInvalidFormat(DocumentType.RFP, new MockMultipartFile("file", "빈파일.pdf", "application/pdf", new byte[0]));

        verify(documentStorage, never()).save(any(), any(), anyInt(), any());
    }

    @Test
    void 열지_못하는_파일은_저장하지_않고_거절해서_이전_파일이_남음() {
        Document existing = Document.uploaded(proposal, DocumentType.RFP, "예전.pdf", "proposals/7/RFP/v1.pdf");
        existing.markExtracted(10);
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.RFP)).thenReturn(Optional.of(existing));
        when(documentPageCounter.count(eq("망가짐.pdf"), any())).thenThrow(new BusinessException(ErrorCode.DOCUMENT_BROKEN));

        assertThatThrownBy(() -> service.uploadDocument(7L, DocumentType.RFP, file("망가짐.pdf")))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_BROKEN);

        verify(documentStorage, never()).save(any(), any(), anyInt(), any());
        assertThat(existing.getVersion()).isEqualTo(1);
        assertThat(existing.getPageCount()).isEqualTo(10);
    }

    @Test
    void 목록을_볼_때_예전에_올린_파일은_한_번_세서_완료나_실패로_바꿈() {
        Document counted = Document.uploaded(proposal, DocumentType.SLIDES, "발표.pptx", "proposals/7/SLIDES/v1.pptx");
        Document broken = Document.uploaded(proposal, DocumentType.RFP, "망가짐.pdf", "proposals/7/RFP/v1.pdf");
        Document unreadable = Document.uploaded(proposal, DocumentType.PROPOSAL_DOC, "제안서.pdf", "proposals/7/PROPOSAL_DOC/v1.pdf");
        when(documentRepository.findAllByProposalId(7L)).thenReturn(List.of(counted, broken, unreadable));
        when(documentStorage.read("proposals/7/SLIDES/v1.pptx")).thenReturn(new byte[]{1});
        when(documentStorage.read("proposals/7/RFP/v1.pdf")).thenReturn(new byte[]{2});
        when(documentStorage.read("proposals/7/PROPOSAL_DOC/v1.pdf"))
                .thenThrow(new BusinessException(ErrorCode.DOCUMENT_READ_FAILED));
        when(documentPageCounter.count("발표.pptx", new byte[]{1})).thenReturn(18);
        when(documentPageCounter.count("망가짐.pdf", new byte[]{2})).thenThrow(new BusinessException(ErrorCode.DOCUMENT_BROKEN));

        List<DocumentResponse> documents = service.getDocuments(7L);

        assertThat(documents).extracting(DocumentResponse::extractStatus)
                .containsExactly(ExtractStatus.DONE, ExtractStatus.FAILED, ExtractStatus.PENDING); // 저장소에서 못 읽으면 다음에 다시
        assertThat(documents.getFirst().pageCount()).isEqualTo(18);
    }

    @Test
    void 이미_센_파일은_목록을_볼_때_다시_읽지_않음() {
        Document done = Document.uploaded(proposal, DocumentType.SLIDES, "발표.pptx", "proposals/7/SLIDES/v1.pptx");
        done.markExtracted(18);
        when(documentRepository.findAllByProposalId(7L)).thenReturn(List.of(done));

        service.getDocuments(7L);

        verify(documentStorage, never()).read(any());
    }

    @Test
    void 없는_제안이면_404() {
        when(proposalRepository.findById(99L)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> service.uploadDocument(99L, DocumentType.RFP, file("a.pdf")))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);
    }

    private void assertInvalidFormat(DocumentType type, MockMultipartFile file) {
        assertThatThrownBy(() -> service.uploadDocument(7L, type, file))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_INVALID_FORMAT);
    }

    private MockMultipartFile file(String name) {
        return new MockMultipartFile("file", name, "application/octet-stream", "내용".getBytes());
    }

    @Test
    void 최신_파일_올린_적_있으면_파일_이름_버전_내용을_돌려줌() {
        Document slides = Document.uploaded(proposal, DocumentType.SLIDES, "발표자료.pptx", "proposals/7/SLIDES/v1.pptx");
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slides));
        when(documentStorage.read("proposals/7/SLIDES/v1.pptx")).thenReturn(new byte[]{1, 2});

        Optional<DocumentFile> file = service.findLatestFile(7L, DocumentType.SLIDES);

        assertThat(file).hasValueSatisfying(found -> {
            assertThat(found.fileName()).isEqualTo("발표자료.pptx");
            assertThat(found.version()).isEqualTo(1);
            assertThat(found.content()).isEqualTo(new byte[]{1, 2});
        });
    }

    @Test
    void 최신_파일_올린_적_없으면_빈_값이고_파일을_읽지_않음() {
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.SLIDES)).thenReturn(Optional.empty());

        assertThat(service.findLatestFile(7L, DocumentType.SLIDES)).isEmpty();
        verify(documentStorage, never()).read(any());
    }

    @Test
    void 최신_버전은_파일을_읽지_않고_DB_줄의_버전만_돌려줌() {
        Document slides = Document.uploaded(proposal, DocumentType.SLIDES, "발표자료.pptx", "proposals/7/SLIDES/v1.pptx");
        when(documentRepository.findByProposalIdAndType(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slides));

        assertThat(service.findLatestVersion(7L, DocumentType.SLIDES)).contains(1);
        verify(documentStorage, never()).read(any());
    }
}
