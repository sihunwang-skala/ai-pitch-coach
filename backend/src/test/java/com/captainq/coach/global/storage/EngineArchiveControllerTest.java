package com.captainq.coach.global.storage;

import com.captainq.coach.global.exception.GlobalExceptionHandler;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import java.time.Instant;
import java.util.Map;
import java.util.Optional;

import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

// 엔진 보관함 내부 주소 (#198): 토큰 → 이름 → 크기 순으로 막고, 막을 때는 저장소를 안 부름
class EngineArchiveControllerTest {

    private static final String TOKEN = "archive-token-1234";
    private static final String BASE = "/internal/engine-archive/20261203-101500-ab12/";
    private static final String ANSWER = "answer_" + "0123456789abcdef".repeat(2) + ".webm";

    private final ObjectStorage storage = mock(ObjectStorage.class);
    private final MockMvc mvc = mvc(TOKEN);

    private MockMvc mvc(String token) {
        return MockMvcBuilders.standaloneSetup(new EngineArchiveController(storage, new EngineArchiveProperties(token)))
                .setControllerAdvice(new GlobalExceptionHandler())
                .build();
    }

    @Test
    void 토큰이_맞으면_받기_주소를_캐시_없이_줌() throws Exception {
        when(storage.createDownloadUrl("videos/engine-archive/20261203-101500-ab12/media.mp4")).thenReturn("https://s3/get");

        mvc.perform(get(BASE + "media.mp4").header(EngineArchiveProperties.TOKEN_HEADER, TOKEN))
                .andExpect(status().isOk())
                .andExpect(header().string("Cache-Control", "no-store"))
                .andExpect(jsonPath("$.url").value("https://s3/get"));
    }

    @Test
    void Q_A_답_녹음은_qa_칸에_올리기_주소() throws Exception {
        when(storage.createUploadUrl("videos/engine-archive/qa/20261203-101500-ab12/" + ANSWER, "application/octet-stream", 1024))
                .thenReturn(new PresignedUpload("https://s3/put", Map.of(), Instant.EPOCH));

        mvc.perform(post(BASE + ANSWER).param("size", "1024").header(EngineArchiveProperties.TOKEN_HEADER, TOKEN))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.url").value("https://s3/put"));
    }

    @Test
    void 토큰이_없거나_다르면_403() throws Exception {
        mvc.perform(get(BASE + "media.mp4")).andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("ENGINE_ARCHIVE_FORBIDDEN"));
        mvc.perform(get(BASE + "media.mp4").header(EngineArchiveProperties.TOKEN_HEADER, "wrong"))
                .andExpect(status().isForbidden());
        verifyNoInteractions(storage);
    }

    @Test
    void 토큰이_다르면_지우기도_403이고_저장소를_안_부름() throws Exception { // key()를 안 거치고 지우는 실수를 잡으려고 (#293 인서 님 리뷰)
        mvc.perform(delete(BASE + "media.mp4").header(EngineArchiveProperties.TOKEN_HEADER, "wrong"))
                .andExpect(status().isForbidden());
        verifyNoInteractions(storage);
    }

    @Test
    void 올리기에_크기가_없으면_400() throws Exception {
        mvc.perform(post(BASE + "media.mp4").header(EngineArchiveProperties.TOKEN_HEADER, TOKEN))
                .andExpect(status().isBadRequest());
        verifyNoInteractions(storage);
    }

    @Test
    void 백엔드에_토큰을_안_넣었으면_빈_토큰으로도_못_들어옴() throws Exception {
        mvc("").perform(get(BASE + "media.mp4").header(EngineArchiveProperties.TOKEN_HEADER, ""))
                .andExpect(status().isForbidden());
        verifyNoInteractions(storage);
    }

    @ParameterizedTest
    @ValueSource(strings = {"media.exe", "..%2Fx", "answer_123.webm", "media.mp4.exe"})
    void 정해진_이름이_아니면_404(String name) throws Exception {
        mvc.perform(get(BASE + name).header(EngineArchiveProperties.TOKEN_HEADER, TOKEN))
                .andExpect(status().isNotFound());
        verifyNoInteractions(storage);
    }

    @Test
    void 발표_번호_모양이_아니면_404() throws Exception {
        mvc.perform(get("/internal/engine-archive/../media.mp4").header(EngineArchiveProperties.TOKEN_HEADER, TOKEN))
                .andExpect(status().isNotFound());
        mvc.perform(get("/internal/engine-archive/abc/media.mp4").header(EngineArchiveProperties.TOKEN_HEADER, TOKEN))
                .andExpect(status().isNotFound());
        verifyNoInteractions(storage);
    }

    @Test
    void 크기가_0이거나_한도를_넘으면_413() throws Exception {
        mvc.perform(post(BASE + "media.mp4").param("size", "0").header(EngineArchiveProperties.TOKEN_HEADER, TOKEN))
                .andExpect(status().is(413));
        mvc.perform(post(BASE + "media.mp4").param("size", String.valueOf(EngineArchiveController.MAX_MEDIA_BYTES + 1))
                        .header(EngineArchiveProperties.TOKEN_HEADER, TOKEN))
                .andExpect(status().is(413));
        mvc.perform(post(BASE + ANSWER).param("size", String.valueOf(EngineArchiveController.MAX_ANSWER_BYTES + 1))
                        .header(EngineArchiveProperties.TOKEN_HEADER, TOKEN))
                .andExpect(status().is(413))
                .andExpect(jsonPath("$.code").value("ENGINE_ARCHIVE_TOO_LARGE"));
        verify(storage, never()).createUploadUrl(anyString(), anyString(), anyLong());
    }

    @Test
    void 지웠는데_남아_있으면_502_엔진이_다음에_다시_지움() throws Exception {
        when(storage.findSize("videos/engine-archive/20261203-101500-ab12/media.mp4")).thenReturn(Optional.of(10L));

        mvc.perform(delete(BASE + "media.mp4").header(EngineArchiveProperties.TOKEN_HEADER, TOKEN))
                .andExpect(status().isBadGateway());
    }

    @Test
    void 저장소_삭제_실패는_재시도할_수_있게_502() throws Exception {
        org.mockito.Mockito.doThrow(new StorageDeleteException("Denied")).when(storage).deleteOrThrow(anyString());
        mvc.perform(delete(BASE + "media.mp4").header(EngineArchiveProperties.TOKEN_HEADER, TOKEN))
                .andExpect(status().isBadGateway());
    }

    @Test
    void 지워지면_200() throws Exception {
        when(storage.findSize(anyString())).thenReturn(Optional.empty());

        mvc.perform(delete(BASE + "media.mp4").header(EngineArchiveProperties.TOKEN_HEADER, TOKEN))
                .andExpect(status().isOk());
        verify(storage).deleteOrThrow("videos/engine-archive/20261203-101500-ab12/media.mp4");
    }
}
