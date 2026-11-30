package com.captainq.coach.home;

import com.captainq.coach.attempt.ReportDigest;
import com.captainq.coach.home.dto.ProposalHomeView.HomeTodo;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.tuple;

// 제안 홈 "이어서 할 일"
class HomeTodoPlannerTest {

    // 끝난 회차 하나: 발표 시간, 첫 빠뜨린 메시지만 의미 있음
    private static ReportDigest done(Double durationSec, String firstMissed) {
        return new ReportDigest(1L, 1, durationSec, null, null, firstMissed, null, null);
    }

    @Test
    void 처음_만든_제안은_자료_올리기와_첫_리허설() {
        List<HomeTodo> todos = HomeTodoPlanner.plan(false, false, null, 15);

        assertThat(todos).extracting(HomeTodo::title, HomeTodo::target).containsExactly(
                tuple("발표 자료 올리기", HomeTodoTarget.DOCUMENTS),
                tuple("첫 리허설 하기", HomeTodoTarget.REHEARSAL));
    }

    @Test
    void 분석_중이면_첫_리허설을_권하지_않음() {
        assertThat(HomeTodoPlanner.plan(true, true, null, 15)).isEmpty();
    }

    @Test
    void 빠뜨린_메시지_시간_초과_질의응답_순서() {
        List<HomeTodo> todos = HomeTodoPlanner.plan(true, false, done(980.4, "보안 인증 확보"), 15);

        assertThat(todos).extracting(HomeTodo::title, HomeTodo::text, HomeTodo::action, HomeTodo::target)
                .containsExactly(
                        tuple("‘보안 인증 확보’ 꼭 말하기", "지난 리허설에서 빠뜨린 메시지예요.", "리허설 시작",
                                HomeTodoTarget.REHEARSAL),
                        tuple("15분 안에 끝내기", "지난 리허설은 제한보다 1분 20초 길었어요.", "리허설 시작", // 980초 − 900초
                                HomeTodoTarget.REHEARSAL),
                        tuple("질의응답 연습", "발표 내용으로 예상 질문에 답해 봐요.", "연습 시작", HomeTodoTarget.QA));
    }

    @Test
    void 제한_안에_끝냈거나_제한이_없으면_시간_할_일은_없음() {
        assertThat(HomeTodoPlanner.plan(true, false, done(900.0, null), 15))
                .extracting(HomeTodo::target).containsExactly(HomeTodoTarget.QA);
        assertThat(HomeTodoPlanner.plan(true, false, done(980.0, null), null))
                .extracting(HomeTodo::target).containsExactly(HomeTodoTarget.QA);
    }

    @Test
    void 최대_3개() { // 자료 없음 + 빠뜨린 메시지 + 시간 초과 + 질의응답 = 4개 → 앞의 3개
        List<HomeTodo> todos = HomeTodoPlanner.plan(false, false, done(980.0, "보안 인증 확보"), 15);

        assertThat(todos).extracting(HomeTodo::title)
                .containsExactly("발표 자료 올리기", "‘보안 인증 확보’ 꼭 말하기", "15분 안에 끝내기");
    }

    @Test
    void 초를_분_초_글자로() {
        assertThat(HomeTodoPlanner.formatDuration(80)).isEqualTo("1분 20초");
        assertThat(HomeTodoPlanner.formatDuration(20)).isEqualTo("20초");
        assertThat(HomeTodoPlanner.formatDuration(180)).isEqualTo("3분");
    }
}
