package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockMultipartFile;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class DocumentUploaderTest {

    private final DocumentService documentService = mock(DocumentService.class);
    private final DocumentStorage documentStorage = mock(DocumentStorage.class);
    private final DocumentPageCounter documentPageCounter = mock(DocumentPageCounter.class);
    private final SlidePreviewQueue slidePreviewQueue = mock(SlidePreviewQueue.class);
    private final DocumentUploader uploader = new DocumentUploader(documentService, documentStorage, documentPageCounter,
            slidePreviewQueue);

    @Test
    void 쪽_수를_먼저_세고_그_값으로_저장() {
        MockMultipartFile file = file("제안요청서.pdf");
        when(documentPageCounter.count(eq("제안요청서.pdf"), any())).thenReturn(48);

        uploader.uploadDocument(7L, DocumentType.RFP, file);

        var order = inOrder(documentPageCounter, documentService);
        order.verify(documentPageCounter).count(eq("제안요청서.pdf"), any());
        order.verify(documentService).uploadDocument(7L, DocumentType.RFP, file, 48);
        verify(slidePreviewQueue, never()).request(any()); // 장표 그림은 발표 자료만
    }

    @Test
    void 발표_자료는_저장한_뒤에_장표_그림_만들기를_줄_세움() {
        MockMultipartFile file = file("발표.pptx");
        when(documentPageCounter.count(eq("발표.pptx"), any())).thenReturn(9);

        uploader.uploadDocument(7L, DocumentType.SLIDES, file);

        var order = inOrder(documentService, slidePreviewQueue);
        order.verify(documentService).uploadDocument(7L, DocumentType.SLIDES, file, 9);
        order.verify(slidePreviewQueue).request(7L);
    }

    @Test
    void 열지_못하는_파일은_저장하지_않고_거절해서_이전_파일이_남음() {
        when(documentPageCounter.count(eq("망가짐.pdf"), any())).thenThrow(new BusinessException(ErrorCode.DOCUMENT_BROKEN));

        assertThatThrownBy(() -> uploader.uploadDocument(7L, DocumentType.RFP, file("망가짐.pdf")))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_BROKEN);

        verify(documentService, never()).uploadDocument(anyLong(), any(), any(), any());
    }

    @Test
    void 종류에_맞지_않는_확장자는_세지도_저장하지도_않고_거절() {
        // 발표 자료는 pdf·pptx만. docx는 RFP·제안서에서만 허용
        assertInvalidFormat(DocumentType.SLIDES, file("발표.docx"));
        assertInvalidFormat(DocumentType.RFP, file("virus.exe"));
        assertInvalidFormat(DocumentType.RFP, new MockMultipartFile("file", "빈파일.pdf", "application/pdf", new byte[0]));

        verify(documentPageCounter, never()).count(any(), any());
        verify(documentService, never()).uploadDocument(anyLong(), any(), any(), any());
    }

    @Test
    void 목록을_볼_때_예전에_올린_파일은_한_번_세서_완료나_실패로_바꿈() {
        when(documentService.findUncounted(7L)).thenReturn(List.of(
                new UncountedDocument(1L, 1, "발표.pptx", "proposals/7/SLIDES/v1.pptx"),
                new UncountedDocument(2L, 1, "망가짐.pdf", "proposals/7/RFP/v1.pdf"),
                new UncountedDocument(3L, 2, "제안서.pdf", "proposals/7/PROPOSAL_DOC/v2.pdf")));
        when(documentStorage.read("proposals/7/SLIDES/v1.pptx")).thenReturn(new byte[]{1});
        when(documentStorage.read("proposals/7/RFP/v1.pdf")).thenReturn(new byte[]{2});
        when(documentStorage.read("proposals/7/PROPOSAL_DOC/v2.pdf"))
                .thenThrow(new BusinessException(ErrorCode.DOCUMENT_READ_FAILED));
        when(documentPageCounter.count("발표.pptx", new byte[]{1})).thenReturn(18);
        when(documentPageCounter.count("망가짐.pdf", new byte[]{2})).thenThrow(new BusinessException(ErrorCode.DOCUMENT_BROKEN));

        uploader.getDocuments(7L);

        verify(documentService).saveCount(1L, 1, 18);
        verify(documentService).saveCountFailed(2L, 1);
        // 저장소에서 못 읽으면 파일 문제가 아닐 수 있어 PENDING 그대로 (다음에 다시 셈)
        verify(documentService, never()).saveCount(eq(3L), anyInt(), any());
        verify(documentService, never()).saveCountFailed(eq(3L), anyInt());
        verify(documentService).getDocuments(7L);
    }

    @Test
    void 셀_파일이_없으면_저장소를_읽지_않음() {
        when(documentService.findUncounted(7L)).thenReturn(List.of());

        uploader.getDocuments(7L);

        verify(documentStorage, never()).read(any());
        verify(documentService).getDocuments(7L);
    }

    private void assertInvalidFormat(DocumentType type, MockMultipartFile file) {
        assertThatThrownBy(() -> uploader.uploadDocument(7L, type, file))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_INVALID_FORMAT);
    }

    private MockMultipartFile file(String name) {
        return new MockMultipartFile("file", name, "application/octet-stream", "내용".getBytes());
    }
}
