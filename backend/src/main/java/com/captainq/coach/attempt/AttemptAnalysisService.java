package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.AttemptStatusResponse;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineJob;
import com.captainq.coach.engine.dto.EngineReportHeader;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.video.Video;
import com.captainq.coach.video.VideoRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.json.JsonMapper;

import java.io.IOException;
import java.nio.charset.StandardCharsets;

/**
 * 우리 앱에서 올린 영상의 분석: 시작(엔진에 요청) → 상태 확인(엔진 진행 보고 결과 저장).
 * 가져오기(AttemptImportService)와 같은 구조 — 엔진·저장소 호출은 트랜잭션 밖, 저장만 AttemptService의 트랜잭션에서.
 * 그래서 이 클래스에는 일부러 @Transactional을 붙이지 않는다.
 */
@Slf4j
@Service
@RequiredArgsConstructor
public class AttemptAnalysisService {

    private static final int MAX_ANALYSIS_REQUESTS = 2; // 처음 요청 + 영상 주소 만료로 한 번 더

    private final AttemptRepository attemptRepository;
    private final ProposalRepository proposalRepository;
    private final VideoRepository videoRepository;
    private final AttemptService attemptService;
    private final EngineClient engineClient;
    private final ObjectStorage objectStorage;
    private final JsonMapper jsonMapper;

    // 분석 시작: timeline 저장 → 영상 받기 주소 발급 → 엔진에 요청 → 회차 ANALYZING
    public AttemptStatusResponse startAnalysis(Long proposalId, Long attemptId, Long videoId, MultipartFile timeline) {
        Attempt attempt = getAttemptEntity(proposalId, attemptId);
        if (attempt.getStatus() != AttemptStatus.UPLOADING) { // 이미 분석 중·끝난 회차에 또 요청하지 않게
            throw new BusinessException(ErrorCode.ATTEMPT_INVALID_STATUS);
        }
        Video video = videoRepository.findById(videoId)
                .filter(found -> found.getAttempt().getId().equals(attemptId)) // 다른 회차의 영상은 없는 것처럼
                .orElseThrow(() -> new BusinessException(ErrorCode.VIDEO_NOT_FOUND));
        if (!video.isUploaded()) {
            throw new BusinessException(ErrorCode.VIDEO_NOT_UPLOADED);
        }

        String timelineJson = readTimeline(timeline);
        String timelineKey = "videos/" + attemptId + "/" + videoId + "/timeline.json";
        objectStorage.put(timelineKey, timelineJson.getBytes(StandardCharsets.UTF_8), "application/json");

        String engineReportId = engineClient.requestAnalysis(
                objectStorage.createDownloadUrl(video.getStorageKey()), timelineJson,
                engineTitle(proposalId, attempt), attemptId);
        return attemptService.saveAnalysisStarted(attemptId, videoId, timelineKey, engineReportId);
    }

    /**
     * 회차 상태 (분석 중 화면이 5초마다). 분석 중이면 엔진에 진행을 묻고, 끝났으면 결과를 저장한다.
     * 따로 돌아가는 작업 없이, 화면이 물어볼 때마다 확인하는 방식 (폴링).
     */
    public AttemptStatusResponse refreshStatus(Long proposalId, Long attemptId) {
        Attempt attempt = getAttemptEntity(proposalId, attemptId);
        if (attempt.getStatus() != AttemptStatus.ANALYZING) { // 분석 중이 아니면 엔진에 물을 것 없음
            return AttemptStatusResponse.from(attempt);
        }

        EngineJob job;
        try {
            job = engineClient.fetchJob(attempt.getEngineReportId());
        } catch (BusinessException e) {
            if (e.getErrorCode() == ErrorCode.ENGINE_REPORT_NOT_FOUND) {
                // 엔진이 이 작업을 모름 (엔진 재시작 등으로 사라짐) → 기다려도 끝나지 않으니 실패로 끝냄
                log.warn("엔진에 분석 작업이 없음: attemptId={}", attemptId);
                return attemptService.saveAnalysisFailed(attemptId, AttemptFailReason.ANALYSIS_FAILED);
            }
            // 엔진이 잠깐 안 닿아도 분석이 실패한 건 아님 → 지금 상태 그대로 (화면은 다음 5초에 다시 물음)
            log.warn("엔진 진행 확인 실패, 다음에 다시: attemptId={}", attemptId);
            return AttemptStatusResponse.from(attempt);
        }

        // 영상 주소가 만료된 실패는 다시 요청하면 되는 "일시적" 실패라서 실패는 handleFailure에서 따로 봄
        if (job.isRunning()) {
            return AttemptStatusResponse.from(attempt);
        }
        if (job.isDone()) {
            return finishAnalysis(attempt);
        }
        return handleFailure(attempt);
    }

    // 끝난 분석의 리포트를 받아 저장 (가져오기와 같은 저장: 원본은 그대로, 맨 위 칸만 읽어 비교용 칸 채움)
    private AttemptStatusResponse finishAnalysis(Attempt attempt) {
        String reportJson = engineClient.fetchReport(attempt.getEngineReportId());
        EngineReportHeader header = parseHeader(reportJson);
        if (!header.isDone()) { // 작업은 done인데 리포트가 실패 표시면 실패로 처리
            return handleFailure(attempt);
        }
        return attemptService.saveAnalysisDone(attempt.getId(), header, reportJson);
    }

    // 실패: 영상 주소 만료면 한 번 다시 요청, 아니면 FAILED
    private AttemptStatusResponse handleFailure(Attempt attempt) {
        EngineReportHeader header;
        try {
            header = parseHeader(engineClient.fetchReport(attempt.getEngineReportId()));
        } catch (BusinessException e) {
            // 실패 이유(error.json)조차 못 읽으면 만료인지 알 수 없음 → 일반 실패로 끝냄 (폴링이 에러로 깨지지 않게)
            log.warn("실패한 분석의 이유를 읽지 못함: attemptId={} code={}", attempt.getId(), e.getErrorCode());
            return attemptService.saveAnalysisFailed(attempt.getId(), AttemptFailReason.ANALYSIS_FAILED);
        }
        log.warn("엔진 분석 실패: attemptId={} code={}", attempt.getId(),
                header.error() == null ? null : header.error().code()); // 엔진 원래 코드는 로그에만

        if (!header.isMediaUrlExpired()) {
            return attemptService.saveAnalysisFailed(attempt.getId(), AttemptFailReason.ANALYSIS_FAILED);
        }
        if (attempt.getAnalysisRequestCount() >= MAX_ANALYSIS_REQUESTS) { // 다시 요청한 것도 만료됨
            return attemptService.saveAnalysisFailed(attempt.getId(), AttemptFailReason.VIDEO_URL_EXPIRED);
        }
        return requestAgain(attempt);
    }

    // 같은 영상·timeline으로 다시 요청. 영상 받기 주소만 새로 발급 (인프라: 재분석은 저장된 것 재사용)
    private AttemptStatusResponse requestAgain(Attempt attempt) {
        Video video = videoRepository.findTopByAttemptIdAndTimelineKeyIsNotNullOrderByIdDesc(attempt.getId())
                .orElseThrow(() -> new BusinessException(ErrorCode.VIDEO_NOT_FOUND));
        String timelineJson = new String(objectStorage.get(video.getTimelineKey()), StandardCharsets.UTF_8);
        String engineReportId = engineClient.requestAnalysis(
                objectStorage.createDownloadUrl(video.getStorageKey()), timelineJson,
                engineTitle(attempt.getProposal().getId(), attempt), attempt.getId());
        log.info("영상 주소 만료로 분석 다시 요청: attemptId={}", attempt.getId());
        return attemptService.saveReanalysis(attempt.getId(), engineReportId);
    }

    // 브라우저가 보낸 timeline 파일 → 글자. JSON이 아니면 엔진이 못 읽으니 미리 400
    private String readTimeline(MultipartFile timeline) {
        try {
            String json = new String(timeline.getBytes(), StandardCharsets.UTF_8);
            jsonMapper.readTree(json); // 모양만 확인
            return json;
        } catch (IOException | JacksonException e) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
    }

    private EngineReportHeader parseHeader(String reportJson) {
        try {
            return jsonMapper.readValue(reportJson, EngineReportHeader.class);
        } catch (JacksonException e) {
            throw new BusinessException(ErrorCode.UNSUPPORTED_SCHEMA);
        }
    }

    // 엔진 화면 목록에 보일 이름. 제안은 LAZY라 트랜잭션 밖에서 제목을 꺼내지 않고 따로 조회
    private String engineTitle(Long proposalId, Attempt attempt) {
        String proposalTitle = proposalRepository.findById(proposalId)
                .map(proposal -> proposal.getTitle())
                .orElse("제안");
        return proposalTitle + " " + attempt.getAttemptNo() + "회차";
    }

    private Attempt getAttemptEntity(Long proposalId, Long attemptId) {
        return attemptRepository.findById(attemptId)
                .filter(found -> found.getProposal().getId().equals(proposalId))
                .orElseThrow(() -> new BusinessException(ErrorCode.ATTEMPT_NOT_FOUND));
    }
}
