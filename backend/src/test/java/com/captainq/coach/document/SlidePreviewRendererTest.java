package com.captainq.coach.document;

import com.captainq.coach.document.SlidePreviewRenderer.SlidePreviewException;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.pdmodel.PDPage;
import org.apache.pdfbox.pdmodel.common.PDRectangle;
import org.apache.poi.xslf.usermodel.XMLSlideShow;
import org.apache.poi.xslf.usermodel.XSLFSlide;
import org.apache.poi.xslf.usermodel.XSLFTextBox;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import javax.imageio.ImageIO;
import java.awt.Rectangle;
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.TimeUnit;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

// 실제 PDF·pptx를 시험 안에서 만들어 그림으로 바꿈. pptx는 LibreOffice가 깔린 곳에서만 돎 (없으면 건너뜀)
class SlidePreviewRendererTest {

    private static final String SOFFICE = "soffice";

    private final SlidePreviewRenderer renderer = renderer(SOFFICE, Duration.ofSeconds(120));

    @TempDir
    Path tempDir; // 그리는 쪽은 파일 그대로 엶 (저장소에서 임시 파일로 받은 것처럼)

    @Test
    void PDF는_쪽마다_가로_1280_JPEG() throws IOException {
        List<byte[]> images = new ArrayList<>();

        int pages = renderer.render("발표.PDF", pdf(3, PDRectangle.A4), 3, (pageNo, jpeg) -> {
            assertThat(pageNo).isEqualTo(images.size() + 1); // 1부터 순서대로
            images.add(jpeg);
        });

        assertThat(pages).isEqualTo(3);
        assertThat(images).hasSize(3);
        BufferedImage first = ImageIO.read(new ByteArrayInputStream(images.get(0)));
        assertThat(first.getWidth()).isEqualTo(1280);
        assertThat(images.get(0)[0]).isEqualTo((byte) 0xFF); // JPEG 머리
        assertThat(images.get(0)[1]).isEqualTo((byte) 0xD8);
    }

    @Test
    void 아주_긴_쪽은_세로를_가로의_4배까지만() throws IOException {
        List<byte[]> images = new ArrayList<>();

        renderer.render("긴.pdf", pdf(1, new PDRectangle(100, 5000)), 1, (pageNo, jpeg) -> images.add(jpeg));

        BufferedImage image = ImageIO.read(new ByteArrayInputStream(images.get(0)));
        assertThat(image.getHeight()).isLessThanOrEqualTo(1280 * 4);
    }

    @Test
    void 쪽_수가_센_장_수와_다르면_만들지_않음() throws IOException { // 장 번호와 그림이 어긋나면 안 됨
        Path pdf = pdf(3, PDRectangle.A4);
        List<byte[]> images = new ArrayList<>();

        assertThatThrownBy(() -> renderer.render("발표.pdf", pdf, 4, (pageNo, jpeg) -> images.add(jpeg)))
                .isInstanceOf(SlidePreviewException.class);
        assertThat(images).isEmpty();
    }

    @Test
    void 못_여는_파일과_장이_너무_많은_파일은_실패() throws IOException {
        assertThatThrownBy(() -> renderer.render("깨짐.pdf", file("PDF 아님".getBytes()), null, (pageNo, jpeg) -> { }))
                .isInstanceOf(SlidePreviewException.class);
        Path big = pdf(201, PDRectangle.A4);
        assertThatThrownBy(() -> renderer.render("큼.pdf", big, null, (pageNo, jpeg) -> { }))
                .isInstanceOf(SlidePreviewException.class);
        assertThatThrownBy(() -> renderer.render("문서.docx", file(new byte[]{1}), null, (pageNo, jpeg) -> { }))
                .isInstanceOf(SlidePreviewException.class);
    }

    @Test
    void 그림을_받는_쪽이_실패하면_SlidePreviewException으로() throws IOException { // 저장소에 올리다 실패
        Path pdf = pdf(2, PDRectangle.A4);

        assertThatThrownBy(() -> renderer.render("발표.pdf", pdf, 2, (pageNo, jpeg) -> {
            throw new IllegalStateException("저장소 장애");
        })).isInstanceOf(SlidePreviewException.class);
    }

    @Test
    void LibreOffice가_없으면_pptx는_실패() throws IOException {
        SlidePreviewRenderer noOffice = renderer("soffice-없는-명령", Duration.ofSeconds(5));
        Path pptx = pptx(2, 0);

        assertThatThrownBy(() -> noOffice.render("발표.pptx", pptx, 2, (pageNo, jpeg) -> { }))
                .isInstanceOf(SlidePreviewException.class);
    }

    @Test
    void pptx는_LibreOffice로_바꾸고_숨긴_슬라이드는_빠짐() throws IOException {
        assumeTrue(hasLibreOffice(), "LibreOffice(soffice)가 없어서 건너뜀");
        List<byte[]> images = new ArrayList<>();

        // 5장 중 1장을 숨김 → 올릴 때 센 장 수는 4. 바꾼 PDF도 4쪽이어야 장 번호가 맞음
        int pages = renderer.render("발표.pptx", pptx(5, 1), 4, (pageNo, jpeg) -> images.add(jpeg));

        assertThat(pages).isEqualTo(4);
        BufferedImage first = ImageIO.read(new ByteArrayInputStream(images.get(0)));
        assertThat(first.getWidth()).isEqualTo(1280);
        assertThat(first.getHeight()).isBetween(719, 721); // 16:9 (소수 계산 때문에 1px 다를 수 있음)
    }

    @Test
    void LibreOffice가_시간을_넘기면_끝내고_실패() throws IOException {
        assumeTrue(hasLibreOffice(), "LibreOffice(soffice)가 없어서 건너뜀");
        SlidePreviewRenderer hasty = renderer(SOFFICE, Duration.ofMillis(1));
        Path pptx = pptx(2, 0);

        assertThatThrownBy(() -> hasty.render("발표.pptx", pptx, 2, (pageNo, jpeg) -> { }))
                .isInstanceOf(SlidePreviewException.class)
                .hasMessageContaining("시간 초과");
    }

    private static SlidePreviewRenderer renderer(String soffice, Duration timeout) {
        return new SlidePreviewRenderer(new SlidePreviewProperties(soffice, timeout, 1280, 0.8f, 200));
    }

    private static boolean hasLibreOffice() {
        try {
            Process process = new ProcessBuilder(SOFFICE, "--version")
                    .redirectErrorStream(true).redirectOutput(ProcessBuilder.Redirect.DISCARD).start();
            return process.waitFor(30, TimeUnit.SECONDS) && process.exitValue() == 0;
        } catch (IOException e) {
            return false;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return false;
        }
    }

    private Path file(byte[] content) throws IOException {
        return Files.write(Files.createTempFile(tempDir, "document-", ".tmp"), content);
    }

    private Path pdf(int pages, PDRectangle size) throws IOException {
        try (PDDocument pdf = new PDDocument(); ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            for (int i = 0; i < pages; i++) {
                pdf.addPage(new PDPage(size));
            }
            pdf.save(out);
            return file(out.toByteArray());
        }
    }

    // 16:9 슬라이드 slides장 중 앞에서 hidden장을 숨긴 pptx (장마다 한글 글 상자 하나)
    private Path pptx(int slides, int hidden) throws IOException {
        try (XMLSlideShow show = new XMLSlideShow(); ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            show.setPageSize(new java.awt.Dimension(960, 540));
            for (int i = 0; i < slides; i++) {
                XSLFSlide slide = show.createSlide();
                slide.getXmlObject().setShow(i >= hidden);
                XSLFTextBox box = slide.createTextBox();
                box.setAnchor(new Rectangle(60, 60, 800, 100));
                box.setText((i + 1) + "번째 장 · 한글 글꼴 확인");
            }
            show.write(out);
            return file(out.toByteArray());
        }
    }
}
