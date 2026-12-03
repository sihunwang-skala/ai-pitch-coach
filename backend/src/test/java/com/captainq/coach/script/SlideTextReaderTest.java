package com.captainq.coach.script;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.pdmodel.PDPage;
import org.apache.poi.sl.usermodel.Placeholder;
import org.apache.poi.xslf.usermodel.SlideLayout;
import org.apache.poi.xslf.usermodel.XMLSlideShow;
import org.apache.poi.xslf.usermodel.XSLFSlide;
import org.apache.poi.xslf.usermodel.XSLFSlideLayout;
import org.apache.poi.xslf.usermodel.XSLFTextShape;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.tuple;

// 실제 pptx·PDF를 시험 안에서 만들어 임시 폴더에 두고 읽음 (읽는 쪽은 파일 그대로 엶)
class SlideTextReaderTest {

    private final SlideTextReader reader = new SlideTextReader();

    @TempDir
    Path tempDir;

    @Test
    void pptx는_장마다_제목_글_노트를_읽음() throws IOException {
        Path file = pptx(
                new Slide("구축 방식", "3단계 구축 로드맵", "구축은 3단계로 진행합니다.", false),
                new Slide("일정", "전체 6개월", null, false));

        List<SlideContent> slides = reader.read("발표.PPTX", file);

        assertThat(slides).containsExactly(
                new SlideContent(1, "구축 방식", "3단계 구축 로드맵", "구축은 3단계로 진행합니다."),
                new SlideContent(2, "일정", "전체 6개월", null)); // 노트가 없으면 null
    }

    @Test
    void pptx의_숨긴_슬라이드는_빼고_번호를_다시_매김() throws IOException {
        Path file = pptx(
                new Slide("표지", null, null, false),
                new Slide("숨긴 장", null, null, true),
                new Slide("맺음말", null, null, false));

        List<SlideContent> slides = reader.read("발표.pptx", file);

        assertThat(slides).extracting(SlideContent::slideNo, SlideContent::title)
                .containsExactly(tuple(1, "표지"), tuple(2, "맺음말"));
    }

    @Test
    void pdf는_쪽마다_한_장이고_제목과_노트는_null() throws IOException {
        List<SlideContent> slides = reader.read("발표.pdf", pdf(2));

        assertThat(slides).containsExactly(
                new SlideContent(1, null, null, null),
                new SlideContent(2, null, null, null));
    }

    @Test
    void 열_수_없는_파일이면_DOCUMENT_BROKEN() throws IOException {
        Path broken = file(new byte[]{1, 2, 3, 4});
        assertThatThrownBy(() -> reader.read("발표.pptx", broken))
                .isInstanceOf(BusinessException.class)
                .extracting(e -> ((BusinessException) e).getErrorCode())
                .isEqualTo(ErrorCode.DOCUMENT_BROKEN);
    }

    private record Slide(String title, String body, String notes, boolean hidden) {}

    // 제목 + 본문 배치로 장을 만들고, 노트가 있으면 발표자 노트에 적음
    private Path file(byte[] content) throws IOException {
        return Files.write(Files.createTempFile(tempDir, "document-", ".tmp"), content);
    }

    private Path pptx(Slide... slides) throws IOException {
        try (XMLSlideShow show = new XMLSlideShow(); ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            XSLFSlideLayout layout = show.getSlideMasters().get(0).getLayout(SlideLayout.TITLE_AND_CONTENT);
            for (Slide each : slides) {
                XSLFSlide slide = show.createSlide(layout);
                slide.getPlaceholder(0).setText(each.title());
                slide.getPlaceholder(1).setText(each.body() == null ? "" : each.body());
                slide.getXmlObject().setShow(!each.hidden());
                if (each.notes() != null) {
                    for (XSLFTextShape shape : show.getNotesSlide(slide).getPlaceholders()) {
                        if (shape.getTextType() == Placeholder.BODY) {
                            shape.setText(each.notes());
                        }
                    }
                }
            }
            show.write(out);
            return file(out.toByteArray());
        }
    }

    // 글자가 없는 빈 쪽 pages개
    private Path pdf(int pages) throws IOException {
        try (PDDocument pdf = new PDDocument(); ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            for (int i = 0; i < pages; i++) {
                pdf.addPage(new PDPage());
            }
            pdf.save(out);
            return file(out.toByteArray());
        }
    }
}
