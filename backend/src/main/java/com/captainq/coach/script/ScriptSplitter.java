package com.captainq.coach.script;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 발표 대본 글을 장마다 나눔 (자료 올리기의 '발표 대본 (선택)', 12/3).
 * 1. 장 표시가 있으면 그걸로: 줄 맨 앞의 "[슬라이드 3]" "[3장]" "슬라이드 3" "Slide 3:" "3장." "3페이지" 같은 것
 *    (백엔드가 엔진에 보내는 "[슬라이드 N]" 모양과 같은 표시도 받음). 첫 표시 앞의 글(대본 제목 등)은 버림
 * 2. 표시가 없으면 문단(빈 줄로 나뉜 덩어리, 빈 줄이 없으면 줄)을 차례대로 장 수만큼 글자 수가 비슷하게 나눔
 * ※ "1. 서론" 같은 번호 목록은 장 표시로 보지 않음 (장·슬라이드·페이지 같은 말이 있어야 함)
 */
public final class ScriptSplitter {

    private static final Pattern MARKER = Pattern.compile(
            "^\\s*\\[?\\s*(?:(?:슬라이드|장표|slide|page|페이지)\\s*#?\\s*(\\d{1,3})|(\\d{1,3})\\s*(?:장|페이지|쪽|번\\s*슬라이드))"
                    + "\\s*\\]?\\s*[:.)\\-–]?\\s*(.*)$",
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
                current = Integer.parseInt(matcher.group(1) != null ? matcher.group(1) : matcher.group(2));
                StringBuilder body = byMarker.computeIfAbsent(current, no -> new StringBuilder());
                appendLine(body, matcher.group(3));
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
                if (no < 1 || no > slideCount) {
                    ignored.add(no);
                } else if (!body.isEmpty()) {
                    texts.put(no, body);
                }
            });
            return new Result(SplitBy.MARKER, texts, ignored);
        }
        return new Result(SplitBy.ORDER, byOrder(normalized, slideCount), List.of());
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
