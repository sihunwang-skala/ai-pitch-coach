package com.captainq.coach.live;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import jakarta.servlet.ServletInputStream;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;

class LiveControllerTest {
    private final LiveQaRelay relay = mock(LiveQaRelay.class);
    private final LiveController controller = new LiveController(relay);

    @Test
    void passesAudioUpToTheLimit() throws Exception {
        byte[] audio = new byte[LiveQaRelay.MAX_BYTES];
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.setContent(audio);

        controller.chunk(1L, "session", 0, request);

        verify(relay).receiveChunk(1L, "session", 0, audio);
    }

    @Test
    void rejectsLargeContentLengthWithoutReading() {
        MockHttpServletRequest request = new MockHttpServletRequest() {
            @Override
            public long getContentLengthLong() {
                return LiveQaRelay.MAX_BYTES + 1;
            }

            @Override
            public ServletInputStream getInputStream() {
                throw new AssertionError("Declared oversized body must not be read");
            }
        };

        assertTooLarge(request);
    }

    @Test
    void rejectsLargeStreamWithUnknownContentLength() {
        MockHttpServletRequest request = new MockHttpServletRequest() {
            @Override
            public long getContentLengthLong() {
                return -1;
            }
        };
        request.setContent(new byte[LiveQaRelay.MAX_BYTES + 1]);

        assertTooLarge(request);
    }

    private void assertTooLarge(MockHttpServletRequest request) {
        assertThatThrownBy(() -> controller.chunk(1L, "session", 0, request))
                .isInstanceOfSatisfying(BusinessException.class, exception ->
                        assertThat(exception.getErrorCode())
                                .isEqualTo(ErrorCode.LIVE_AUDIO_TOO_LARGE));
        verifyNoInteractions(relay);
    }
}
