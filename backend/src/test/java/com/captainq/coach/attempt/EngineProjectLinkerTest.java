package com.captainq.coach.attempt;

import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 제안 ↔ 엔진 발표 건 연결 규칙
class EngineProjectLinkerTest {

    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final AttemptService attemptService = mock(AttemptService.class);
    private final EngineClient engineClient = mock(EngineClient.class);
    private final EngineProjectLinker linker = new EngineProjectLinker(proposalRepository, attemptService, engineClient);

    private final Proposal proposal = mock(Proposal.class);

    @BeforeEach
    void setUp() {
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(proposal.getTitle()).thenReturn("신사업 제안");
        when(proposal.getPresentationMinutes()).thenReturn(15);
    }

    @Test
    void 처음이면_엔진_발표_건을_만들어_연결함() {
        when(proposal.getEngineProjectId()).thenReturn(null);
        when(engineClient.createProject("신사업 제안", 15)).thenReturn("p1");
        when(attemptService.saveEngineProjectId(7L, "p1")).thenReturn("p1");

        assertThat(linker.ensureProject(7L)).isEqualTo("p1");
        verify(engineClient, never()).deleteProject(anyString());
    }

    @Test
    void 이미_연결돼_있으면_제목과_제한_시간만_맞춤() { // 제안 정보를 고쳤어도 다음 분석 때 엔진에 반영됨
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(true);

        assertThat(linker.ensureProject(7L)).isEqualTo("p1");
        verify(engineClient, never()).createProject(anyString(), org.mockito.ArgumentMatchers.any());
    }

    @Test
    void 엔진에서_발표_건이_사라졌으면_새로_만들어_바꿔_연결함() { // 엔진 데이터 초기화 등
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(false);
        when(engineClient.createProject("신사업 제안", 15)).thenReturn("p2");
        when(attemptService.replaceEngineProjectId(7L, "p1", "p2")).thenReturn("p2");

        assertThat(linker.ensureProject(7L)).isEqualTo("p2");
    }

    @Test
    void 동시에_다른_요청이_먼저_연결했으면_내가_만든_발표_건은_지움() { // 분석 시작이 두 번 겹친 경우
        when(proposal.getEngineProjectId()).thenReturn(null);
        when(engineClient.createProject("신사업 제안", 15)).thenReturn("p9");
        when(attemptService.saveEngineProjectId(7L, "p9")).thenReturn("p1"); // 먼저 저장된 번호

        assertThat(linker.ensureProject(7L)).isEqualTo("p1");
        verify(engineClient).deleteProject("p9");
    }

    @Test
    void 저장하다_제안이_사라졌으면_만든_발표_건을_지우고_에러를_올림() { // 첫 분석 중에 제안이 지워진 경우
        when(proposal.getEngineProjectId()).thenReturn(null);
        when(engineClient.createProject("신사업 제안", 15)).thenReturn("p1");
        when(attemptService.saveEngineProjectId(7L, "p1"))
                .thenThrow(new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));

        assertThatThrownBy(() -> linker.ensureProject(7L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);
        verify(engineClient).deleteProject("p1");
    }
}
