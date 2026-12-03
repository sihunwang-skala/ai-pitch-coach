package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.script.ScriptLoader;
import com.captainq.coach.script.ScriptService;
import com.captainq.coach.script.SlideTextReader;
import com.captainq.coach.script.dto.ScriptView;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.pdmodel.PDPage;
import org.apache.pdfbox.pdmodel.PDPageContentStream;
import org.apache.pdfbox.pdmodel.font.PDType1Font;
import org.apache.pdfbox.pdmodel.font.Standard14Fonts;
import org.apache.poi.xslf.usermodel.XMLSlideShow;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.function.BooleanSupplier;

import static org.assertj.core.api.Assertions.*;
import static org.junit.jupiter.api.Assumptions.assumeTrue;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

class DocumentWorkerPriorityTest {
    @TempDir Path temp;

    @ParameterizedTest
    @CsvSource({"1, deck.pdf", "2, preview.pptx"})
    void scriptGetsActualTextDuringPreviewAndTheInterruptedPreviewFinishesAfterwards(
            long scriptProposal, String previewName) throws Exception {
        Path pdf = temp.resolve("deck.pdf");
        try (var doc = new PDDocument()) {
            for (int i = 0; i < 2; i++) {
                var page = new PDPage();
                doc.addPage(page);
                try (var stream = new PDPageContentStream(doc, page)) {
                    stream.beginText();
                    stream.setFont(new PDType1Font(Standard14Fonts.FontName.HELVETICA), 12);
                    stream.newLineAtOffset(20, 300);
                    stream.showText("Slide " + (i + 1));
                    stream.endText();
                }
            }
            doc.save(pdf.toFile());
        }

        Path previewFile = temp.resolve(previewName);
        if (previewName.endsWith(".pptx")) {
            assumeTrue(SlidePreviewRendererTest.hasLibreOffice(), "PPTX 미리보기에 LibreOffice 필요");
            try (var slides = new XMLSlideShow(); var out = Files.newOutputStream(previewFile)) {
                slides.createSlide().createTextBox().setText("다른 제안의 첫 장");
                slides.createSlide().createTextBox().setText("다른 제안의 끝 장");
                slides.write(out);
            }
        }

        var documents = mock(DocumentService.class);
        var storage = mock(DocumentStorage.class);
        var objects = mock(ObjectStorage.class);
        var scripts = mock(ScriptService.class);
        var preview = new SlidePreview(1L, 3L, 1, null);
        var ref = new DocumentRef(scriptProposal == 1L ? 3L : 4L, 1);
        when(documents.findSlidePreviewSource(1L)).thenReturn(Optional.of(new SlidePreviewSource(preview, previewName, "key", 2)));
        when(storage.readToTempFile("key")).thenAnswer(call ->
                new DocumentTempFile(Files.copy(previewFile, Files.createTempDirectory(temp, "preview").resolve(previewName))));
        when(documents.findLatestRef(scriptProposal, DocumentType.SLIDES)).thenReturn(Optional.of(ref));
        when(documents.findLatestFile(scriptProposal, DocumentType.SLIDES)).thenAnswer(call ->
                Optional.of(new DocumentFile("deck.pdf", 1, Files.copy(pdf, temp.resolve("script.pdf")))));
        var firstPage = new CountDownLatch(1);
        var finishPut = new CountDownLatch(1);
        var saved = new CountDownLatch(1);
        var firstWrite = new AtomicBoolean(true);
        doAnswer(call -> {
            byte[] image = call.getArgument(1);
            assertThat(image).startsWith((byte) 0xff, (byte) 0xd8);
            if (firstWrite.getAndSet(false)) {
                firstPage.countDown();
                assertThat(finishPut.await(15, TimeUnit.SECONDS)).isTrue();
            }
            return null;
        }).when(objects).put(eq(preview.key(1)), any(byte[].class), anyString());
        when(documents.saveSlidePreview(3L, 1, 2)).thenAnswer(call -> { saved.countDown(); return true; });
        var view = mock(ScriptView.class);
        when(scripts.getScript(scriptProposal)).thenReturn(view);
        var renderer = new SlidePreviewRenderer(new SlidePreviewProperties("soffice", Duration.ofSeconds(30), 320, 0.8f, 10));
        var previews = new SlidePreviewQueue(documents, storage, objects, renderer);
        var loader = new ScriptLoader(scripts, documents, new SlideTextReader(), previews);

        try (var threads = Executors.newFixedThreadPool(2)) {
            previews.executor = threads;
            try {
                previews.request(1L);
                assertThat(firstPage.await(45, TimeUnit.SECONDS)).isTrue();
                var script = threads.submit(() -> loader.getScript(scriptProposal));
                await(() -> DocumentWorker.QUEUE.waitingForeground() == 1);
                finishPut.countDown();
                assertThat(script.get(20, TimeUnit.SECONDS)).isSameAs(view);
                verify(scripts).replaceSlides(eq(scriptProposal), eq(ref), argThat(rows -> rows.size() == 2
                        && rows.get(0).sourceText().contains("Slide 1") && rows.get(1).sourceText().contains("Slide 2")));
                assertThat(saved.await(45, TimeUnit.SECONDS)).isTrue();
                verify(storage, times(2)).readToTempFile("key");
                verify(objects).delete(preview.key(1));
            } finally {
                finishPut.countDown();
            }
        }
    }

    @Test
    void boundedForegroundQueuePreservesArrivalOrder() throws Exception {
        var gate = new DocumentWorkQueue();
        var owner = new CountDownLatch(1);
        var release = new CountDownLatch(1);
        var order = Collections.synchronizedList(new ArrayList<Integer>());
        try (var threads = Executors.newFixedThreadPool(4)) {
            var active = threads.submit(() -> gate.foreground(() -> {
                owner.countDown();
                try { release.await(10, TimeUnit.SECONDS); }
                catch (InterruptedException e) { throw new AssertionError(e); }
                return null;
            }));
            try {
                assertThat(owner.await(5, TimeUnit.SECONDS)).isTrue();
                var jobs = new ArrayList<java.util.concurrent.Future<?>>();
                for (int i = 1; i <= DocumentWorkQueue.MAX_WAITERS; i++) {
                    int arrival = i;
                    jobs.add(threads.submit(() -> gate.foreground(() -> order.add(arrival))));
                    await(() -> gate.waitingForeground() == arrival);
                }
                assertThatThrownBy(() -> gate.foreground(() -> null)).isInstanceOfSatisfying(BusinessException.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo(ErrorCode.DOCUMENT_PROCESSING_BUSY));
                release.countDown();
                for (var job : jobs) job.get(5, TimeUnit.SECONDS);
                assertThat(order).isEqualTo(List.of(1, 2, 3));
                active.get(5, TimeUnit.SECONDS);
            } finally {
                release.countDown();
            }
        }
    }

    private static void await(BooleanSupplier ready) throws InterruptedException {
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(5);
        while (!ready.getAsBoolean() && System.nanoTime() < deadline) Thread.sleep(5);
        assertThat(ready.getAsBoolean()).isTrue();
    }
}
