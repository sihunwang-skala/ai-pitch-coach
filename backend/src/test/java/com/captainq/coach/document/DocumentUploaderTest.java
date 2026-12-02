package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.junit.jupiter.api.Test;
import com.captainq.coach.document.dto.DocumentCompleteRequest;
import com.captainq.coach.document.dto.DocumentResponse;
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

    private static final String KEY = "proposals/staging/7/RFP/0f8c1a2b-0000-4000-8000-000000000001.pdf";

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

    private static final String VERIFIED = "proposals/7/RFP/0f8c1a2b-0000-4000-8000-000000000001/original.pdf";

    private void uploaded(String key, String verified, String fileName, DocumentType type) {
        when(documentStorage.isUploadKey(7L, type, fileName, key)).thenReturn(true);
        when(documentStorage.verifiedKeyOf(key)).thenReturn(verified);
        when(documentService.findCurrent(7L, type, verified)).thenReturn(Optional.empty());
        when(documentStorage.findSize(key)).thenReturn(Optional.of(1000L));
        when(documentStorage.read(key)).thenReturn(new byte[]{1});
        when(documentStorage.putVerified(verified, new byte[]{1})).thenReturn(true);
    }

    @Test
    void 업로드_완료_확인한_내용을_최종_키에_저장하고_그_키로_기록한_뒤_업로드용_키를_지움() {
        uploaded(KEY, VERIFIED, "공고문.pdf", DocumentType.RFP);
        when(documentPageCounter.count("공고문.pdf", new byte[]{1})).thenReturn(12);

        uploader.completeUpload(7L, new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", KEY));

        var order = inOrder(documentStorage, documentService);
        order.verify(documentStorage).putVerified(VERIFIED, new byte[]{1}); // 센 그 내용 그대로
        order.verify(documentService).completeUpload(7L, DocumentType.RFP, "공고문.pdf", VERIFIED, 12);
        order.verify(documentStorage).delete(KEY);
        verify(slidePreviewQueue, never()).request(any());
    }

    @Test
    void 업로드_완료_이미_기록된_업로드면_확인_없이_그_문서() {
        when(documentStorage.isUploadKey(7L, DocumentType.RFP, "공고문.pdf", KEY)).thenReturn(true);
        when(documentStorage.verifiedKeyOf(KEY)).thenReturn(VERIFIED);
        DocumentResponse done = new DocumentResponse(1L, DocumentType.RFP, "공고문.pdf", 1, 12, ExtractStatus.DONE);
        when(documentService.findCurrent(7L, DocumentType.RFP, VERIFIED)).thenReturn(Optional.of(done));

        assertThat(uploader.completeUpload(7L, new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", KEY)))
                .isEqualTo(done);
        verify(documentStorage, never()).read(any());
        verify(documentStorage, never()).putVerified(any(), any());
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
        uploaded(KEY, VERIFIED, "공고문.pdf", DocumentType.RFP);
        when(documentStorage.findSize(KEY)).thenReturn(Optional.empty());

        assertThatThrownBy(() -> uploader.completeUpload(7L,
                new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", KEY)))
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_UPLOAD_INCOMPLETE);
    }

    @Test
    void 업로드_완료_업로드용_키가_없어도_방금_같은_완료가_기록했으면_그_문서() {
        uploaded(KEY, VERIFIED, "공고문.pdf", DocumentType.RFP);
        when(documentStorage.findSize(KEY)).thenReturn(Optional.empty()); // 앞 요청이 기록하고 업로드용 키를 지움
        DocumentResponse done = new DocumentResponse(1L, DocumentType.RFP, "공고문.pdf", 1, 12, ExtractStatus.DONE);
        when(documentService.findCurrent(7L, DocumentType.RFP, VERIFIED))
                .thenReturn(Optional.empty(), Optional.of(done));

        assertThat(uploader.completeUpload(7L, new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", KEY)))
                .isEqualTo(done);
    }

    @Test
    void 업로드_완료_너무_크거나_못_여는_파일은_저장소에서_지우고_거절() {
        uploaded(KEY, VERIFIED, "공고문.pdf", DocumentType.RFP);
        when(documentStorage.findSize(KEY)).thenReturn(Optional.of(DocumentStorage.MAX_SIZE_BYTES + 1));
        assertThatThrownBy(() -> uploader.completeUpload(7L,
                new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", KEY)))
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_TOO_LARGE);

        when(documentStorage.findSize(KEY)).thenReturn(Optional.of(1000L));
        when(documentPageCounter.count("공고문.pdf", new byte[]{1}))
                .thenThrow(new BusinessException(ErrorCode.DOCUMENT_BROKEN));
        assertThatThrownBy(() -> uploader.completeUpload(7L,
                new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", KEY)))
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_BROKEN);

        verify(documentStorage, org.mockito.Mockito.times(2)).delete(KEY);
        verify(documentStorage, never()).putVerified(any(), any());
        verify(documentService, never()).completeUpload(anyLong(), any(), any(), any(), any());
    }

    @Test
    void 업로드_완료_발표_자료는_기록한_뒤_장표_그림을_줄_세움() {
        String key = "proposals/staging/7/SLIDES/0f8c1a2b-0000-4000-8000-000000000001.pptx";
        String verified = "proposals/7/SLIDES/0f8c1a2b-0000-4000-8000-000000000001/original.pptx";
        uploaded(key, verified, "발표.pptx", DocumentType.SLIDES);

        uploader.completeUpload(7L, new DocumentCompleteRequest(DocumentType.SLIDES, "발표.pptx", key));

        var order = inOrder(documentService, slidePreviewQueue);
        order.verify(documentService).completeUpload(eq(7L), eq(DocumentType.SLIDES), eq("발표.pptx"), eq(verified), any());
        order.verify(slidePreviewQueue).request(7L);
    }

    @Test
    void 완료_뒤_원래_업로드_주소로_다른_내용을_올려도_기록된_문서_내용은_그대로(@org.junit.jupiter.api.io.TempDir java.nio.file.Path dir)
            throws Exception {
        // 저장소는 실제 로컬 구현으로 (업로드 주소로 PUT = 업로드용 키에 쓰기)
        com.captainq.coach.global.storage.LocalObjectStorage objects = new com.captainq.coach.global.storage.LocalObjectStorage(
                new com.captainq.coach.global.storage.StorageProperties(
                        new com.captainq.coach.global.storage.StorageProperties.S3(false, "b", "ap-northeast-2"),
                        dir.resolve("objects").toString(), java.time.Duration.ofMinutes(15), java.time.Duration.ofHours(1)));
        DocumentStorage storage = new DocumentStorage(objects, dir.resolve("legacy").toString());
        DocumentUploader real = new DocumentUploader(documentService, storage, documentPageCounter, slidePreviewQueue);
        String key = storage.newUploadKey(7L, DocumentType.RFP, "공고문.pdf");
        objects.put(key, "확인한 원본".getBytes(), "application/pdf"); // 브라우저가 처음 올린 것
        when(documentService.findCurrent(any(), any(), any())).thenReturn(Optional.empty());
        when(documentPageCounter.count(eq("공고문.pdf"), any())).thenReturn(3);

        real.completeUpload(7L, new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", key));
        String verified = storage.verifiedKeyOf(key);
        verify(documentService).completeUpload(7L, DocumentType.RFP, "공고문.pdf", verified, 3);

        objects.put(key, "바꿔치기".getBytes(), "application/pdf"); // 주소가 살아 있는 동안 같은 주소로 다시 PUT
        assertThat(storage.read(verified)).isEqualTo("확인한 원본".getBytes()); // 기록된 문서(최종 키)는 그대로
        storage.putVerified(verified, "바꿔치기".getBytes()); // 완료가 다시 와도 처음 것만 남음
        assertThat(storage.read(verified)).isEqualTo("확인한 원본".getBytes());
    }

    @Test
    void DB_기록_재시도는_이미_저장된_원본의_쪽_수를_쓴다() {
        uploaded(KEY, VERIFIED, "공고문.pdf", DocumentType.RFP);
        when(documentStorage.findSize(VERIFIED)).thenReturn(Optional.of(2L));
        when(documentStorage.read(VERIFIED)).thenReturn(new byte[]{2, 3});
        when(documentPageCounter.count("공고문.pdf", new byte[]{2, 3})).thenReturn(7);
        uploader.completeUpload(7L, new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", KEY));
        verify(documentService).completeUpload(7L, DocumentType.RFP, "공고문.pdf", VERIFIED, 7);
        verify(documentStorage, never()).read(KEY);
    }

    @Test
    void 조건부_저장에서_다른_요청이_먼저_저장하면_그_원본으로_쪽_수를_다시_센다() {
        uploaded(KEY, VERIFIED, "공고문.pdf", DocumentType.RFP);
        when(documentStorage.putVerified(VERIFIED, new byte[]{1})).thenReturn(false);
        when(documentStorage.read(VERIFIED)).thenReturn(new byte[]{2});
        when(documentPageCounter.count("공고문.pdf", new byte[]{2})).thenReturn(9);
        uploader.completeUpload(7L, new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", KEY));
        verify(documentService).completeUpload(7L, DocumentType.RFP, "공고문.pdf", VERIFIED, 9);
    }

    @Test
    void 크기_확인과_읽기_사이_임시파일이_정리되면_완료된_문서를_반환한다() {
        uploaded(KEY, VERIFIED, "공고문.pdf", DocumentType.RFP);
        DocumentResponse done = new DocumentResponse(1L, DocumentType.RFP, "공고문.pdf", 1, 12, ExtractStatus.DONE);
        when(documentStorage.read(KEY)).thenThrow(new BusinessException(ErrorCode.DOCUMENT_NOT_FOUND));
        when(documentService.findCurrent(7L, DocumentType.RFP, VERIFIED))
                .thenReturn(Optional.empty(), Optional.of(done));
        assertThat(uploader.completeUpload(7L, new DocumentCompleteRequest(DocumentType.RFP, "공고문.pdf", KEY)))
                .isEqualTo(done);
        verify(documentService, never()).completeUpload(anyLong(), any(), any(), any(), any());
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
