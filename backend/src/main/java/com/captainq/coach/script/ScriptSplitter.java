package com.captainq.coach.script;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 발표 대본 글을 장마다 나눔 (자료 올리기의 '발표 대본 (선택)', 12/3).
 * 1. 장 표시가 있으면 그걸로: 줄 맨 앞의 "[슬라이드 3]" "[3장] 제목" "슬라이드 3" "Slide 3:" "3장." "3페이지" 같은 것
 *    (감싸지 않은 표시는 뒤에 구분 기호가 오거나 줄이 끝날 때만 — "2장의 그래프를 보시면"은 본문)
 *    (백엔드가 엔진에 보내는 "[슬라이드 N]" 모양과 같은 표시도 받음). 첫 표시 앞의 글(대본 제목 등)은 버림
 * 2. 표시가 없으면 문단(빈 줄로 나뉜 덩어리, 빈 줄이 없으면 줄)을 차례대로 장 수만큼 글자 수가 비슷하게 나눔
 * ※ "1. 서론" 같은 번호 목록은 장 표시로 보지 않음 (장·슬라이드·페이지 같은 말이 있어야 함)
 * ※ "PDF 1쪽 · 제안 소개" (자료 이름을 앞에 붙인 표시)와 "[1장 · 제목]" (발표 스크립트 내보내기 모양)도 장 표시 (12/4 인서 님)
 *    가운뎃점(·) 뒤나 대괄호 안의 글은 장 제목이라 대본 글에 넣지 않음 — 넣으면 'AI로 고치기'가 이 줄을 지운 것을
 *    숫자(1쪽)를 뺀 것으로 보고 거절하고, 대본 글자 수로 장을 나누는 일도 어긋남
 */
public final class ScriptSplitter {

    // 장 표시 한 덩어리: "슬라이드 3" "Slide #3" "3장" "3페이지" "3쪽"
    private static final String MARK =
            "(?:(?:슬라이드|장표|slide|page|페이지)\\s*#?\\s*(\\d{1,3})|(\\d{1,3})\\s*(?:장|페이지|쪽|번\\s*슬라이드))";
    // 줄 맨 앞의 장 표시. 본문 문장("2장의 그래프를 보시면", "Slide 3 shows…")을 표시로 잡지 않게 (#306 승민 님·은주 님):
    //  - 대괄호로 감싼 표시("[2장] 회사 소개", "[슬라이드 3]")는 뒤에 무엇이 와도 받음
    //  - 감싸지 않은 표시는 뒤에 구분 기호(: . ) - –)가 오거나 줄이 끝날 때만 ("Slide 3:", "3장.", "슬라이드 3")
    //  - 표시 앞에 자료 이름(PDF·PPT)이 붙어도 받음 ("PDF 1쪽 · 제안 소개")
    //  - 대괄호 안에 가운뎃점·구분 기호 뒤 제목이 있어도 받음 ("[1장 · 제안 소개]") — 제목은 버림
    private static final String SOURCE = "(?:pdf|pptx?)?\\s*";
    private static final Pattern MARKER = Pattern.compile(
            "^\\s*(?:\\[\\s*" + SOURCE + MARK + "\\s*(?:[·|:\\-–][^\\]]*)?\\]\\s*[:.)\\-–]?|"
                    + SOURCE + MARK + "\\s*(?:[:.)\\-–·|]|$))\\s*(.*)$",
            Pattern.CASE_INSENSITIVE);

    private ScriptSplitter() {
    }

    public enum SplitBy { MARKER, ORDER }

    /**
     * @param texts   장 번호 → 글 (장 번호 순서). 글이 없는 장은 빠짐
     * @param ignored 표시는 있었는데 발표 자료에 없는 장 번호 (예: 10장짜리 자료에 [12장])
     */
    public record Result(SplitBy splitBy, Map<Integer, String> texts, List<Integer> ignored) {
    }

    public static Result split(String text, int slideCount) {
        String normalized = text.replace("\r\n", "\n").replace('\r', '\n');
        Map<Integer, StringBuilder> byMarker = new LinkedHashMap<>();
        Integer current = null;
        for (String line : normalized.split("\n", -1)) {
            Matcher matcher = MARKER.matcher(line);
            if (matcher.matches()) {
                current = Integer.parseInt(firstNonNull(matcher.group(1), matcher.group(2), matcher.group(3),
                        matcher.group(4)));
                StringBuilder body = byMarker.computeIfAbsent(current, no -> new StringBuilder());
                if (!isTitleAfterDot(line, matcher.start(5))) {
                    appendLine(body, matcher.group(5));
                }
                continue;
            }
            if (current != null) {
                appendLine(byMarker.get(current), line);
            }
        }
        if (!byMarker.isEmpty()) {
            Map<Integer, String> texts = new LinkedHashMap<>();
            List<Integer> ignored = new ArrayList<>();
            byMarker.keySet().stream().sorted().forEach(no -> {
                String body = byMarker.get(no).toString().strip();
                if (no < 1) {
                    return; // "[0장]"은 표지 등으로 쓴 표시라 알리지 않고 버림 (#306 은주 님)
                }
                if (no > slideCount) {
                    ignored.add(no);
                } else if (!body.isEmpty()) {
                    texts.put(no, body);
                }
            });
            return new Result(SplitBy.MARKER, texts, ignored);
        }
        return new Result(SplitBy.ORDER, byOrder(normalized, slideCount), List.of());
    }

    // 표시 뒤 글이 가운뎃점(·) 다음에 오면 장 제목 ("PDF 1쪽 · 제안 소개", "3장 · 회사 소개") — 대본 글이 아님
    private static boolean isTitleAfterDot(String line, int restStart) {
        int index = restStart - 1;
        while (index >= 0 && Character.isWhitespace(line.charAt(index))) {
            index--;
        }
        return index >= 0 && line.charAt(index) == '·';
    }

    // 문단을 차례대로 장 수만큼: 남은 글자를 남은 장 수로 나눈 양이 찰 때마다 다음 장으로 (한 문단을 두 장에 쪼개지는 않음)
    static Map<Integer, String> byOrder(String text, int slideCount) {
        List<String> blocks = new ArrayList<>();
        String[] paragraphs = text.strip().split("\\n\\s*\\n");
        for (String paragraph : paragraphs.length > 1 ? paragraphs : text.strip().split("\\n")) {
            if (!paragraph.isBlank()) {
                blocks.add(paragraph.strip());
            }
        }
        Map<Integer, String> texts = new LinkedHashMap<>();
        if (blocks.isEmpty() || slideCount < 1) {
            return texts;
        }
        int remainingChars = blocks.stream().mapToInt(String::length).sum();
        int slideNo = 1;
        StringBuilder body = new StringBuilder();
        for (int i = 0; i < blocks.size(); i++) {
            String block = blocks.get(i);
            appendBlock(body, block);
            remainingChars -= block.length();
            int blocksLeft = blocks.size() - i - 1;
            int slidesLeft = slideCount - slideNo;
            double target = (double) (body.length() + remainingChars) / (slidesLeft + 1);
            // 다음 장으로: 이 장이 몫만큼 찼거나, 남은 문단 수가 남은 장 수와 같아짐 (뒤쪽 장이 비지 않게)
            if (slidesLeft > 0 && (body.length() >= target || blocksLeft <= slidesLeft)) {
                texts.put(slideNo, body.toString());
                slideNo += 1;
                body = new StringBuilder();
            }
        }
        if (!body.isEmpty()) {
            texts.merge(slideNo, body.toString(), (before, after) -> before + "\n\n" + after);
        }
        return texts;
    }

    private static String firstNonNull(String... values) {
        for (String value : values) {
            if (value != null) {
                return value;
            }
        }
        throw new IllegalStateException("장 번호가 없는 표시");
    }

    private static void appendLine(StringBuilder body, String line) {
        if (line == null) {
            return;
        }
        if (!body.isEmpty()) {
            body.append('\n');
        }
        body.append(line);
    }

    private static void appendBlock(StringBuilder body, String block) {
        if (!body.isEmpty()) {
            body.append("\n\n");
        }
        body.append(block);
    }
}
