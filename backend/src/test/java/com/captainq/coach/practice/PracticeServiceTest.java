package com.captainq.coach.practice;

import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EnginePracticeOutcome;
import com.captainq.coach.engine.dto.EnginePracticeRequest;
import com.captainq.coach.engine.dto.EnginePracticeResult;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.practice.dto.PracticeView;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.time.Duration;
import java.time.LocalDateTime;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

// 부분 연습 분석: 접수 → 엔진(트랜잭션 밖) → 토큰으로 저장. 바쁨·연결 실패는 되돌리고, 시간 초과는 임대까지 분석 중 (C6 상태 표)
class PracticeServiceTest {

    private final PracticeStore store = mock(PracticeStore.class);
    private final EngineClient engineClient = mock(EngineClient.class);
    private final ObjectStorage objectStorage = mock(ObjectStorage.class);
    private final PracticeService service = new PracticeService(store, engineClient, objectStorage);

    private final PracticeView analyzing = view(PracticeStatus.ANALYZING);
    private final PracticeView done = view(PracticeStatus.DONE);

    private static final String UPLOAD_KEY = "practices/5/12.webm";
    private String frozenKey; // 분석에 보내려고 복사해 고정한 키 (서비스가 정함)

    @BeforeEach
    void claimed() {
        when(store.freezeSource(eq(7L), eq(5L), eq(12L), any())).thenReturn(Optional.of(UPLOAD_KEY));
        when(objectStorage.copy(eq(UPLOAD_KEY), anyString())).thenAnswer(call -> {
            frozenKey = call.getArgument(1);
            return true;
        });
        when(objectStorage.findSize(anyString())).thenReturn(Optional.of(4L));
        when(store.claim(eq(7L), eq(5L), eq(12L), any(), any()))
                .thenAnswer(call -> started(call.<FrozenAudio>getArgument(3).key()));
        when(objectStorage.createDownloadUrl(anyString(), eq(Duration.ofSeconds(300))))
                .thenAnswer(call -> "https://s3/get/" + call.getArgument(0));
    }

    @Test
    void 엔진에는_300초_받기_주소와_고정_멱등_키를_보내고_결과를_내_토큰으로_저장() {
        EnginePracticeResult result = mock(EnginePracticeResult.class);
        when(engineClient.requestPractice(eq("r1"), any())).thenReturn(EnginePracticeOutcome.done(result));
        when(store.complete(eq(12L), eq("t1"), eq(result), any())).thenReturn(done);

        assertThat(service.analyze(7L, 5L, 12L)).isSameAs(done);

        ArgumentCaptor<EnginePracticeRequest> sent = ArgumentCaptor.forClass(EnginePracticeRequest.class);
        verify(engineClient).requestPractice(eq("r1"), sent.capture());
        assertThat(frozenKey).startsWith("practices/5/12-").endsWith(".webm");
        assertThat(sent.getValue()).isEqualTo(new EnginePracticeRequest("https://s3/get/" + frozenKey, "M1",
                "기준은 95% 이상입니다", "12", "practice-12"));
        verify(store).claim(eq(7L), eq(5L), eq(12L), eq(new FrozenAudio(frozenKey, 4L)), any());
        verify(objectStorage, never()).delete(anyString());
    }

    @Test
    void 녹음이_아직_없으면_고정하지_못하고_접수도_안_함() {
        when(objectStorage.copy(eq(UPLOAD_KEY), anyString())).thenReturn(false);

        assertThatThrownBy(() -> service.analyze(7L, 5L, 12L))
                .extracting("errorCode").isEqualTo(ErrorCode.PRACTICE_AUDIO_NOT_UPLOADED);
        verify(store, never()).claim(any(), any(), any(), any(), any());
        verifyNoInteractions(engineClient);
    }

    @Test
    void 복사는_됐는데_크기를_못_재면_복사본을_지우고_원래_오류() { // #350 지원 님 재리뷰: 다시 할 때마다 복사본이 쌓이지 않게
        when(objectStorage.findSize(anyString())).thenThrow(new BusinessException(ErrorCode.STORAGE_UNAVAILABLE));

        assertThatThrownBy(() -> service.analyze(7L, 5L, 12L))
                .extracting("errorCode").isEqualTo(ErrorCode.STORAGE_UNAVAILABLE);
        verify(objectStorage).delete(frozenKey);
        verify(store, never()).claim(any(), any(), any(), any(), any());
    }

    @Test
    void 이미_고정한_연습은_다시_복사하지_않고_고정한_녹음으로() { // 임대가 끝나 다시 접수·엔진 바쁨 뒤 다시
        when(store.freezeSource(eq(7L), eq(5L), eq(12L), any())).thenReturn(Optional.empty());
        when(store.claim(eq(7L), eq(5L), eq(12L), eq(null), any())).thenReturn(started("practices/5/12-first.webm"));
        when(engineClient.requestPractice(eq("r1"), any())).thenThrow(new BusinessException(ErrorCode.ENGINE_TIMEOUT));
        when(store.find(eq(7L), eq(5L), eq(12L), any())).thenReturn(analyzing);

        service.analyze(7L, 5L, 12L);

        verify(objectStorage, never()).copy(anyString(), anyString());
        verify(objectStorage).createDownloadUrl("practices/5/12-first.webm", Duration.ofSeconds(300));
    }

    @Test
    void 접수가_안_됐거나_다른_요청이_먼저_고정했으면_복사본을_지움() { // 쓰레기 파일은 제안 삭제 때도 폴더째 지워짐
        when(store.claim(eq(7L), eq(5L), eq(12L), any(), any())).thenReturn(PracticeClaim.answered(analyzing));
        service.analyze(7L, 5L, 12L);
        verify(objectStorage).delete(frozenKey);

        when(store.claim(eq(7L), eq(5L), eq(12L), any(), any()))
                .thenThrow(new BusinessException(ErrorCode.PRACTICE_LIMIT));
        assertThatThrownBy(() -> service.analyze(7L, 5L, 12L))
                .extracting("errorCode").isEqualTo(ErrorCode.PRACTICE_LIMIT);
        verify(objectStorage).delete(frozenKey);
    }

    @Test
    void 엔진_확정_실패는_FAILED로() {
        when(engineClient.requestPractice(eq("r1"), any()))
                .thenReturn(EnginePracticeOutcome.failed(EnginePracticeOutcome.AUDIO_REJECTED));
        PracticeView failed = view(PracticeStatus.FAILED);
        when(store.fail(eq(12L), eq("t1"), eq(EnginePracticeOutcome.AUDIO_REJECTED), any())).thenReturn(failed);

        assertThat(service.analyze(7L, 5L, 12L)).isSameAs(failed);
    }

    @Test
    void 엔진이_바쁘면_UPLOADING으로_되돌리고_ENGINE_BUSY() { // 같은 녹음으로 다시
        when(engineClient.requestPractice(eq("r1"), any())).thenThrow(new BusinessException(ErrorCode.ENGINE_BUSY));

        assertThatThrownBy(() -> service.analyze(7L, 5L, 12L)).extracting("errorCode").isEqualTo(ErrorCode.ENGINE_BUSY);
        verify(store).release(12L, "t1");
    }

    @Test
    void 엔진에_못_닿으면_되돌리고_ENGINE_UNAVAILABLE() {
        when(engineClient.requestPractice(eq("r1"), any())).thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        assertThatThrownBy(() -> service.analyze(7L, 5L, 12L))
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_UNAVAILABLE);
        verify(store).release(12L, "t1");
    }

    @Test
    void 받기_주소를_못_만들어도_되돌림() {
        when(objectStorage.createDownloadUrl(anyString(), eq(Duration.ofSeconds(300))))
                .thenThrow(new BusinessException(ErrorCode.STORAGE_UNAVAILABLE));

        assertThatThrownBy(() -> service.analyze(7L, 5L, 12L))
                .extracting("errorCode").isEqualTo(ErrorCode.STORAGE_UNAVAILABLE);
        verify(store).release(12L, "t1");
        verifyNoInteractions(engineClient);
    }

    @Test
    void 시간_초과는_되돌리지_않고_임대가_끝날_때까지_분석_중() { // 엔진이 결과를 만들고 있을 수 있음 → 202
        when(engineClient.requestPractice(eq("r1"), any())).thenThrow(new BusinessException(ErrorCode.ENGINE_TIMEOUT));
        when(store.find(eq(7L), eq(5L), eq(12L), any())).thenReturn(analyzing);

        assertThat(service.analyze(7L, 5L, 12L)).isSameAs(analyzing);
        verify(store, never()).release(any(), anyString());
    }

    @Test
    void 이미_끝났거나_분석_중이면_엔진을_부르지_않고_그대로() {
        when(store.claim(eq(7L), eq(5L), eq(13L), any(), any())).thenReturn(PracticeClaim.answered(done));

        assertThat(service.analyze(7L, 5L, 13L)).isSameAs(done);
        verifyNoInteractions(engineClient);
    }

    @Test
    void 그사이_제안을_지웠으면_PRACTICE_NOT_FOUND() {
        when(engineClient.requestPractice(eq("r1"), any())).thenReturn(EnginePracticeOutcome.done(mock(EnginePracticeResult.class)));
        when(store.complete(eq(12L), eq("t1"), any(), any())).thenReturn(null);

        assertThatThrownBy(() -> service.analyze(7L, 5L, 12L))
                .extracting("errorCode").isEqualTo(ErrorCode.PRACTICE_NOT_FOUND);
    }

    private static PracticeClaim started(String analyzedKey) {
        return new PracticeClaim(true, null, "t1", 12L, "r1", analyzedKey, "M1", "기준은 95% 이상입니다");
    }

    private static PracticeView view(PracticeStatus status) {
        return new PracticeView(12L, 5L, "M1", 1, 0, "기준은 95% 이상입니다", status, null, LocalDateTime.now(), null);
    }
}
