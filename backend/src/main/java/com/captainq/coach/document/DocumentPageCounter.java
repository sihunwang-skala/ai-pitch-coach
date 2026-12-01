package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.apache.pdfbox.Loader;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.poi.xslf.usermodel.XMLSlideShow;
import org.apache.poi.xslf.usermodel.XSLFSlide;
import org.apache.poi.xwpf.usermodel.XWPFDocument;
import org.openxmlformats.schemas.officeDocument.x2006.extendedProperties.CTProperties;
import org.springframework.stereotype.Component;

import java.io.ByteArrayInputStream;
import java.io.IOException;

/**
 * 올린 문서의 쪽·장 수를 셈 (자료 올리기의 "올림 · 18장"). 11/11에 정한 대로 엔진을 부르지 않고 백엔드가 직접 셈.
 * 파일을 열 수 없으면(망가진 파일, 암호가 걸린 PDF) DOCUMENT_BROKEN → 업로드를 막아서 이전에 올린 파일이 그대로 남게 함
 */
@Component
public class DocumentPageCounter {

    /**
     * 쪽·장 수. 셀 수 없으면 null (docx는 Word가 저장할 때 적어 둔 쪽 수만 알 수 있어서 없을 수 있음).
     * pptx는 숨긴 슬라이드를 빼고 셈 — 엔진도 숨긴 슬라이드를 빼고 장 번호를 매김
     */
    public Integer count(String fileName, byte[] content) {
        String lowerName = fileName.toLowerCase();
        try {
            if (lowerName.endsWith(".pdf")) {
                return countPdfPages(content);
            }
            if (lowerName.endsWith(".pptx")) {
                return countVisibleSlides(content);
            }
            if (lowerName.endsWith(".docx")) {
                return readDocxPages(content);
            }
        } catch (IOException | RuntimeException e) { // POI는 망가진 zip·XML을 RuntimeException으로도 던짐
            throw new BusinessException(ErrorCode.DOCUMENT_BROKEN);
        }
        return null; // 확장자 검사(DocumentService.validateFile)를 지나온 파일이라 여기까지 오지 않음
    }

    private Integer countPdfPages(byte[] content) throws IOException {
        try (PDDocument pdf = Loader.loadPDF(content)) {
            return pdf.getNumberOfPages();
        }
    }

    private Integer countVisibleSlides(byte[] content) throws IOException {
        try (XMLSlideShow slideShow = new XMLSlideShow(new ByteArrayInputStream(content))) {
            int visible = 0;
            for (XSLFSlide slide : slideShow.getSlides()) {
                if (!slide.isHidden()) {
                    visible += 1;
                }
            }
            return visible;
        }
    }

    private Integer readDocxPages(byte[] content) throws IOException {
        try (XWPFDocument docx = new XWPFDocument(new ByteArrayInputStream(content))) {
            CTProperties properties = docx.getProperties().getExtendedProperties().getUnderlyingProperties();
            if (!properties.isSetPages() || properties.getPages() <= 0) {
                return null;
            }
            return properties.getPages();
        }
    }
}
