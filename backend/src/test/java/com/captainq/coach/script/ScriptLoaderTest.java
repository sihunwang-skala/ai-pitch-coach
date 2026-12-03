package com.captainq.coach.script;

import com.captainq.coach.document.DocumentFile;
import com.captainq.coach.document.DocumentRef;
import com.captainq.coach.document.DocumentService;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.document.SlidePreviewQueue;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.script.dto.ScriptView;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 스크립트 화면 불러오기의 흐름
class ScriptLoaderTest {

    private final ScriptService scriptService = mock(ScriptService.class);
    private final DocumentService documentService = mock(DocumentService.class);
    private final SlideTextReader slideTextReader = mock(SlideTextReader.class);
    private final SlidePreviewQueue slidePreviewQueue = mock(SlidePreviewQueue.class);
    private final ScriptLoader loader = new ScriptLoader(scriptService, documentService, slideTextReader,
            slidePreviewQueue);

    private final ScriptView view = new ScriptView(List.of(), List.of(), 0, null, null, null);

    private static final DocumentRef SOURCE = new DocumentRef(3L, 2);

    @TempDir
    Path tempDir;

    // 저장소에서 받아 둔 임시 파일 (findLatestFile이 주는 것처럼)
    private Path slidesFile() throws IOException {
        return Files.write(tempDir.resolve("document-1.pptx"), new byte[]{1, 2, 3});
    }

    @Test
    void 줄이_지금_자료와_안_맞으면_자료를_읽어_다시_만듦() throws IOException {
        Path content = slidesFile();
        List<SlideContent> contents = List.of(new SlideContent(1, "표지", null, null));
        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.of(SOURCE));
        when(scriptService.isUpToDate(7L, SOURCE)).thenReturn(false);
        when(documentService.findLatestFile(7L, DocumentType.SLIDES))
                .thenReturn(Optional.of(new DocumentFile("발표.pptx", 2, content)));
        when(slideTextReader.read("발표.pptx", content)).thenReturn(contents);
        when(scriptService.getScript(7L)).thenReturn(view);

        assertThat(loader.getScript(7L)).isSameAs(view);
        verify(scriptService).replaceSlides(7L, SOURCE, contents);
        assertThat(content).doesNotExist(); // 다 읽으면 임시 파일을 지움
    }

    @Test
    void 줄이_지금_자료로_만든_것이면_파일을_읽지_않음() {
        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.of(SOURCE));
        when(scriptService.isUpToDate(7L, SOURCE)).thenReturn(true);
        when(scriptService.getScript(7L)).thenReturn(view);

        assertThat(loader.getScript(7L)).isSameAs(view);
        verify(documentService, never()).findLatestFile(anyLong(), any());
        verify(scriptService, never()).replaceSlides(anyLong(), any(), anyList());
    }

    @Test
    void 자료를_지웠는데_줄이_남아_있으면_파일_없이_줄만_지움() {
        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.empty());
        when(scriptService.isUpToDate(7L, null)).thenReturn(false);
        when(scriptService.getScript(7L)).thenReturn(view);

        assertThat(loader.getScript(7L)).isSameAs(view);
        verify(scriptService).replaceSlides(7L, null, List.of());
        verify(documentService, never()).findLatestFile(anyLong(), any());
    }

    @Test
    void 자료를_못_열면_빈_스크립트로_보여_줌() throws IOException {
        Path content = slidesFile();
        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.of(SOURCE));
        when(scriptService.isUpToDate(7L, SOURCE)).thenReturn(false);
        when(documentService.findLatestFile(7L, DocumentType.SLIDES))
                .thenReturn(Optional.of(new DocumentFile("발표.pptx", 2, content)));
        when(slideTextReader.read("발표.pptx", content)).thenThrow(new BusinessException(ErrorCode.DOCUMENT_BROKEN));
        when(scriptService.getScript(7L)).thenReturn(view);

        assertThat(loader.getScript(7L)).isSameAs(view);
        verify(scriptService).replaceSlides(7L, SOURCE, List.of());
        assertThat(content).doesNotExist(); // 못 열어도 임시 파일은 지움
    }

    @Test
    void 저장소에_파일이_없어도_빈_스크립트로_보여_줌() {
        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.of(SOURCE));
        when(scriptService.isUpToDate(7L, SOURCE)).thenReturn(false);
        when(documentService.findLatestFile(7L, DocumentType.SLIDES))
                .thenThrow(new BusinessException(ErrorCode.DOCUMENT_NOT_FOUND));
        when(scriptService.getScript(7L)).thenReturn(view);

        assertThat(loader.getScript(7L)).isSameAs(view);
        verify(scriptService).replaceSlides(7L, SOURCE, List.of());
    }

    @Test
    void 그_밖의_오류는_그대로_던짐() {
        when(documentService.findLatestRef(7L, DocumentType.SLIDES)).thenReturn(Optional.of(SOURCE));
        when(scriptService.isUpToDate(7L, SOURCE)).thenReturn(false);
        when(documentService.findLatestFile(7L, DocumentType.SLIDES))
                .thenThrow(new BusinessException(ErrorCode.INTERNAL_ERROR));

        assertThatThrownBy(() -> loader.getScript(7L)).isInstanceOf(BusinessException.class);
        verify(scriptService, never()).replaceSlides(anyLong(), any(), anyList());
    }
}
