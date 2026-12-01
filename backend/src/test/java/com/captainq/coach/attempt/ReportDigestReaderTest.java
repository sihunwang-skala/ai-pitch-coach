package com.captainq.coach.attempt;

import com.captainq.coach.proposal.Proposal;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

import java.time.LocalDateTime;

import static org.assertj.core.api.Assertions.assertThat;

// 끝난 회차 report.json → 제안 홈 숫자
class ReportDigestReaderTest {

    private final ReportDigestReader reader = new ReportDigestReader(JsonMapper.builder().build());

    private static Attempt attempt(int attemptNo, String reportJson) {
        return Attempt.imported(Proposal.builder().title("신사업 제안").build(), attemptNo, "engine-" + attemptNo,
                "0.9", 4.0, 300.0, LocalDateTime.of(2026, 11, 20, 10, 0), reportJson);
    }

    @Test
    void 메시지_말한_수와_첫_빠뜨린_메시지_군말_횟수와_기준_안_여부() {
        ReportDigest digest = reader.read(attempt(2, """
                {"messages": {"checks": [
                  {"id": "M1", "text": "6개월 안에 전환", "pass": true},
                  {"id": "M2", "text": "보안 인증 확보", "pass": false},
                  {"id": "M3", "text": "내부 서버 처리"}
                ]},
                 "metrics": {"filler_count": 14},
                 "items": {"delivery": {"parts": [
                   {"metric": "clarity", "score": 5.0},
                   {"metric": "filler_per_min", "score": 4.0}]}}}
                """));

        assertThat(digest.attemptNo()).isEqualTo(2);
        assertThat(digest.durationSec()).isEqualTo(300.0);
        assertThat(digest.messagesDelivered()).isEqualTo(1);
        assertThat(digest.messagesTotal()).isEqualTo(3); // pass가 없으면 누락 (회차 비교와 같은 규칙)
        assertThat(digest.firstMissedMessage()).isEqualTo("보안 인증 확보");
        assertThat(digest.fillerCount()).isEqualTo(14);
        assertThat(digest.fillerInRange()).isFalse(); // 4점 = 기준 밖
    }

    @Test
    void 옛_리포트는_군말을_사건_개수로_세고_없는_칸은_null() {
        ReportDigest digest = reader.read(attempt(1, """
                {"events": {"fillers": [{"t": 1.0}, {"t": 2.0}]}}
                """));

        assertThat(digest.fillerCount()).isEqualTo(2);
        assertThat(digest.messagesDelivered()).isNull(); // 메시지를 안 정하고 분석
        assertThat(digest.firstMissedMessage()).isNull();
        assertThat(digest.fillerInRange()).isNull();
    }

    @Test
    void 리포트를_읽지_못하면_숫자_칸이_모두_null이고_예외를_내지_않음() { // 홈 화면 전체를 실패시키지 않게
        ReportDigest digest = reader.read(attempt(1, "{깨진 json"));

        assertThat(digest.attemptNo()).isEqualTo(1);
        assertThat(digest.fillerCount()).isNull();
        assertThat(digest.messagesTotal()).isNull();
    }
}
