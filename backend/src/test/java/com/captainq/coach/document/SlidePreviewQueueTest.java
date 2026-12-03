package com.captainq.coach.document;

import com.captainq.coach.document.SlidePreviewRenderer.PageSink;
import com.captainq.coach.document.SlidePreviewRenderer.SlidePreviewException;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.context.annotation.AnnotationConfigApplicationContext;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Optional;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 장표 그림 만들기의 흐름 (뒤에서 도는 일을 시험에서는 바로 실행). 그림을 실제로 만드는 것은 SlidePreviewRendererTest
class SlidePreviewQueueTest {

    private final DocumentService documentService = mock(DocumentService.class);
    private final DocumentStorage documentStorage = mock(DocumentStorage.class);
    private final ObjectStorage objectStorage = mock(ObjectStorage.class);
    private final SlidePreviewRenderer renderer = mock(SlidePreviewRenderer.class);
    private final SlidePreviewQueue queue = new SlidePreviewQueue(documentService, documentStorage, objectStorage, renderer);

    private static final byte[] JPEG = {9};

    @TempDir
    Path tempDir;
    private Path file; // 저장소에서 받아 둔 임시 파일 (다 그리면 지워져야 함)

    @BeforeEach
    void setUp() throws IOException {
        queue.executor = Runnable::run;
        file = Files.write(tempDir.resolve("document-1.pptx"), new byte[]{1, 2, 3});
        when(documentStorage.readToTempFile("proposals/7/SLIDES/v2.pptx")).thenReturn(new DocumentTempFile(file));
    }

    @Test
    void 다_그리면_받아_둔_임시_파일을_지움() {
        givenSource(null);
        givenRendererMakes(1);
        when(documentService.saveSlidePreview(5L, 2, 1)).thenReturn(true);

        queue.request(7L);

        assertThat(file).doesNotExist();
    }

    @Test
    void 그리다_실패해도_받아_둔_임시_파일을_지움() {
        givenSource(null);
        when(renderer.render(any(), any(), any(), any())).thenThrow(new SlidePreviewException("실패"));

        queue.request(7L);

        assertThat(file).doesNotExist();
    }

    @Test
    void 그림을_장마다_올리고_그림_수를_저장() {
        givenSource(null);
        givenRendererMakes(3);
        when(documentService.saveSlidePreview(5L, 2, 3)).thenReturn(true);

        queue.request(7L);

        verify(objectStorage).put("slides/7/5-v2/1.jpg", JPEG, "image/jpeg");
        verify(objectStorage).put("slides/7/5-v2/3.jpg", JPEG, "image/jpeg");
        verify(documentService).saveSlidePreview(5L, 2, 3);
        verify(objectStorage, never()).delete(any());
    }

    @Test
    void 만드는_사이에_자료가_바뀌었으면_올린_그림을_지움() {
        givenSource(null);
        givenRendererMakes(2);
        when(documentService.saveSlidePreview(5L, 2, 2)).thenReturn(false); // 다시 올렸거나 지움

        queue.request(7L);

        verify(objectStorage).delete("slides/7/5-v2/1.jpg");
        verify(objectStorage).delete("slides/7/5-v2/2.jpg");
    }

    @Test
    void 만들다_실패하면_거기까지_올린_그림을_지우고_그림_수는_저장하지_않음() {
        givenSource(null);
        when(renderer.render(eq("발표.pptx"), eq(file), eq(4), any())).thenAnswer(call -> {
            PageSink sink = call.getArgument(3);
            sink.accept(1, JPEG);
            throw new SlidePreviewException("LibreOffice 시간 초과");
        });

        assertThatCode(() -> queue.request(7L)).doesNotThrowAnyException();

        verify(objectStorage).delete("slides/7/5-v2/1.jpg");
        verify(documentService, never()).saveSlidePreview(anyLong(), anyInt(), anyInt());
    }

    @Test
    void 저장소에_올리다_실패해도_던지지_않고_정리() {
        givenSource(null);
        givenRendererMakes(2);
        doThrow(new BusinessException(ErrorCode.STORAGE_UNAVAILABLE))
                .when(objectStorage).put(eq("slides/7/5-v2/2.jpg"), any(), anyString());

        assertThatCode(() -> queue.request(7L)).doesNotThrowAnyException();

        verify(objectStorage).delete("slides/7/5-v2/1.jpg");
        verify(documentService, never()).saveSlidePreview(anyLong(), anyInt(), anyInt());
    }

    @Test
    void 파일을_못_읽어도_던지지_않음() {
        givenSource(null);
        when(documentStorage.readToTempFile(any())).thenThrow(new BusinessException(ErrorCode.DOCUMENT_READ_FAILED));

        assertThatCode(() -> queue.request(7L)).doesNotThrowAnyException();
        verify(renderer, never()).render(any(), any(), any(), any());
    }

    @Test
    void 그림이_이미_있거나_발표_자료가_없으면_아무것도_안_함() {
        givenSource(9);
        queue.request(7L);
        when(documentService.findSlidePreviewSource(8L)).thenReturn(Optional.empty());
        queue.request(8L);

        verify(documentStorage, never()).readToTempFile(any());
    }

    @Test
    void 같은_파일은_실패해도_한_번만_시도() { // 스크립트 화면을 열 때마다 다시 돌리지 않음
        givenSource(null);
        when(renderer.render(any(), any(), any(), any())).thenThrow(new SlidePreviewException("실패"));

        queue.request(7L);
        queue.request(7L);

        verify(renderer, times(1)).render(any(), any(), any(), any());
    }

    @Test
    void 줄_세우다_난_오류도_밖으로_던지지_않음() { // 부른 쪽(올리기·스크립트 열기)이 실패하면 안 됨
        when(documentService.findSlidePreviewSource(7L)).thenThrow(new IllegalStateException("DB"));

        assertThatCode(() -> queue.request(7L)).doesNotThrowAnyException();
    }

    @Test
    void 가득_찬_큐에서_거절된_미리보기는_다음_요청에서_다시_접수한다() {
        givenSource(null);
        queue.executor = runnable -> { throw new java.util.concurrent.RejectedExecutionException(); };
        queue.request(7L);
        verify(documentStorage, never()).readToTempFile(any());
        queue.executor = Runnable::run;
        queue.request(7L);
        verify(documentStorage).readToTempFile(any());
    }

    @Test
    void 서버_종료시_진행중인_미리보기의_임시_원본과_부분_그림을_정리한다() throws Exception {
        givenSource(null);
        var rendering = new CountDownLatch(1);
        var release = new CountDownLatch(1);
        var interruptedDuringCleanup = new AtomicBoolean(true);
        doAnswer(call -> {
            interruptedDuringCleanup.set(Thread.currentThread().isInterrupted());
            return null;
        }).when(objectStorage).delete("slides/7/5-v2/1.jpg");
        try (var app = new AnnotationConfigApplicationContext(); var source = DocumentTempFile.download(".pptx")) {
            when(documentStorage.readToTempFile("proposals/7/SLIDES/v2.pptx")).thenReturn(source);
            when(renderer.render(any(), any(), any(), any())).thenAnswer(call -> {
                PageSink sink = call.getArgument(3);
                sink.accept(1, JPEG);
                rendering.countDown();
                try {
                    release.await(15, TimeUnit.SECONDS);
                } catch (InterruptedException shutdown) {
                    Thread.currentThread().interrupt();
                }
                throw new SlidePreviewException("변환 중단");
            });
            app.registerBean(SlidePreviewQueue.class,
                    () -> new SlidePreviewQueue(documentService, documentStorage, objectStorage, renderer));
            app.refresh();
            try {
                app.getBean(SlidePreviewQueue.class).request(7L);
                assertThat(rendering.await(5, TimeUnit.SECONDS)).isTrue();
                app.close();
                assertThat(source.path()).doesNotExist();
                verify(objectStorage).delete("slides/7/5-v2/1.jpg");
                assertThat(interruptedDuringCleanup.get()).isFalse();
                try (var first = DocumentTempFile.download(".pdf"); var second = DocumentTempFile.download(".pdf")) {
                    assertThat(first.path()).exists();
                    assertThat(second.path()).exists();
                }
            } finally {
                release.countDown();
            }
        }
    }

    // 제안 7의 발표 자료: 문서 5번 v2, 4장. pages = 이미 만든 그림 수
    private void givenSource(Integer pages) {
        when(documentService.findSlidePreviewSource(7L)).thenReturn(Optional.of(new SlidePreviewSource(
                new SlidePreview(7L, 5L, 2, pages), "발표.pptx", "proposals/7/SLIDES/v2.pptx", 4)));
    }

    // 변환기가 pages장을 만들어 한 장씩 넘김
    private void givenRendererMakes(int pages) {
        when(renderer.render(eq("발표.pptx"), eq(file), eq(4), any())).thenAnswer(call -> {
            PageSink sink = call.getArgument(3);
            for (int pageNo = 1; pageNo <= pages; pageNo++) {
                sink.accept(pageNo, JPEG);
            }
            return pages;
        });
    }
}
