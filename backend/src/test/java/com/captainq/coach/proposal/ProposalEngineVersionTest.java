package com.captainq.coach.proposal;

import com.captainq.coach.BackendApplication;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

import java.util.function.Supplier;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * 엔진에 보낸 버전 기록 쿼리를 임시 PostgreSQL에서 확인 (#149 인서 님).
 * 보내는 중에 문서가 지워지면(0 표시) 늦게 오는 "보냄" 기록이 0을 덮지 않는지. Docker가 없으면 건너뜀
 */
@Testcontainers(disabledWithoutDocker = true)
class ProposalEngineVersionTest {

    @Container
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:18");

    private static ConfigurableApplicationContext app;
    private static ProposalRepository proposalRepository;
    private static TransactionTemplate tx;

    @BeforeAll
    static void startBackend() {
        app = new SpringApplicationBuilder(BackendApplication.class)
                .web(WebApplicationType.NONE)
                .run("--spring.datasource.url=" + POSTGRES.getJdbcUrl(),
                        "--spring.datasource.username=" + POSTGRES.getUsername(),
                        "--spring.datasource.password=" + POSTGRES.getPassword(),
                        "--spring.jpa.show-sql=false",
                        "--analysis.poll-interval-ms=3600000"); // 시험 중에 서버 주기 확인(엔진 호출)이 돌지 않게
        proposalRepository = app.getBean(ProposalRepository.class);
        tx = new TransactionTemplate(app.getBean(PlatformTransactionManager.class));
    }

    @AfterAll
    static void stopBackend() {
        app.close();
    }

    @Test
    void 보내는_중에_지워지면_늦은_보냄_기록이_지운_표시를_덮지_않음() {
        Long id = linkedProposal("p1");

        // linker가 기록 null을 읽고 v2를 보내는 사이에 문서를 지움 → 0
        assertThat(inTx(() -> proposalRepository.markEngineSlidesRemoved(id))).isEqualTo(1);
        // linker의 늦은 기록(읽은 값 null → 2)은 남지 않음
        assertThat(inTx(() -> proposalRepository.markEngineSlidesSent(id, "p1", null, 2))).isZero();
        assertThat(slidesVersion(id)).isZero();

        // 다음 분석: 0을 읽고 다시 올린 v1을 보냄 → 남음
        assertThat(inTx(() -> proposalRepository.markEngineSlidesSent(id, "p1", 0, 1))).isEqualTo(1);
        assertThat(slidesVersion(id)).isEqualTo(1);
    }

    @Test
    void 지운_뒤_엔진에서_비우면_null로_돌아감() {
        Long id = linkedProposal("p2");
        inTx(() -> proposalRepository.markEngineRfpSent(id, "p2", null, 3));
        inTx(() -> proposalRepository.markEngineRfpRemoved(id));

        assertThat(inTx(() -> proposalRepository.markEngineRfpSent(id, "p2", 0, null))).isEqualTo(1);
        assertThat(proposalRepository.findById(id).orElseThrow().getEngineRfpVersion()).isNull();
    }

    @Test
    void 발표_건이_없는_제안은_지워도_표시하지_않음() { // 엔진에 보낸 것이 없음
        Long id = proposalRepository.save(Proposal.builder().title("연결 전").build()).getId();

        assertThat(inTx(() -> proposalRepository.markEngineProposalDocRemoved(id))).isZero();
        assertThat(proposalRepository.findById(id).orElseThrow().getEngineProposalDocVersion()).isNull();
    }

    private static Long linkedProposal(String engineProjectId) {
        Long id = proposalRepository.save(Proposal.builder().title("버전 시험").build()).getId();
        inTx(() -> proposalRepository.linkEngineProjectIfAbsent(id, engineProjectId));
        return id;
    }

    private static Integer slidesVersion(Long id) {
        return proposalRepository.findById(id).orElseThrow().getEngineSlidesVersion();
    }

    private static int inTx(Supplier<Integer> update) {
        Integer changed = tx.execute(status -> update.get());
        return changed == null ? 0 : changed;
    }
}
