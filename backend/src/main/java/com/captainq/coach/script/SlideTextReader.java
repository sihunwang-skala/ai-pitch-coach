package com.captainq.coach.script;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.document.DocumentWorker;
import com.captainq.coach.global.exception.ErrorCode;
import org.apache.pdfbox.Loader;
import org.apache.pdfbox.io.IOUtils;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.text.PDFTextStripper;
import org.apache.poi.openxml4j.exceptions.InvalidFormatException;
import org.apache.poi.openxml4j.opc.OPCPackage;
import org.apache.poi.openxml4j.opc.PackageAccess;
import org.apache.poi.sl.usermodel.Placeholder;
import org.apache.poi.xslf.usermodel.XMLSlideShow;
import org.apache.poi.xslf.usermodel.XSLFNotes;
import org.apache.poi.xslf.usermodel.XSLFShape;
import org.apache.poi.xslf.usermodel.XSLFSlide;
import org.apache.poi.xslf.usermodel.XSLFTextShape;
import org.springframework.stereotype.Component;

import java.io.IOException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

/**
 * 올린 발표 자료(pptx·pdf)에서 장마다 제목·글·발표자 노트를 읽음 (스크립트 줄을 처음 만들 때).
 * 파일을 여는 방식과 숨긴 슬라이드를 빼는 규칙은 document/DocumentPageCounter와 같음 → 장 수가 서로 맞음
 */
@Component
public class SlideTextReader {

    // 장 번호 순서대로. 열 수 없는 파일이면 DOCUMENT_BROKEN
    public List<SlideContent> read(String fileName, Path content) {
        return DocumentWorker.slides(fileName, content);
    }

    public List<SlideContent> parse(String fileName, Path content) {
        String lowerName = fileName.toLowerCase();
        try {
            if (lowerName.endsWith(".pptx")) {
                return readPptx(content);
            }
            if (lowerName.endsWith(".pdf")) {
                return readPdf(content);
            }
        } catch (IOException | InvalidFormatException | RuntimeException e) { // POI는 망가진 zip·XML을 RuntimeException으로도 던짐
            throw new BusinessException(ErrorCode.DOCUMENT_BROKEN);
        }
        return List.of(); // 발표 자료는 pptx·pdf만 올릴 수 있어서 여기까지 오지 않음
    }

    // pptx: 숨긴 슬라이드는 빼고, 남은 것에 1부터 번호를 다시 매김
    // 파일 그대로 엶 (300MB까지라 byte[]로 올리지 않음). 그림 등 안 쓰는 부분은 읽지 않지만 슬라이드 XML은 메모리에 펼침
    private List<SlideContent> readPptx(Path content) throws IOException, InvalidFormatException {
        OPCPackage officePackage = OPCPackage.open(content.toFile(), PackageAccess.READ);
        try {
            XMLSlideShow slideShow = new XMLSlideShow(officePackage);
            List<SlideContent> slides = new ArrayList<>();
            if (slideShow.getSlides().size() > DocumentWorker.MAX_PAGES) throw new IOException("page count");
            int slideNo = 0;
            for (XSLFSlide slide : slideShow.getSlides()) {
                if (slide.isHidden()) {
                    continue;
                }
                slideNo += 1;
                slides.add(new SlideContent(slideNo, blankToNull(slide.getTitle()), bodyText(slide),
                        notesText(slide)));
            }
            return slides;
        } finally {
            officePackage.revert(); // 읽기 전용으로 연 파일은 close(저장) 대신 revert로 닫음
        }
    }

    // pdf: 한 쪽이 한 장. 제목과 노트는 알 수 없어서 null
    private List<SlideContent> readPdf(Path content) throws IOException {
        try (PDDocument pdf = Loader.loadPDF(content.toFile(), IOUtils.createTempFileOnlyStreamCache())) {
            if (pdf.getNumberOfPages() > DocumentWorker.MAX_PAGES) throw new IOException("page count");
            PDFTextStripper stripper = new PDFTextStripper();
            List<SlideContent> slides = new ArrayList<>();
            for (int pageNo = 1; pageNo <= pdf.getNumberOfPages(); pageNo++) {
                stripper.setStartPage(pageNo);
                stripper.setEndPage(pageNo);
                slides.add(new SlideContent(pageNo, null, blankToNull(stripper.getText(pdf)), null));
            }
            return slides;
        }
    }

    // 장표에 적힌 글 (제목 칸은 빼고, 글 상자마다 줄바꿈으로 이음). 없으면 null
    private String bodyText(XSLFSlide slide) {
        List<String> texts = new ArrayList<>();
        for (XSLFShape shape : slide.getShapes()) {
            if (shape instanceof XSLFTextShape textShape && !isTitle(textShape) && !textShape.getText().isBlank()) {
                texts.add(textShape.getText().strip());
            }
        }
        return blankToNull(String.join("\n", texts));
    }

    private boolean isTitle(XSLFTextShape shape) {
        Placeholder type = shape.getTextType();
        return type == Placeholder.TITLE || type == Placeholder.CENTERED_TITLE;
    }

    // 발표자 노트의 본문 (쪽 번호·머리글 칸은 뺌). 노트가 없으면 null
    private String notesText(XSLFSlide slide) {
        XSLFNotes notes = slide.getNotes();
        if (notes == null) {
            return null;
        }
        List<String> texts = new ArrayList<>();
        for (XSLFShape shape : notes.getShapes()) {
            if (shape instanceof XSLFTextShape textShape && textShape.getTextType() == Placeholder.BODY) {
                texts.add(textShape.getText().strip());
            }
        }
        return blankToNull(String.join("\n", texts));
    }

    private String blankToNull(String text) {
        return text == null || text.isBlank() ? null : text.strip();
    }
}
