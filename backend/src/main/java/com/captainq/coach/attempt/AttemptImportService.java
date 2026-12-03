package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.AttemptImportRequest;
import com.captainq.coach.attempt.dto.AttemptImportResponse;
import com.captainq.coach.attempt.dto.ImportCandidateResponse;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineReportHeader;
import com.captainq.coach.engine.dto.EngineReportRow;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.json.JsonMapper;

import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Optional;
import java.util.Set;

/**
 * 엔진 결과 가져오기 (A+안: 영상 분석은 엔진 화면에서, 결과만 우리 DB로).
 * 엔진 호출(느림)은 트랜잭션 밖에서 하고, 저장만 AttemptService의 트랜잭션에서 한다 (컨벤션 5절).
 * 그래서 이 클래스에는 일부러 @Transactional을 붙이지 않는다.
 * 저장을 같은 클래스의 메서드로 두면 this.save()처럼 자기 자신을 부르게 되는데,
 * 그러면 Spring 프록시를 거치지 않아 @Transactional이 동작하지 않는다 → 그래서 클래스를 나눔.
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class AttemptImportService {

    private final EngineClient engineClient;
    private final AttemptService attemptService;
    private final AttemptRepository attemptRepository;
    private final ProposalRepository proposalRepository;
    private final JsonMapper jsonMapper;

    // "엔진 결과 불러오기" 목록 — 분석이 끝났고 아직 어느 회차로도 가져오지 않은 리포트, 최근 것부터
    public List<ImportCandidateResponse> getImportCandidates(Long proposalId) {
        Proposal proposal = getProposalEntity(proposalId);
        if (!StringUtils.hasText(proposal.getEngineProjectId())) {
            return List.of();
        }
        Set<String> importedIds = new HashSet<>(attemptRepository.findImportedReportIds(proposal.getEngineProjectId()));

        return engineClient.fetchReports(proposal.getEngineProjectId()).stream()
                .filter(row -> "DONE".equals(row.status()))
                .filter(row -> !importedIds.contains(row.engineReportId()))
                .filter(row -> proposal.getEngineProjectId().equals(row.engineProjectId()))
                .sorted(Comparator.comparing(EngineReportRow::createdAt,
                        Comparator.nullsLast(Comparator.reverseOrder())))
                .map(ImportCandidateResponse::from)
                .toList();
    }

    // 엔진 리포트 하나를 새 회차로 가져오기: 받기 → 검사 → 저장(트랜잭션)
    public AttemptImportResponse importFromEngine(Long proposalId, AttemptImportRequest request) {
        String engineReportId = request.engineReportId();

        // 연결된 프로젝트 범위 안에서만 원본을 요청한다.
        Proposal proposal = getProposalEntity(proposalId);
        if (!StringUtils.hasText(proposal.getEngineProjectId())) {
            throw new BusinessException(ErrorCode.ENGINE_PROJECT_NOT_LINKED);
        }
        // 엔진에서 원본 받기 (느릴 수 있음 → 트랜잭션 밖)
        String reportJson = engineClient.fetchProjectReport(proposal.getEngineProjectId(), engineReportId);

        // 원본에서 필요한 칸만 읽어 검사
        EngineReportHeader header = parseHeader(reportJson);
        if (header == null) {
            throw new BusinessException(ErrorCode.REPORT_ID_MISMATCH);
        }
        validate(proposal, header);
        if (!engineReportId.equals(header.engineReportId())) {
            throw new BusinessException(ErrorCode.REPORT_ID_MISMATCH);
        }

        // 저장만 트랜잭션 안에서
        try {
            Long attemptId = attemptService.saveImported(proposalId, engineReportId, header, reportJson);
            return new AttemptImportResponse(attemptId);
        } catch (DataIntegrityViolationException e) {
            // 두 가져오기가 정확히 동시에 저장되면 unique 제약(같은 리포트, 같은 회차 번호)에 걸림 → 500 대신 409
            log.warn("가져오기 저장 충돌: proposalId={} engineReportId={}", proposalId, engineReportId);
            throw new BusinessException(ErrorCode.ATTEMPT_IMPORT_CONFLICT);
        }
    }

    // report.json 원본 문자열에서 맨 위 칸만 읽기. JSON이 깨졌으면 우리가 읽을 수 없는 형식
    private EngineReportHeader parseHeader(String reportJson) {
        try {
            return jsonMapper.readValue(reportJson, EngineReportHeader.class);
        } catch (JacksonException e) {
            log.warn("엔진 리포트를 읽지 못함", e); // 원본 내용은 찍지 않음
            throw new BusinessException(ErrorCode.UNSUPPORTED_SCHEMA);
        }
    }

    // 가져와도 되는 리포트인지 검사
    private void validate(Proposal proposal, EngineReportHeader header) {
        if (!header.isSupportedSchema()) {
            throw new BusinessException(ErrorCode.UNSUPPORTED_SCHEMA);
        }
        if (!header.isDone()) {
            throw new BusinessException(ErrorCode.REPORT_NOT_DONE);
        }
        if (!proposal.getEngineProjectId().equals(header.engineProjectId())) {
            throw new BusinessException(ErrorCode.REPORT_PROJECT_MISMATCH);
        }
    }

    private Proposal getProposalEntity(Long proposalId) {
        return proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
    }
}
