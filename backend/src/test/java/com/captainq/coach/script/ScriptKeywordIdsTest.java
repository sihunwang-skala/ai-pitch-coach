package com.captainq.coach.script;

import com.captainq.coach.keymessage.EngineMessageIds;
import com.captainq.coach.script.dto.ScriptImportedFile;
import com.captainq.coach.script.dto.ScriptKeywordResponse;
import com.captainq.coach.script.dto.ScriptSlideResponse;
import com.captainq.coach.script.dto.ScriptView;
import org.junit.jupiter.api.Test;

import java.time.LocalDateTime;
import java.util.Arrays;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.tuple;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

// 스크립트 키워드에 엔진 메시지 ID 붙이기 (#330 사전 코칭이 이 ID로 GET·PUT coaching-plan을 부름)
class ScriptKeywordIdsTest {

    private final EngineMessageIds engineMessageIds = mock(EngineMessageIds.class);
    private final ScriptKeywordIds scriptKeywordIds = new ScriptKeywordIds(engineMessageIds);

    @Test
    void 키워드마다_엔진_메시지_ID를_붙이고_나머지_칸은_그대로() {
        ScriptSlideResponse slide = new ScriptSlideResponse(7, "전환", "", null, "무중단 전환", false, 2, null, 1);
        ScriptView view = new ScriptView(List.of(slide),
                List.of(new ScriptKeywordResponse(11L, "보안 인증", List.of(), 3, null),
                        new ScriptKeywordResponse(13L, "무중단 전환", List.of(7), 7, null)),
                2, 600, "3-v1", new ScriptImportedFile("대본.docx", LocalDateTime.of(2026, 12, 4, 14, 20)));
        when(engineMessageIds.idsFor(5L, List.of("보안 인증", "무중단 전환"))).thenReturn(Arrays.asList(null, "M4"));

        ScriptView attached = scriptKeywordIds.attach(5L, view);

        assertThat(attached.keywords()).extracting("id", "text", "slideNos", "coachingSlideNo", "messageId")
                .containsExactly(tuple(11L, "보안 인증", List.of(), 3, null), tuple(13L, "무중단 전환", List.of(7), 7, "M4"));
        assertThat(attached.slides()).containsExactly(slide);
        assertThat(attached.estimatedTotalSec()).isEqualTo(2);
        assertThat(attached.limitSec()).isEqualTo(600);
        assertThat(attached.slidesKey()).isEqualTo("3-v1");
        assertThat(attached.importedFile()).isEqualTo(view.importedFile()); // 올린 대본 기록도 그대로
    }

    @Test
    void 키워드가_없으면_그대로() {
        ScriptView view = new ScriptView(List.of(), List.of(), 0, null, null, null);
        when(engineMessageIds.idsFor(5L, List.of())).thenReturn(List.of());

        assertThat(scriptKeywordIds.attach(5L, view)).isEqualTo(view);
    }
}
