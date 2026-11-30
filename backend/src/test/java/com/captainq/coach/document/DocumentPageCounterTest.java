package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.pdmodel.PDPage;
import org.apache.pdfbox.pdmodel.encryption.AccessPermission;
import org.apache.pdfbox.pdmodel.encryption.StandardProtectionPolicy;
import org.apache.poi.xslf.usermodel.XMLSlideShow;
import org.apache.poi.xwpf.usermodel.XWPFDocument;
import org.junit.jupiter.api.Test;

import java.io.ByteArrayOutputStream;
import java.io.IOException;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

// 실제 PDF·pptx·docx를 시험 안에서 만들어 셈 (파일을 저장소에 두지 않음)
class DocumentPageCounterTest {

    private final DocumentPageCounter counter = new DocumentPageCounter();

    @Test
    void PDF는_쪽_수() throws IOException {
        assertThat(counter.count("제안요청서.PDF", pdf(3, null))).isEqualTo(3);
    }

    @Test
    void pptx는_숨긴_슬라이드를_뺀_장_수() throws IOException {
        assertThat(counter.count("발표.pptx", pptx(5, 1))).isEqualTo(4);
    }

    @Test
    void docx는_Word가_적어_둔_쪽_수_없으면_null() throws IOException {
        assertThat(counter.count("제안서.docx", docx(12))).isEqualTo(12);
        assertThat(counter.count("제안서.docx", docx(null))).isNull();
    }

    @Test
    void 망가진_파일이나_암호가_걸린_PDF는_DOCUMENT_BROKEN() throws IOException {
        byte[] junk = "이건 PDF가 아니에요".getBytes();
        assertBroken("깨짐.pdf", junk);
        assertBroken("깨짐.pptx", junk);
        assertBroken("깨짐.docx", junk);
        assertBroken("잠김.pdf", pdf(2, "1234"));
    }

    private void assertBroken(String fileName, byte[] content) {
        assertThatThrownBy(() -> counter.count(fileName, content))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.DOCUMENT_BROKEN);
    }

    // 빈 쪽 pages개짜리 PDF. password가 있으면 열 때 암호가 필요한 PDF
    private byte[] pdf(int pages, String password) throws IOException {
        try (PDDocument pdf = new PDDocument(); ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            for (int i = 0; i < pages; i++) {
                pdf.addPage(new PDPage());
            }
            if (password != null) {
                StandardProtectionPolicy policy = new StandardProtectionPolicy("owner", password, new AccessPermission());
                policy.setEncryptionKeyLength(128);
                pdf.protect(policy);
            }
            pdf.save(out);
            return out.toByteArray();
        }
    }

    // 슬라이드 slides장 중 앞에서 hidden장을 숨긴 pptx
    private byte[] pptx(int slides, int hidden) throws IOException {
        try (XMLSlideShow show = new XMLSlideShow(); ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            for (int i = 0; i < slides; i++) {
                show.createSlide().getXmlObject().setShow(i >= hidden);
            }
            show.write(out);
            return out.toByteArray();
        }
    }

    // 쪽 수 정보(문서 속성 Pages)가 pages인 docx. null이면 그 칸이 없음
    private byte[] docx(Integer pages) throws IOException {
        try (XWPFDocument docx = new XWPFDocument(); ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            docx.createParagraph().createRun().setText("제안서 본문");
            if (pages != null) {
                docx.getProperties().getExtendedProperties().getUnderlyingProperties().setPages(pages);
            }
            docx.write(out);
            return out.toByteArray();
        }
    }
}
