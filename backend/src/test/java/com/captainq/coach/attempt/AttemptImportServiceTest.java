package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.AttemptImportRequest;
import com.captainq.coach.attempt.dto.ImportCandidateResponse;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineReportRow;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.NullAndEmptySource;
import org.junit.jupiter.params.provider.ValueSource;
import tools.jackson.databind.json.JsonMapper;

import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class AttemptImportServiceTest {
    private final EngineClient engine = mock(EngineClient.class);
    private final AttemptService attempts = mock(AttemptService.class);
    private final ProposalRepository proposals = mock(ProposalRepository.class);
    private final Proposal proposal = mock(Proposal.class);
    private final AttemptImportService service = new AttemptImportService(
            engine, attempts, mock(AttemptRepository.class), proposals, JsonMapper.builder().build());
    private final AttemptImportRequest request = new AttemptImportRequest("report");

    @BeforeEach
    void setUp() {
        when(proposals.findById(1L)).thenReturn(Optional.of(proposal));
    }

    @ParameterizedTest
    @NullAndEmptySource
    @ValueSource(strings = " ")
    void 연결_안_된_제안은_후보가_비고_가져오기는_거절한다(String id) {
        when(proposal.getEngineProjectId()).thenReturn(id);
        assertThat(service.getImportCandidates(1L)).isEmpty();
        assertImportRejected(ErrorCode.ENGINE_PROJECT_NOT_LINKED);
        verifyNoInteractions(engine, attempts);
    }

    @Test
    void 연결된_프로젝트의_리포트만_후보에_포함한다() {
        when(proposal.getEngineProjectId()).thenReturn("ours");
        when(engine.fetchReports("ours")).thenReturn(List.of(row("a", "ours"), row("b", "other"), row("c", null)));
        assertThat(service.getImportCandidates(1L)).extracting(ImportCandidateResponse::engineReportId)
                .containsExactly("a");
    }

    @ParameterizedTest
    @ValueSource(strings = {"{}", "{\"project_id\":\"other\"}"})
    void 발표_건이_없거나_다른_리포트는_거절한다(String json) {
        when(proposal.getEngineProjectId()).thenReturn("ours");
        when(engine.fetchProjectReport("ours", "report")).thenReturn(json);
        assertImportRejected(ErrorCode.REPORT_PROJECT_MISMATCH);
        verifyNoInteractions(attempts);
    }

    @Test
    void 같은_발표_건의_리포트를_저장한다() {
        String json = "{\"project_id\":\"ours\",\"id\":\"report\"}";
        when(proposal.getEngineProjectId()).thenReturn("ours");
        when(engine.fetchProjectReport("ours", "report")).thenReturn(json);
        service.importFromEngine(1L, request);
        verify(attempts).saveImported(eq(1L), eq("report"), any(), eq(json));
    }

    @ParameterizedTest
    @ValueSource(strings = {"{\"project_id\":\"ours\"}", "{\"project_id\":\"ours\",\"id\":\"other\"}"})
    void 요청한_ID와_다르면_저장하지_않는다(String json) {
        when(proposal.getEngineProjectId()).thenReturn("ours");
        when(engine.fetchProjectReport("ours", "report")).thenReturn(json);
        assertImportRejected(ErrorCode.REPORT_ID_MISMATCH);
        verifyNoInteractions(attempts);
    }

    private void assertImportRejected(ErrorCode expected) {
        assertThatThrownBy(() -> service.importFromEngine(1L, request))
                .isInstanceOfSatisfying(BusinessException.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo(expected));
    }

    private EngineReportRow row(String id, String project) {
        return new EngineReportRow(id, "DONE", id, null, null, null, project, null);
    }
}
