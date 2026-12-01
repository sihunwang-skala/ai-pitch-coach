package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.junit.jupiter.api.Test;
import com.captainq.coach.document.dto.DocumentCompleteRequest;
import com.captainq.coach.document.dto.DocumentUploadRequest;
import com.captainq.coach.document.dto.DocumentUploadResponse;
import com.captainq.coach.global.storage.PresignedUpload;
import org.springframework.mock.web.MockMultipartFile;

import java.time.Instant;
import java.util.Map;
import java.util.Optional;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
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

    // ── 업로드 주소 → 브라우저가 S3에 직접 PUT → 업로드 완료 ──

    private static final String KEY = "proposals/7/RFP/0f8c1a2b-0000-4000-8000-000000000001.pdf";

    @Test
    void 업로드_주소_형식_크기를_먼저_보고_발급() {
        when(documentStorage.newUploadKey(7L, DocumentType.RFP, "공고문.pdf")).thenReturn(KEY);
        when(documentStorage.createUploadUrl(KEY, 1000L)).thenReturn(
                new PresignedUpload("https://s3/put", Map.of("Content-Type", "application/pdf"), Instant.now()));

        DocumentUploadResponse response = uploader.requestUpload(7L,
                new DocumentUploadRequest(DocumentType.RFP, "공고문.pdf", 1000L));

        assertThat(response.uploadKey()).isEqualTo(KEY);
        assertThat(response.uploadUrl()).isEqualTo("https://s3/put");
        verify(documentService).requireProposal(7L);
        verify(documentService, never()).completeUpload(anyLong(), any(), any(), any(), any()); // DB에는 아직 안 씀
    }

    @Test
    void 업로드_주소_형식이_틀리거나_너무_크면_주소를_주지_않음() {
        assertThatThrownBy(() -> uploader.requestUpload(7L,
                new DocumentUploadRequest(DocumentType.SLIDES, "발표.hwp", 1000L)))
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_INVALID_FORMAT);
        assertThatThrownBy(() -> uploader.requestUpload(7L,
                new DocumentUploadRequest(DocumentType.RFP, "큰.pdf", DocumentStorage.MAX_SIZE_BYTES + 1)))
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_TOO_LARGE);
        verify(documentStorage, never()).createUploadUrl(any(), anyLong());
    }

    @Test
    void 업로드_완료_저장소에서_확인하고_쪽_수를_세서_기록() {
        when(documentStorage.isUploadKey(7L, DocumentType.RFP, "공고문.pdf", KEY)).thenReturn(true);
        when(documentStorage.findSize(KEY)).thenReturn(Optional.of(1000L));
        when(documentStorage.read(KEY)).thenReturn(new byte[]{1});
        when(documentPageCounter.count("공고문.pdf", new byte[]{1})).thenReturn(12);

        uploader.completeUpload(7L, new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", KEY));

        verify(documentService).completeUpload(7L, DocumentType.RFP, "공고문.pdf", KEY, 12);
        verify(slidePreviewQueue, never()).request(any());
    }

    @Test
    void 업로드_완료_우리가_발급한_키가_아니면_거절() {
        String other = "proposals/8/RFP/0f8c1a2b-0000-4000-8000-000000000001.pdf"; // 다른 제안의 파일
        when(documentStorage.isUploadKey(7L, DocumentType.RFP, "공고문.pdf", other)).thenReturn(false);

        assertThatThrownBy(() -> uploader.completeUpload(7L,
                new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", other)))
                .extracting("errorCode").isEqualTo(ErrorCode.INVALID_INPUT);
        verify(documentStorage, never()).read(any());
    }

    @Test
    void 업로드_완료_아직_안_올라갔으면_DOCUMENT_UPLOAD_INCOMPLETE() {
        when(documentStorage.isUploadKey(7L, DocumentType.RFP, "공고문.pdf", KEY)).thenReturn(true);
        when(documentStorage.findSize(KEY)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> uploader.completeUpload(7L,
                new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", KEY)))
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_UPLOAD_INCOMPLETE);
    }

    @Test
    void 업로드_완료_너무_크거나_못_여는_파일은_저장소에서_지우고_거절() {
        when(documentStorage.isUploadKey(7L, DocumentType.RFP, "공고문.pdf", KEY)).thenReturn(true);
        when(documentStorage.findSize(KEY)).thenReturn(Optional.of(DocumentStorage.MAX_SIZE_BYTES + 1));
        assertThatThrownBy(() -> uploader.completeUpload(7L,
                new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", KEY)))
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_TOO_LARGE);

        when(documentStorage.findSize(KEY)).thenReturn(Optional.of(1000L));
        when(documentStorage.read(KEY)).thenReturn(new byte[]{1});
        when(documentPageCounter.count("공고문.pdf", new byte[]{1}))
                .thenThrow(new BusinessException(ErrorCode.DOCUMENT_BROKEN));
        assertThatThrownBy(() -> uploader.completeUpload(7L,
                new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", KEY)))
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_BROKEN);

        verify(documentStorage, org.mockito.Mockito.times(2)).delete(KEY);
        verify(documentService, never()).completeUpload(anyLong(), any(), any(), any(), any());
    }

    @Test
    void 업로드_완료_발표_자료는_기록한_뒤_장표_그림을_줄_세움() {
        String key = "proposals/7/SLIDES/0f8c1a2b-0000-4000-8000-000000000001.pptx";
        when(documentStorage.isUploadKey(7L, DocumentType.SLIDES, "발표.pptx", key)).thenReturn(true);
        when(documentStorage.findSize(key)).thenReturn(Optional.of(1000L));
        when(documentStorage.read(key)).thenReturn(new byte[]{1});

        uploader.completeUpload(7L, new DocumentCompleteRequest(DocumentType.SLIDES, "발표.pptx", key));

        var order = inOrder(documentService, slidePreviewQueue);
        order.verify(documentService).completeUpload(eq(7L), eq(DocumentType.SLIDES), eq("발표.pptx"), eq(key), any());
        order.verify(slidePreviewQueue).request(7L);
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
