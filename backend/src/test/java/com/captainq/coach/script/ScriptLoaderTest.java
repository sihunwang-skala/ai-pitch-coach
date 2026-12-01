package com.captainq.coach.script;

import com.captainq.coach.document.DocumentFile;
import com.captainq.coach.document.DocumentService;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.script.dto.ScriptView;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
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
    private final ScriptLoader loader = new ScriptLoader(scriptService, documentService, slideTextReader);

    private final ScriptView view = new ScriptView(List.of(), List.of(), 0, null);

    @Test
    void 스크립트_줄이_없으면_발표_자료를_읽어_먼저_만듦() {
        byte[] content = {1, 2, 3};
        List<SlideContent> contents = List.of(new SlideContent(1, "표지", null, null));
        when(scriptService.hasSlides(7L)).thenReturn(false);
        when(documentService.findLatestFile(7L, DocumentType.SLIDES))
                .thenReturn(Optional.of(new DocumentFile("발표.pptx", 1, content)));
        when(slideTextReader.read("발표.pptx", content)).thenReturn(contents);
        when(scriptService.getScript(7L)).thenReturn(view);

        assertThat(loader.getScript(7L)).isSameAs(view);
        verify(scriptService).createSlides(7L, contents);
    }

    @Test
    void 스크립트_줄이_이미_있으면_파일을_읽지_않음() {
        when(scriptService.hasSlides(7L)).thenReturn(true);
        when(scriptService.getScript(7L)).thenReturn(view);

        assertThat(loader.getScript(7L)).isSameAs(view);
        verify(documentService, never()).findLatestFile(anyLong(), any());
        verify(scriptService, never()).createSlides(anyLong(), anyList());
    }

    @Test
    void 발표_자료를_안_올렸으면_만들지_않고_빈_화면을_돌려줌() {
        when(scriptService.hasSlides(7L)).thenReturn(false);
        when(documentService.findLatestFile(7L, DocumentType.SLIDES)).thenReturn(Optional.empty());
        when(scriptService.getScript(7L)).thenReturn(view);

        assertThat(loader.getScript(7L)).isSameAs(view);
        verify(scriptService, never()).createSlides(anyLong(), anyList());
    }
}
