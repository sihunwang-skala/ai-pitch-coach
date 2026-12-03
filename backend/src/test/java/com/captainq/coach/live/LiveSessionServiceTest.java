package com.captainq.coach.live;

import com.captainq.coach.BackendApplication;
import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.time.LocalDateTime;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * 실시간 받아쓰기 세션 저장을 임시 PostgreSQL에서 확인: 넘긴 위치·조각 수, 끝 처리, 회차 잇기, 제안 지우기.
 * 엔진은 부르지 않음(LiveSessionService만). Docker가 없으면 건너뜀
 */
@Testcontainers(disabledWithoutDocker = true)
class LiveSessionServiceTest {

    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18");

    private static ConfigurableApplicationContext app;
    private static LiveSessionService service;

    @BeforeAll
    static void startBackend() {
        app = new SpringApplicationBuilder(BackendApplication.class)
                .web(WebApplicationType.NONE)
                .run("--spring.datasource.url=" + POSTGRES.getJdbcUrl(),
                        "--spring.datasource.username=" + POSTGRES.getUsername(),
                        "--spring.datasource.password=" + POSTGRES.getPassword(),
                        "--spring.jpa.show-sql=false",
                        "--analysis.poll-interval-ms=3600000"); // 시험 중에 서버 주기 확인(엔진 호출)이 돌지 않게
        service = app.getBean(LiveSessionService.class);
    }

    @AfterAll
    static void stopBackend() {
        app.close();
    }

    @Test
    void 넘긴_위치는_앞으로만_가고_끝은_한_번만() {
        Long proposalId = saveProposal();
        String liveId = service.reserve(proposalId, java.util.UUID.randomUUID()).liveId();
        service.markQaStarted(proposalId, liveId);

        service.recordChunk(proposalId, liveId, 20.0);
        service.markSent(proposalId, liveId, 12.4);
        service.recordChunk(proposalId, liveId, 40.0);
        service.markSent(proposalId, liveId, 10.0); // 늦게 끝난 요청 → 뒤로 안 감
        LiveSessionService.LiveState state = service.checkOpen(proposalId, liveId);

        assertThat(state.qaStarted()).isTrue();
        assertThat(state.nextSince()).isEqualTo(12.4);

        LiveSessionService.LiveEnd first = service.end(proposalId, liveId);
        assertThat(service.currentState(proposalId, liveId).nextSince()).isEqualTo(12.4); // 끝난 뒤에도 읽힘 (늦은 보내기용)
        LiveSessionService.LiveEnd second = service.end(proposalId, liveId);

        assertThat(first.alreadyEnded()).isFalse();
        assertThat(first.chunkCount()).isEqualTo(2);
        assertThat(first.recordedSec()).isEqualTo(40.0);
        assertThat(second.alreadyEnded()).isTrue();
        assertThatThrownBy(() -> service.checkOpen(proposalId, liveId))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.LIVE_SESSION_ENDED);
    }

    @Test
    void 다른_제안의_세션은_없는_것처럼() {
        Long proposalId = saveProposal();
        String liveId = service.reserve(proposalId, java.util.UUID.randomUUID()).liveId();

        assertThatThrownBy(() -> service.checkOpen(saveProposal(), liveId))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.LIVE_SESSION_NOT_FOUND);
    }

    @Test
    void 분석_시작_때_이어_둔_회차로_세션을_찾음() {
        Long proposalId = saveProposal();
        String liveId = service.reserve(proposalId, java.util.UUID.randomUUID()).liveId();

        assertThat(service.linkAttempt(proposalId, liveId, 99L)).isTrue();
        assertThat(service.linkAttempt(saveProposal(), liveId, 100L)).isFalse(); // 다른 제안이 같은 번호를 넣어도 무시

        assertThat(service.findLiveIdForAttempt(99L)).contains(liveId);
        assertThat(service.findLiveIdForAttempt(100L)).isEmpty();
    }

    @Test
    void 이미_다른_회차에_이어진_세션은_다시_잇지_않음() { // 보안 점검 #34 — 한 받아쓰기가 두 회차 리포트에 들어가지 않게
        Long proposalId = saveProposal();
        String liveId = service.reserve(proposalId, java.util.UUID.randomUUID()).liveId();

        assertThat(service.linkAttempt(proposalId, liveId, 99L)).isTrue();
        assertThat(service.linkAttempt(proposalId, liveId, 99L)).isTrue(); // 같은 회차를 다시 시작하면 그대로
        assertThat(service.linkAttempt(proposalId, liveId, 100L)).isFalse();

        assertThat(service.findLiveIdForAttempt(99L)).contains(liveId);
        assertThat(service.findLiveIdForAttempt(100L)).isEmpty();
    }

    @Test
    void 제안을_지우면_세션도_같이_지워짐() { // ON DELETE CASCADE
        Long proposalId = saveProposal();
        String liveId = service.reserve(proposalId, java.util.UUID.randomUUID()).liveId();

        app.getBean(ProposalRepository.class).deleteById(proposalId);

        assertThat(app.getBean(LiveSessionRepository.class).findByEngineLiveId(liveId)).isEmpty();
    }

    @Test
    void 질의응답_발표는_마지막으로_분석이_끝난_회차_녹화면_liveId_올린_영상이면_attempt_번호() {
        Long proposalId = saveProposal();
        Proposal proposal = app.getBean(ProposalRepository.class).findById(proposalId).orElseThrow();
        AttemptRepository attempts = app.getBean(AttemptRepository.class);
        Long recorded = attempts.save(Attempt.imported(proposal, 1, "engine-1", "0.9", 4.0, 300.0, LocalDateTime.now(), "{\"n\": 1}")).getId();
        String liveId = service.reserve(proposalId, java.util.UUID.randomUUID()).liveId();
        service.linkAttempt(proposalId, liveId, recorded);

        assertThat(service.findLatestDoneTalk(proposalId)).get()
                .extracting(LiveSessionService.QaTalkSource::talkId).isEqualTo(liveId);

        Long uploaded = attempts.save(Attempt.imported(proposal, 2, "engine-2", "0.9", 4.0, 300.0, LocalDateTime.now(), "{\"n\": 2}")).getId();
        LiveSessionService.QaTalkSource latest = service.findLatestDoneTalk(proposalId).orElseThrow();
        assertThat(latest.talkId()).isEqualTo("attempt-" + uploaded); // 실시간 받아쓰기 없이 올린 영상
        assertThat(latest.reportJson()).isEqualTo("{\"n\": 2}");
        Long other = saveProposal();
        assertThat(service.ownsDoneTalk(proposalId, liveId)).isTrue();
        assertThat(service.ownsDoneTalk(other, liveId)).isFalse();
        assertThat(service.ownsDoneTalk(proposalId, "attempt-" + uploaded)).isTrue();
        assertThat(service.ownsDoneTalk(other, "attempt-" + uploaded)).isFalse();
        assertThat(service.ownsDoneTalk(proposalId, "attempt-" + recorded)).isFalse();
        assertThat(service.findLatestDoneTalk(other)).isEmpty(); // 끝난 회차가 없음
    }

    @Test
    void 지난_연습을_나중에_보관해도_최근에_끝난_리포트를_복원() {
        Long proposalId = saveProposal();
        QaReportStore store = app.getBean(QaReportStore.class);
        String recent = "{\"practice\":2,\"practiced_at\":\"2026-12-02T01:00:00+00:00\"}";
        String older = "{\"practice\":1,\"practiced_at\":\"2026-12-01T01:00:00+00:00\"}";
        store.saveReport(proposalId, "new", 2, recent);
        store.saveReport(proposalId, "old", 1, older);
        assertThat(store.findLatestReport(proposalId)).contains(recent);
        assertThat(store.findReport(proposalId, "old", 1)).contains(older);

        Long legacy = saveProposal();
        store.saveReport(legacy, "legacy", 1, "{\"practice\":1}");
        assertThat(store.findLatestReport(legacy)).contains("{\"practice\":1}");
    }

    @Test
    void 멱등키와_계정_한도가_같은_사용자의_다른_제안에서도_원자적으로_적용됨() throws Exception {
        var users = app.getBean(com.captainq.coach.auth.UserRepository.class);
        Long owner = users.save(com.captainq.coach.auth.User.withPassword("live-limit@local.invalid", "연습", "hash")).getId();
        var proposals = app.getBean(ProposalRepository.class);
        Proposal a = Proposal.builder().title("첫 제안").build(), b = Proposal.builder().title("둘째 제안").build();
        a.assignOwner(owner);
        b.assignOwner(owner);
        Long aid = proposals.save(a).getId(), bid = proposals.save(b).getId();
        var key = java.util.UUID.randomUUID();
        try (var workers = java.util.concurrent.Executors.newFixedThreadPool(2)) {
            var first = workers.submit(() -> service.reserve(aid, key));
            var second = workers.submit(() -> service.reserve(aid, key));
            assertThat(first.get().liveId()).isEqualTo(second.get().liveId());
        }
        service.reserve(bid, java.util.UUID.randomUUID());
        assertThatThrownBy(() -> service.reserve(aid, java.util.UUID.randomUUID()))
                .isInstanceOf(BusinessException.class).extracting("errorCode").isEqualTo(ErrorCode.LIVE_SESSION_LIMIT);
    }

    private static Long saveProposal() {
        return app.getBean(ProposalRepository.class).save(Proposal.builder().title("받아쓰기 시험").build()).getId();
    }
}
