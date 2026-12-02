package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.ReportEvidence;
import com.captainq.coach.attempt.dto.ReportEvidence.Endings;
import com.captainq.coach.attempt.dto.ReportEvidence.Habits;
import com.captainq.coach.attempt.dto.ReportEvidence.MessageCheck;
import com.captainq.coach.attempt.dto.ReportEvidence.Messages;
import com.captainq.coach.attempt.dto.ReportEvidence.NumberMismatch;
import com.captainq.coach.attempt.dto.ReportEvidence.NumberScreenEvidence;
import com.captainq.coach.attempt.dto.ReportEvidence.Numbers;
import com.captainq.coach.attempt.dto.ReportEvidence.Opener;
import com.captainq.coach.attempt.dto.ReportEvidence.Phrase;
import com.captainq.coach.attempt.dto.ReportEvidence.Repeat;
import tools.jackson.databind.JsonNode;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * report.json → 근거 카드 셋(ReportEvidence). ReportAssembler가 부름.
 * ReportAssembler가 너무 길어져서 따로 뺌. 상태가 없어서 static 메서드만 둠 (Java의 Math 같은 유틸 클래스)
 * 칸 설명은 ai/analysis-engine/docs/report_json_형식_1.0.md 1절(habits), analysis/crosscheck.py(check_numbers), llm.judge_messages
 */
final class ReportEvidenceReader {

    private static final String OUR_DOCUMENT = "제안서"; // 엔진 crosscheck가 우리 문서 쪽에 붙이는 이름
    // 엔진 글 "메시지의 숫자(90%, 7개월)를 말하지 않음 — 일부만 전달"에서 괄호 안 숫자
    private static final Pattern MISSED_NUMBER = Pattern.compile("^메시지의 숫자\\((.+)\\)를 말하지 않음");
    // J1은 PDF 공백 자리에 남은 제어 문자를 이미 일반 공백으로 바꾼다.
    private static final Pattern PDF_WORD_SPACING = Pattern.compile("[\\x00-\\x08\\x0b\\x0e-\\x1f]");

    private ReportEvidenceReader() {
    }

    static ReportEvidence read(JsonNode report) {
        return new ReportEvidence(messages(report.path("messages")), numbers(report.path("crosscheck"),
                report.path("transcript"), report.path("slide_number_checks").path("findings")),
                habits(report.path("habits")));
    }

    // messages = {checks: [{id, text, pass, quote, t, reason …}], delivered, total} 또는 null(메시지를 안 정함)
    private static Messages messages(JsonNode messages) {
        JsonNode checks = messages.path("checks");
        if (!checks.isArray() || checks.isEmpty()) {
            return null;
        }
        List<MessageCheck> missed = new ArrayList<>();
        List<MessageCheck> delivered = new ArrayList<>();
        for (JsonNode check : checks) {
            boolean passed = check.path("pass").asBoolean(false); // 칸이 없으면 누락으로 셈 (회차 비교와 같은 규칙)
            MessageCheck view = new MessageCheck(text(check.path("id")), text(check.path("text")),
                    passed ? blankToNull(text(check.path("quote"))) : null,
                    passed ? number(check.path("t")) : null,
                    passed ? blankToNull(text(check.path("reason"))) : missedReason(check));
            (passed ? delivered : missed).add(view);
        }
        delivered.sort(Comparator.comparing(MessageCheck::startSec, Comparator.nullsLast(Comparator.naturalOrder())));
        return new Messages(checks.size(), missed, delivered);
    }

    // 빠뜨린 메시지의 이유. AI는 "말했다"고 했는데 엔진이 코드로 확인해서 뒤집은 경우(인용이 전사문에 없음 · 메시지의 숫자를 빠뜨림 등)
    // reason에는 AI의 "전달했다" 설명이 남아 있어서 rejected를 먼저 씀 (엔진 llm.judge_messages)
    private static String missedReason(JsonNode check) {
        String rejected = blankToNull(text(check.path("rejected")));
        if (rejected == null) {
            return blankToNull(text(check.path("reason")));
        }
        return userReason(rejected);
    }

    // 엔진 rejected는 개발자용 글이라("다수결 1/3", "인용이 전사문에 없음" 등) 그대로 보여 주면 뜻을 모름 → 사용자 말로 바꿈.
    // 엔진 글이 바뀌어도 화면이 비지 않게, 모르는 글은 그대로 내림 (엔진 llm.judge_messages의 why)
    private static String userReason(String rejected) {
        if (rejected.startsWith("다수결")) { // 여러 번 물었는데 "말했다"가 과반이 못 됨
            return "AI 판단이 엇갈려서 말하지 않은 것으로 셌어요.";
        }
        if (rejected.startsWith("인용이 전사문에 없음")) { // AI가 낸 인용이 실제 발표에 없음 (지어낸 인용)
            return "AI가 말했다고 한 문장을 발표에서 찾지 못했어요.";
        }
        if (rejected.contains("낱말이 거의 겹치지 않음")) { // 인용은 있지만 메시지와 다른 내용
            return "AI가 고른 문장이 메시지와 다른 내용으로 보여요.";
        }
        Matcher number = MISSED_NUMBER.matcher(rejected);
        if (number.find()) { // 메시지는 말했는데 숫자를 빠뜨림 (#111)
            return "메시지의 숫자(" + number.group(1) + ")를 말하지 않아서 일부만 전달했어요.";
        }
        return rejected;
    }

    // crosscheck = {mismatches: [{t, said, sentence, source, doc, doc_frag, kind …}], matched, docs, ours?} 또는 null(문서 없음)
    private static Numbers numbers(JsonNode crosscheck, JsonNode transcript, JsonNode screenFindings) {
        if (!crosscheck.isObject()) {
            return null;
        }
        // 제안서가 없으면 엔진은 발표 자료 + 스크립트를 "우리 문서"로 쓰는데, mismatch.source에는 그래도 "제안서"라고 적음.
        // 그때 crosscheck.ours = "발표 자료·스크립트"가 붙어서 그 값으로 바꿈 (엔진 pipeline.py ⑥)
        String ours = blankToNull(text(crosscheck.path("ours")));
        List<NumberMismatch> mismatches = new ArrayList<>();
        for (JsonNode mismatch : crosscheck.path("mismatches")) {
            String source = text(mismatch.path("source"));
            if (ours != null && OUR_DOCUMENT.equals(source)) {
                source = ours;
            }
            ScreenMatch screen = OUR_DOCUMENT.equals(source) && "틀림".equals(text(mismatch.path("kind")))
                    ? screenMatch(mismatch, transcript, screenFindings) : null;
            mismatches.add(new NumberMismatch(text(mismatch.path("sentence")), text(mismatch.path("said")),
                    text(mismatch.path("kind")), source, text(mismatch.path("doc_frag")),
                    text(mismatch.path("doc")), screen == null ? number(mismatch.path("t")) : screen.speechSec(),
                    screen == null ? null : screen.evidence()));
        }
        mismatches.sort(Comparator.comparing(NumberMismatch::startSec,
                Comparator.nullsLast(Comparator.naturalOrder())));
        return new Numbers(crosscheck.path("matched").asInt(0), mismatches);
    }

    private record ScreenMatch(Double speechSec, NumberScreenEvidence evidence) {}

    // crosscheck.t는 문장 시작, slide_number_checks.t는 숫자를 발음한 시점이다.
    // 같은 발화 구간과 제안서 원문을 가리킬 때만 화면 근거를 붙인다.
    private static ScreenMatch screenMatch(JsonNode mismatch, JsonNode transcript, JsonNode findings) {
        if (!findings.isArray() || findings.isEmpty()) {
            return null;
        }
        String sentence = blankToNull(text(mismatch.path("sentence")));
        String said = blankToNull(text(mismatch.path("said")));
        String expected = blankToNull(text(mismatch.path("doc_frag")));
        String document = documentQuoteForMatch(mismatch.path("doc"));
        Double start = number(mismatch.path("t"));
        if (sentence == null || said == null || expected == null || document == null || start == null) {
            return null;
        }
        Double end = null;
        for (JsonNode row : transcript) {
            if (start.equals(number(row.path("start"))) && sentence.equals(text(row.path("text")))) {
                end = number(row.path("end"));
                break;
            }
        }
        if (end == null) {
            return null;
        }
        ScreenMatch match = null;
        for (JsonNode finding : findings) {
            JsonNode speech = finding.path("speech");
            JsonNode proposal = finding.path("proposal_ref");
            JsonNode screen = finding.path("screen_ref");
            Double at = number(finding.path("t"));
            int slide = finding.path("slide").asInt(0);
            String quote = blankToNull(text(screen.path("quote")));
            if (at == null || at < start || at >= end || slide < 1 || quote == null
                    || !sentence.equals(text(speech.path("quote"))) || !said.equals(text(speech.path("frag")))
                    || !expected.equals(text(proposal.path("frag")))
                    || !document.equals(documentQuoteForMatch(proposal.path("quote")))) {
                continue;
            }
            if (match != null) {
                return null; // 한 문장에 같은 값이 여러 번 나오면 짝을 확정할 수 없다.
            }
            match = new ScreenMatch(at, new NumberScreenEvidence(slide, quote));
        }
        return match;
    }

    private static String documentQuoteForMatch(JsonNode value) {
        String quote = text(value);
        return quote == null ? null : blankToNull(PDF_WORD_SPACING.matcher(quote).replaceAll(" ").strip());
    }

    // habits = {openers[], endings{}, phrases[], repeats[], …} (형식 1.2). 없으면 null
    private static Habits habits(JsonNode habits) {
        if (!habits.isObject()) {
            return null;
        }
        List<Opener> openers = new ArrayList<>();
        for (JsonNode opener : habits.path("openers")) {
            openers.add(new Opener(text(opener.path("word")), opener.path("count").asInt(0),
                    opener.path("script_count").asInt(0)));
        }
        openers.sort(Comparator.comparingInt(Opener::count).reversed());

        List<Phrase> phrases = new ArrayList<>();
        for (JsonNode phrase : habits.path("phrases")) {
            // 엔진은 형태소를 띄어 써서 줌("말씀 드리 면") → 화면에는 띄어쓰기를 빼라고 엔진 문서에 적혀 있음
            String text = text(phrase.path("text"));
            phrases.add(new Phrase(text == null ? null : text.replace(" ", ""), phrase.path("count").asInt(0),
                    phrase.path("script_count").asInt(0), number(phrase.path("per_min"))));
        }
        // 순서는 엔진 그대로 (대본보다 더 쓴 횟수 = count - script_count 순). count로 다시 줄 세우면 대본에 있는 말이 앞에 옴

        return new Habits(openers, phrases, repeats(habits.path("repeats")), endings(habits.path("endings")));
    }

    // repeats = [{word, t}, …] 나올 때마다 한 줄 → 같은 말끼리 세서 많은 것부터
    private static List<Repeat> repeats(JsonNode repeats) {
        Map<String, Integer> counts = new LinkedHashMap<>(); // 처음 나온 순서를 지켜서, 횟수가 같으면 먼저 나온 것이 앞
        for (JsonNode repeat : repeats) {
            String word = text(repeat.path("word"));
            if (word != null) {
                counts.merge(word, 1, Integer::sum);
            }
        }
        return counts.entrySet().stream()
                .map(entry -> new Repeat(entry.getKey(), entry.getValue()))
                .sorted(Comparator.comparingInt(Repeat::count).reversed())
                .toList();
    }

    // endings = {yo, nida, other, hedge: {count, script_count, flag, times}}. 문장이 없으면 빈 객체 → null
    private static Endings endings(JsonNode endings) {
        if (!endings.path("nida").isNumber() && !endings.path("yo").isNumber()) {
            return null;
        }
        JsonNode hedge = endings.path("hedge");
        return new Endings(endings.path("nida").asInt(0), endings.path("yo").asInt(0), endings.path("other").asInt(0),
                hedge.path("count").asInt(0), hedge.path("flag").asBoolean(false));
    }

    // ── 값 꺼내기: 칸이 없거나 타입이 다르면 null (ReportAssembler와 같은 규칙) ──

    private static Double number(JsonNode node) {
        return node.isNumber() ? node.asDouble() : null;
    }

    private static String text(JsonNode node) {
        return node.isString() ? node.asString() : null;
    }

    private static String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value;
    }
}
