package com.captainq.coach.live;

import com.captainq.coach.BackendApplication;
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

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * 실시간 받아쓰기 세션 저장을 임시 PostgreSQL에서 확인: 조각을 이어 붙여 확정 글을 내고, 끝나면 전체 글을 넘기고 지움.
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
    void 조각을_이어_붙여_확정_글을_내고_끝나면_전체를_넘기고_지움() {
        Long proposalId = saveProposal();
        service.open(proposalId, "live-1");

        String first = service.saveChunk(proposalId, "live-1",
                List.of(new LiveWord("오늘", 1.0, 1.5), new LiveWord("시작합니다", 18.6, 19.6)), 0, 20.0);
        String second = service.saveChunk(proposalId, "live-1",
                List.of(new LiveWord("시작합니다", 18.5, 19.7), new LiveWord("먼저", 20.5, 21.0)), 17.5, 40.0);
        LiveSessionService.LiveEnd ended = service.end(proposalId, "live-1");

        assertThat(first).isEmpty(); // 첫 조각은 모두 대기
        assertThat(second).isEqualTo("오늘");
        assertThat(ended.transcript()).isEqualTo("오늘 시작합니다 먼저");
        assertThat(ended.chunkCount()).isEqualTo(2);
        LiveSession saved = app.getBean(LiveSessionRepository.class).findByEngineLiveId("live-1").orElseThrow();
        assertThat(saved.getConfirmedText()).isNull(); // 넘긴 뒤 전사 글을 남기지 않음
        assertThat(saved.getPendingWords()).isNull();
        assertThat(service.end(proposalId, "live-1").transcript()).isNull(); // 두 번째 끝은 다시 안 넘김
    }

    @Test
    void 끝난_세션에_늦게_온_조각과_다른_제안의_세션은_막음() {
        Long proposalId = saveProposal();
        Long otherId = saveProposal();
        service.open(proposalId, "live-2");
        service.end(proposalId, "live-2");

        assertThatThrownBy(() -> service.checkOpen(proposalId, "live-2"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.LIVE_SESSION_ENDED);
        assertThatThrownBy(() -> service.checkOpen(otherId, "live-2"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.LIVE_SESSION_NOT_FOUND);
    }

    @Test
    void 분석_시작_때_이어_둔_회차로_세션을_찾음() {
        Long proposalId = saveProposal();
        service.open(proposalId, "live-3");

        service.linkAttempt(proposalId, "live-3", 99L);
        service.linkAttempt(saveProposal(), "live-3", 100L); // 다른 제안이 같은 번호를 넣어도 무시

        assertThat(service.findLiveIdForAttempt(99L)).contains("live-3");
        assertThat(service.findLiveIdForAttempt(100L)).isEmpty();
    }

    private static Long saveProposal() {
        return app.getBean(ProposalRepository.class).save(Proposal.builder().title("받아쓰기 시험").build()).getId();
    }
}
