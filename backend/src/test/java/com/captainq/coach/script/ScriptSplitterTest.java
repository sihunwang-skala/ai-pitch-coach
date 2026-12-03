package com.captainq.coach.script;

import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

class ScriptSplitterTest {

    @Test
    void 장_표시가_있으면_그_장에_넣고_첫_표시_앞_글은_버림() {
        String text = """
                발표 대본 v3

                [슬라이드 1]
                안녕하십니까.
                [2장] 회사 소개입니다.
                저희는
                Slide 3: 마지막 장입니다.
                """;
        ScriptSplitter.Result result = ScriptSplitter.split(text, 3);

        assertThat(result.splitBy()).isEqualTo(ScriptSplitter.SplitBy.MARKER);
        assertThat(result.texts()).containsExactly(
                Map.entry(1, "안녕하십니까."),
                Map.entry(2, "회사 소개입니다.\n저희는"),
                Map.entry(3, "마지막 장입니다."));
        assertThat(result.ignored()).isEmpty();
    }

    @Test
    void 자료에_없는_장_번호는_ignored로() {
        ScriptSplitter.Result result = ScriptSplitter.split("[1장]\n하나\n[5장]\n다섯", 3);

        assertThat(result.texts()).containsExactly(Map.entry(1, "하나"));
        assertThat(result.ignored()).isEqualTo(List.of(5));
    }

    @Test
    void 번호_목록은_장_표시가_아님() {
        ScriptSplitter.Result result = ScriptSplitter.split("1. 서론\n\n2. 본론", 2);

        assertThat(result.splitBy()).isEqualTo(ScriptSplitter.SplitBy.ORDER);
        assertThat(result.texts()).containsExactly(Map.entry(1, "1. 서론"), Map.entry(2, "2. 본론"));
    }

    @Test
    void 표시가_없으면_문단을_차례대로_장_수만큼_나눔() {
        String text = "가가가가\n\n나나나나\n\n다다다다\n\n라라라라";
        ScriptSplitter.Result result = ScriptSplitter.split(text, 2);

        assertThat(result.texts()).containsExactly(
                Map.entry(1, "가가가가\n\n나나나나"),
                Map.entry(2, "다다다다\n\n라라라라"));
    }

    @Test
    void 문단이_장보다_적으면_앞_장부터_하나씩() {
        ScriptSplitter.Result result = ScriptSplitter.split("하나\n\n둘", 4);

        assertThat(result.texts()).containsExactly(Map.entry(1, "하나"), Map.entry(2, "둘"));
    }

    @Test
    void 문단이_장보다_많아도_마지막_장까지_채움() {
        ScriptSplitter.Result result = ScriptSplitter.split("a\nb\nc\nd\ne", 3);

        assertThat(result.texts()).hasSize(3);
        assertThat(String.join("\n", result.texts().values()).replace("\n\n", "\n")).isEqualTo("a\nb\nc\nd\ne");
    }
}
