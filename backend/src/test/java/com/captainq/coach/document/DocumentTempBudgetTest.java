package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;
import tools.jackson.databind.json.JsonMapper;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.concurrent.atomic.AtomicBoolean;

import static org.assertj.core.api.Assertions.*;

class DocumentTempBudgetTest {
    @TempDir Path dir;

    @Test
    void downloadsRemainReservedUntilEngineConsumersClose() {
        try (var a = DocumentTempFile.download(".pptx"); var b = DocumentTempFile.download(".pdf")) {
            var engine = new DocumentFile("a.pptx", 1, a);
            assertThatThrownBy(() -> DocumentTempFile.download(".pdf"))
                    .isInstanceOfSatisfying(BusinessException.class,
                            e -> assertThat(e.getErrorCode()).isEqualTo(ErrorCode.DOCUMENT_PROCESSING_BUSY));
            engine.close();
            engine.close();
            try (var reused = DocumentTempFile.download(".pdf")) {
                assertThatThrownBy(() -> DocumentTempFile.download(".pdf")).isInstanceOf(BusinessException.class);
                assertThat(reused.path()).exists();
            }
        }
    }

    @Test
    void sourceCopyStopsBeforeWritingBeyondItsLimit() throws IOException {
        Path file = dir.resolve("download.pdf");
        byte[] bytes = new byte[70_000];
        assertThatThrownBy(() -> ObjectStorage.copyLimited(new ByteArrayInputStream(bytes), file, 65_536))
                .isInstanceOf(IOException.class);
        assertThat(Files.size(file)).isEqualTo(65_536L);
        ObjectStorage.copyLimited(new ByteArrayInputStream(bytes), file, bytes.length);
        assertThat(Files.size(file)).isEqualTo((long) bytes.length);
    }

    @Test
    void twoUploadsLeaveHealthAvailableAndRejectedUploadsNeverReachMultipartParsing() throws Exception {
        var filter = new MultipartUploadFilter(JsonMapper.builder().build());
        var busy = new MockHttpServletResponse();
        var healthReached = new AtomicBoolean();
        filter.doFilter(multipart(), new MockHttpServletResponse(), (request, response) ->
            filter.doFilter(multipart(), new MockHttpServletResponse(), (next, secondResponse) -> {
                filter.doFilter(new MockHttpServletRequest("GET", "/api/health"), new MockHttpServletResponse(),
                        (health, result) -> healthReached.set(true));
                filter.doFilter(multipart(), busy, (excess, ignored) -> { throw new AssertionError(); });
            }));
        assertThat(healthReached).isTrue();
        assertThat(busy.getStatus()).isEqualTo(429);
        assertThat(busy.getContentAsString()).contains("MULTIPART_UPLOAD_BUSY");
        var reusable = new AtomicBoolean();
        filter.doFilter(multipart(), new MockHttpServletResponse(), (again, ignored) -> reusable.set(true));
        assertThat(reusable).isTrue();
    }

    @Test
    void analysisReturnsItsSlotAfterDeletingPartsBeforeEngineWorkFinishes() throws Exception {
        var filter = new MultipartUploadFilter(JsonMapper.builder().build());
        var analysis = multipart();
        var part = org.mockito.Mockito.mock(jakarta.servlet.http.Part.class);
        org.mockito.Mockito.when(part.getName()).thenReturn("timeline");
        analysis.addPart(part);
        var admitted = new AtomicBoolean();
        filter.doFilter(analysis, new MockHttpServletResponse(), (first, response) ->
            filter.doFilter(multipart(), new MockHttpServletResponse(), (second, other) -> {
                MultipartUploadFilter.releaseConsumedParts(analysis);
                org.mockito.Mockito.verify(part).delete();
                filter.doFilter(multipart(), new MockHttpServletResponse(), (third, result) -> admitted.set(true));
            }));
        assertThat(admitted).isTrue();
    }

    private MockHttpServletRequest multipart() {
        var request = new MockHttpServletRequest("POST", "/api/attempts");
        request.setContentType("multipart/form-data; boundary=fixture");
        return request;
    }
}
