package com.captainq.coach.document;

import java.util.Locale;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.apache.pdfbox.Loader;
import org.apache.pdfbox.io.IOUtils;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.rendering.ImageType;
import org.apache.pdfbox.rendering.PDFRenderer;
import org.springframework.stereotype.Component;
import org.springframework.util.FileSystemUtils;

import javax.imageio.IIOImage;
import javax.imageio.ImageIO;
import javax.imageio.ImageWriteParam;
import javax.imageio.ImageWriter;
import javax.imageio.stream.ImageOutputStream;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.concurrent.TimeUnit;

/**
 * 발표 자료(pptx·pdf)를 장마다 JPEG 그림으로 바꿈 (스크립트 화면의 장표 그림, 12/1 승민 님·지원 님과 정함).
 * pptx는 LibreOffice로 PDF로 바꾼 뒤 PDFBox로 쪽마다 그림. pdf는 바로 그림.
 * 한 장씩 만들어 바로 넘김(onPage) → 모든 장을 메모리에 쌓지 않음.
 * 실패는 모두 SlidePreviewException — 부르는 쪽(SlidePreviewQueue)이 그림 없이 두고, 화면은 지금처럼 제목만 보여 줌
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class SlidePreviewRenderer {

    private static final int MAX_HEIGHT_RATIO = 4; // 세로가 가로의 4배를 넘는 쪽은 그만큼만 (아주 긴 쪽이 메모리를 다 쓰지 않게)

    private final SlidePreviewProperties properties;

    @FunctionalInterface
    public interface PageSink {
        void accept(int pageNo, byte[] jpeg); // pageNo는 1부터
    }

    public static class SlidePreviewException extends RuntimeException {
        public SlidePreviewException(String message) {
            super(message);
        }
    }

    /**
     * 그림을 만들어 한 장씩 onPage에 넘기고, 만든 장 수를 돌려줌.
     * content = 저장소에서 받아 둔 임시 파일 (300MB까지라 byte[]로 받지 않음)
     * expectedPages = 올릴 때 센 장 수(숨긴 슬라이드 제외). 바꾼 PDF의 쪽 수가 다르면 장 번호가 어긋나므로 만들지 않고 실패
     */
    public int render(String fileName, Path content, Integer expectedPages, PageSink onPage) {
        return DocumentWorker.preview(fileName, content, expectedPages, properties, onPage);
    }

    int parse(String fileName, Path content, Integer expectedPages, PageSink onPage) {
        String lowerName = fileName.toLowerCase();
        if (lowerName.endsWith(".pdf")) {
            return renderPdf(content, expectedPages, onPage);
        }
        if (lowerName.endsWith(".pptx")) {
            return renderPptx(content, expectedPages, onPage);
        }
        throw new SlidePreviewException("그림으로 바꿀 수 없는 형식");
    }

    // pptx → PDF → 그림. 임시 폴더에서 LibreOffice를 한 번 돌리고, 만든 PDF를 파일 그대로 그린 뒤 폴더를 지움
    private int renderPptx(Path pptx, Integer expectedPages, PageSink onPage) {
        Path workDir = null;
        try {
            workDir = Files.createTempDirectory("slide-preview-");
            Path input = workDir.resolve("slides.pptx"); // 사용자가 올린 파일 이름은 쓰지 않음 (명령에 섞이지 않게)
            // The private input and preview already live on the same Pod volume.
            try {
                Files.createLink(input, pptx);
            } catch (UnsupportedOperationException | IOException noHardLinks) {
                Files.copy(pptx, input);
            }
            Path outDir = Files.createDirectory(workDir.resolve("out"));
            // 실행마다 프로필 폴더를 따로 줌 — 같은 프로필을 두 프로세스가 쓰면 잠금에 걸림 (승민 님)
            String profile = workDir.resolve("profile").toUri().toString();
            runLibreOffice(List.of(properties.soffice(), "--headless", "--norestore", "--nolockcheck",
                    "-env:UserInstallation=" + profile, "--convert-to", "pdf", "--outdir", outDir.toString(),
                    input.toString()), workDir);
            Path pdf = outDir.resolve("slides.pdf");
            if (!Files.exists(pdf)) {
                throw new SlidePreviewException("LibreOffice가 PDF를 만들지 않음");
            }
            return renderPdf(pdf, expectedPages, onPage);
        } catch (IOException e) {
            throw new SlidePreviewException("LibreOffice를 실행하지 못함: " + e.getMessage());
        } finally {
            if (workDir != null) {
                try {
                    FileSystemUtils.deleteRecursively(workDir);
                } catch (IOException e) {
                    log.warn("장표 그림 임시 폴더를 지우지 못함: {}", workDir);
                }
            }
        }
    }

    private void runLibreOffice(List<String> command, Path workDir) throws IOException {
        var limited = new java.util.ArrayList<String>();
        if (System.getProperty("os.name").toLowerCase(Locale.ROOT).contains("linux")) {
            limited.addAll(List.of("/usr/bin/prlimit", "--as=805306368", "--cpu=60", "--fsize=134217728", "--"));
        }
        limited.addAll(command);
        Process process = new ProcessBuilder(limited)
                .directory(workDir.toFile())
                .redirectErrorStream(true)
                .redirectOutput(ProcessBuilder.Redirect.DISCARD)
                .start();
        try {
            if (!process.waitFor(properties.timeout().toMillis(), TimeUnit.MILLISECONDS)) {
                throw new SlidePreviewException("LibreOffice 시간 초과");
            }
            if (process.exitValue() != 0) {
                throw new SlidePreviewException("LibreOffice 종료 코드 " + process.exitValue());
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new SlidePreviewException("LibreOffice를 기다리다 멈춤");
        } finally {
            // soffice는 실제 일을 하는 자식 프로세스(soffice.bin)를 띄움 → 시간 초과 때 그것까지 끝냄
            process.descendants().forEach(ProcessHandle::destroyForcibly);
            process.destroyForcibly();
        }
    }

    // PDF를 파일 그대로 열고, PDFBox가 쓰는 임시 저장도 메모리 대신 임시 파일 (큰 PDF가 메모리를 다 쓰지 않게)
    private int renderPdf(Path pdfFile, Integer expectedPages, PageSink onPage) {
        try (PDDocument pdf = Loader.loadPDF(pdfFile.toFile(), IOUtils.createTempFileOnlyStreamCache())) {
            int pages = pdf.getNumberOfPages();
            if (pages == 0 || pages > properties.maxPages()) {
                throw new SlidePreviewException("쪽 수가 범위를 벗어남: " + pages);
            }
            if (expectedPages != null && expectedPages != pages) {
                throw new SlidePreviewException("쪽 수가 장 수와 다름: " + pages + " != " + expectedPages);
            }
            PDFRenderer renderer = new PDFRenderer(pdf);
            for (int index = 0; index < pages; index++) {
                float pageWidth = pdf.getPage(index).getCropBox().getWidth();
                float pageHeight = pdf.getPage(index).getCropBox().getHeight();
                if (pageWidth <= 0 || pageHeight <= 0) {
                    throw new SlidePreviewException("쪽 크기를 알 수 없음");
                }
                float scale = properties.width() / pageWidth;
                float maxHeight = (float) properties.width() * MAX_HEIGHT_RATIO;
                if (pageHeight * scale > maxHeight) {
                    scale = maxHeight / pageHeight;
                }
                BufferedImage image = renderer.renderImage(index, scale, ImageType.RGB);
                onPage.accept(index + 1, toJpeg(image));
                image.flush();
            }
            return pages;
        } catch (IOException | RuntimeException e) {
            if (e instanceof SlidePreviewException previewException) {
                throw previewException;
            }
            // PDFBox는 망가진 PDF를 RuntimeException으로도 던짐. 저장소에 올리다 난 오류(onPage)도 여기로 옴
            throw new SlidePreviewException("PDF를 그림으로 바꾸지 못함: " + e);
        }
    }

    private byte[] toJpeg(BufferedImage image) throws IOException {
        ImageWriter writer = ImageIO.getImageWritersByFormatName("jpeg").next();
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        try (ImageOutputStream output = ImageIO.createImageOutputStream(bytes)) {
            ImageWriteParam param = writer.getDefaultWriteParam();
            param.setCompressionMode(ImageWriteParam.MODE_EXPLICIT);
            param.setCompressionQuality(properties.quality());
            writer.setOutput(output);
            writer.write(null, new IIOImage(image, null, null), param);
        } finally {
            writer.dispose();
        }
        return bytes.toByteArray();
    }
}
