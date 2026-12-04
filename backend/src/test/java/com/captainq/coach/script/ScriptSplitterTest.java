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

    // #306 승민 님·은주 님: "N장…"으로 시작하는 본문 문장은 장 표시가 아님 → 표시 없는 대본이 MARKER로 바뀌어 글이 버려지면 안 됨
    @org.junit.jupiter.params.ParameterizedTest
    @org.junit.jupiter.params.provider.ValueSource(strings = {
            "2장의 그래프를 보시면 매출이 늘었습니다.",
            "3쪽짜리 요약을 먼저 보겠습니다",
            "10장 넘는 자료를 준비했습니다",
            "Page 2 of the report shows",
            "슬라이드 2에서 보신 것처럼 비용이 줄었습니다",
            "Slide 3 shows our growth"})
    void 장_번호로_시작하는_본문_문장은_장_표시가_아님(String sentence) {
        String text = "첫 문단입니다.\n\n" + sentence + "\n\n마지막 문단입니다.";
        ScriptSplitter.Result result = ScriptSplitter.split(text, 3);

        assertThat(result.splitBy()).isEqualTo(ScriptSplitter.SplitBy.ORDER);
        assertThat(result.texts()).containsExactly(
                Map.entry(1, "첫 문단입니다."), Map.entry(2, sentence), Map.entry(3, "마지막 문단입니다."));
    }

    @org.junit.jupiter.params.ParameterizedTest
    @org.junit.jupiter.params.provider.ValueSource(strings = {
            "[2장] 회사 소개입니다.", "[슬라이드 2]", "슬라이드 2", "Slide 2:", "2장.", "2장 - 회사 소개입니다.", "2페이지"})
    void 구분_기호가_오거나_대괄호로_감싼_표시는_장_표시(String line) {
        ScriptSplitter.Result result = ScriptSplitter.split(line + "\n회사 소개입니다.", 3);

        assertThat(result.splitBy()).isEqualTo(ScriptSplitter.SplitBy.MARKER);
        assertThat(result.texts()).containsOnlyKeys(2);
        assertThat(result.texts().get(2)).endsWith("회사 소개입니다.");
    }

    @Test
    void 영장_표시는_알리지_않고_버림() {
        ScriptSplitter.Result result = ScriptSplitter.split("[0장]\n표지\n[1장]\n하나", 3);

        assertThat(result.texts()).containsExactly(Map.entry(1, "하나"));
        assertThat(result.ignored()).isEmpty();
    }

    @Test
    void 자료_이름을_붙인_쪽_표시와_내보내기_모양도_장_표시이고_제목은_버림() {
        String text = """
                PDF 1쪽 · 제안 소개

                안녕하세요. 워런 스트리트 40-50번지 개발 제안을 소개하겠습니다.

                PDF 2쪽 · 사업 배경
                지역 주민의 집입니다.
                [3장 · 마무리]
                감사합니다.
                """;
        ScriptSplitter.Result result = ScriptSplitter.split(text, 3);

        assertThat(result.splitBy()).isEqualTo(ScriptSplitter.SplitBy.MARKER);
        assertThat(result.texts()).containsExactly(
                Map.entry(1, "안녕하세요. 워런 스트리트 40-50번지 개발 제안을 소개하겠습니다."),
                Map.entry(2, "지역 주민의 집입니다."),
                Map.entry(3, "감사합니다."));
    }

    @org.junit.jupiter.params.ParameterizedTest
    @org.junit.jupiter.params.provider.ValueSource(strings = {
            "PDF 파일을 열어 보시면 됩니다",
            "PDF 2쪽에 나와 있듯이 비용이 줄었습니다"})
    void 자료_이름으로_시작하는_본문_문장은_장_표시가_아님(String sentence) {
        String text = "첫 문단입니다.\n\n" + sentence + "\n\n마지막 문단입니다.";
        ScriptSplitter.Result result = ScriptSplitter.split(text, 3);

        assertThat(result.splitBy()).isEqualTo(ScriptSplitter.SplitBy.ORDER);
    }
}
