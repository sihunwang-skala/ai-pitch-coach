package com.captainq.coach.proposal;

import com.captainq.coach.document.DocumentType;
import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;

import static org.assertj.core.api.Assertions.assertThat;

// 문서를 지울 때 엔진에 보낸 버전 표시 (EngineProjectLinker가 다음 분석 때 엔진에서 비우는 기준)
class ProposalTest {

    @Test
    void 엔진에_보낸_종류를_지우면_0_안_보낸_종류는_그대로_null() {
        Proposal proposal = Proposal.builder().title("신사업 제안").build();
        ReflectionTestUtils.setField(proposal, "engineSlidesVersion", 2);

        proposal.markEngineDocumentRemoved(DocumentType.SLIDES);
        proposal.markEngineDocumentRemoved(DocumentType.RFP);

        assertThat(proposal.getEngineSlidesVersion()).isZero(); // 엔진에 v2가 남아 있음 → 다시 올린 v1과도 다름
        assertThat(proposal.getEngineRfpVersion()).isNull(); // 보낸 적 없음 → 엔진에 비울 것도 없음
    }
}
