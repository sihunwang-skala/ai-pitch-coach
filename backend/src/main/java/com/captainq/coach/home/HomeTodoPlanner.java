package com.captainq.coach.home;

import com.captainq.coach.attempt.ReportDigest;
import com.captainq.coach.home.dto.ProposalHomeView.HomeTodo;

import java.util.ArrayList;
import java.util.List;

/**
 * 제안 홈 "이어서 할 일" 고르기. 상태가 없어서 static 메서드만 (ReportEvidenceReader와 같은 모양)
 */
final class HomeTodoPlanner {

    static final int MAX_TODOS = 3; // 피그마 카드 줄 수
    static final int MAX_TITLE_MESSAGE_LENGTH = 20; // 할 일 제목에 넣는 메시지 글자 수. 넘으면 자르고 "…" (카드 한 줄)

    private HomeTodoPlanner() {
    }

    /**
     * @param slidesUploaded      발표 자료를 올렸는지
     * @param analyzing           분석 중인 회차가 있는지
     * @param latest              가장 최근 끝난 회차. 끝난 회차가 없으면 null
     * @param presentationMinutes 제한 시간(분). 안 정했으면 null
     * @param qaPracticed         질의응답 연습을 한 번이라도 했는지. 했으면 '질의응답 연습'을 권하지 않음 (홈 ④가 완료로 보임)
     */
    static List<HomeTodo> plan(boolean slidesUploaded, boolean analyzing, ReportDigest latest,
                               Integer presentationMinutes, boolean qaPracticed) {
        List<HomeTodo> todos = new ArrayList<>();
        if (!slidesUploaded) {
            todos.add(new HomeTodo("발표 자료 올리기", "슬라이드를 올리면 장별 시간과 빠뜨린 메시지를 볼 수 있어요.",
                    "자료 올리기", HomeTodoTarget.DOCUMENTS));
        }
        if (latest == null && !analyzing) {
            todos.add(new HomeTodo("첫 리허설 하기", "한 번 발표해 보면 무엇을 고칠지 알려 드려요.",
                    "리허설 시작", HomeTodoTarget.REHEARSAL));
        }
        // 첫 리허설을 분석하는 동안에도 질의응답은 열려 있음 (12/3 인서 님: 분석 중에 할 일이 비어 보였음)
        if (latest == null && analyzing && !qaPracticed) {
            todos.add(new HomeTodo("질의응답 연습", "리포트를 만드는 동안 예상 질문에 먼저 답해 봐요.",
                    "질의응답 연습하러 가기", HomeTodoTarget.QA));
        }
        if (latest != null) {
            if (latest.firstMissedMessage() != null) {
                todos.add(new HomeTodo("‘" + shorten(latest.firstMissedMessage()) + "’ 꼭 말하기",
                        "지난 리허설에서 빠뜨린 메시지예요.", "리허설 시작", HomeTodoTarget.REHEARSAL));
            }
            // 발표 시간·제한 시간 둘 다 있어야 비교 (Integer·Double이 null이면 숫자로 바꾸는 순간 NullPointerException)
            if (latest.durationSec() != null && presentationMinutes != null) {
                // 반올림한 초로 비교해야 900.4초가 "0초 초과"로 나오지 않음
                long overSec = Math.round(latest.durationSec()) - presentationMinutes * 60L;
                if (overSec > 0) {
                    todos.add(new HomeTodo(presentationMinutes + "분 안에 끝내기",
                            "지난 리허설은 제한보다 " + formatDuration(overSec) + " 길었어요.",
                            "리허설 시작", HomeTodoTarget.REHEARSAL));
                }
            }
            if (!qaPracticed) {
                todos.add(new HomeTodo("질의응답 연습", "발표 내용으로 예상 질문에 답해 봐요.", "연습 시작", HomeTodoTarget.QA));
            }
        }
        // 위가 먼저라 앞에서부터 MAX_TODOS개만. copyOf: 잘라 낸 목록(subList)은 원래 목록에 기대고 있어서 따로 떼어 냄
        return List.copyOf(todos.subList(0, Math.min(MAX_TODOS, todos.size())));
    }

    // 메시지가 길면 앞 MAX_TITLE_MESSAGE_LENGTH자 + "…" (#115 리뷰 3). 자른 끝의 공백은 뺌 ("보안 인증 …" 대신 "보안 인증…")
    static String shorten(String message) {
        String text = message.strip();
        return text.length() <= MAX_TITLE_MESSAGE_LENGTH
                ? text
                : text.substring(0, MAX_TITLE_MESSAGE_LENGTH).stripTrailing() + "…";
    }

    // 초 → "1분 20초" (0분이면 "20초", 딱 맞으면 "3분") — 프론트 utils/duration.formatDuration과 같은 글자
    static String formatDuration(long totalSec) {
        long minutes = totalSec / 60;
        long seconds = totalSec % 60;
        if (minutes == 0) {
            return seconds + "초";
        }
        return seconds == 0 ? minutes + "분" : minutes + "분 " + seconds + "초";
    }
}
