package com.captainq.coach.attempt;

import com.captainq.coach.attempt.dto.AttemptStatusResponse;
import com.captainq.coach.coachingplan.CoachingPlanSnapshot;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.dto.EngineJob;
import com.captainq.coach.engine.dto.EngineReportHeader;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.live.LiveQaRelay;
import com.captainq.coach.proposal.PresentationStrategy;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.video.Video;
import com.captainq.coach.video.VideoRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.time.LocalDateTime;
import java.util.List;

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
    private final AnalysisProperties analysisProperties;
    private final EngineProjectLinker engineProjectLinker;
    private final LiveQaRelay liveQaRelay; // 실시간 받아쓰기 → Q&A: 회차 잇기·질문 재료 보내기 (실패해도 분석은 계속)
    private final CoachingPlanSnapshot coachingPlanSnapshot; // 회차에 고정한 사전 코칭 → timeline.coaching_plans (W-B8 C9)

    /** Save a completed upload and its browser measurements for later, without opening an engine project. */
    @org.springframework.transaction.annotation.Transactional
    public AttemptStatusResponse saveRecording(Long proposalId, Long attemptId, Long videoId, MultipartFile timeline) {
        Attempt attempt = attemptRepository.findByIdForUpdate(attemptId)
                .filter(found -> found.getProposal().getId().equals(proposalId))
                .orElseThrow(() -> new BusinessException(ErrorCode.ATTEMPT_NOT_FOUND));
        if (attempt.getStatus() != AttemptStatus.UPLOADING || attempt.getAnalysisClaimedAt() != null) {
            throw new BusinessException(ErrorCode.ATTEMPT_INVALID_STATUS);
        }
        Video video = uploadedVideo(attemptId, videoId);
        if (video.getTimelineKey() == null) {
            var saved = videoRepository.findTopByAttemptIdAndTimelineKeyIsNotNullOrderByIdDesc(attemptId);
            if (saved.isPresent()) throw new BusinessException(ErrorCode.ATTEMPT_INVALID_STATUS);
            String key = "videos/" + attemptId + "/" + videoId + "/timeline.json";
            byte[] json = jsonMapper.writeValueAsBytes(readTimeline(timeline));
            objectStorage.put(key, json, "application/json");
            video.assignTimelineKey(key);
        }
        return AttemptStatusResponse.from(attempt);
    }

    private ObjectNode savedTimeline(Video video) {
        if (video.getTimelineKey() == null) {
            // An older browser or an interrupted measurement upload may have saved only the video.
            ObjectNode empty = jsonMapper.createObjectNode();
            empty.putArray("frames");
            return empty;
        }
        byte[] data = objectStorage.get(video.getTimelineKey());
        if (data.length > TimelineLimits.MAX_BYTES) throw new BusinessException(ErrorCode.INVALID_INPUT);
        try {
            return TimelineLimits.read(new java.io.ByteArrayInputStream(data));
        } catch (JacksonException e) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
    }

    // 분석 시작: 확인 → DB에서 선점 → timeline 저장 → 영상 받기 주소 발급 → 엔진에 요청 → 회차 ANALYZING
    public AttemptStatusResponse startAnalysis(Long proposalId, Long attemptId, Long videoId, MultipartFile timeline) {
        return startAnalysis(proposalId, attemptId, videoId, timeline, () -> {});
    }

    AttemptStatusResponse startAnalysis(Long proposalId, Long attemptId, Long videoId, MultipartFile timeline,
                                        Runnable releaseUpload) {
        Attempt attempt = getAttemptEntity(proposalId, attemptId);
        if (attempt.getStatus() != AttemptStatus.UPLOADING) { // 같은 회차를 또 시작: 엔진을 다시 부르지 않고 지금 상태를 그대로
            return AttemptStatusResponse.from(attempt);
        }
        Video video = uploadedVideo(attemptId, videoId);
        var saved = videoRepository.findTopByAttemptIdAndTimelineKeyIsNotNullOrderByIdDesc(attemptId);
        if (saved.isPresent() && !saved.get().getId().equals(videoId)) {
            throw new BusinessException(ErrorCode.ATTEMPT_INVALID_STATUS);
        }
        ObjectNode timelineObject = timeline == null ? null : readTimeline(timeline);
        releaseUpload.run();
        if (timelineObject == null) timelineObject = savedTimeline(video);

        // 엔진을 부르기 전에 DB에서 선점: 같은 회차 요청이 동시에 와도 한 요청만 엔진을 부름 + 팀 전체 동시 분석 수 제한
        AnalysisClaim claim = attemptService.claimAnalysis(attemptId);
        if (!claim.claimed()) {
            return claim.current();
        }
        String engineReportId;
        String timelineKey = "videos/" + attemptId + "/" + videoId + "/timeline.json";
        // 엔진이 접수하고 응답만 사라져도, 다시 시작하면 같은 키라 엔진이 같은 작업을 돌려줌 (작업이 둘 생기지 않게)
        String requestKey = attempt.nextAnalysisRequestKey(videoId);
        try {
            engineReportId = requestEngine(proposalId, attempt, video, timelineObject, timelineKey, requestKey);
        } catch (RuntimeException e) {
            attemptService.releaseAnalysisClaim(attemptId, claim.token()); // 실패하면 선점을 풀어 다시 시작할 수 있게
            throw e;
        }
        try {
            return attemptService.saveAnalysisStarted(attemptId, claim.token(), videoId, timelineKey, engineReportId);
        } catch (BusinessException e) {
            // 선점이 만료돼 다른 요청이 넘겨받았으면 그쪽이 같은 키로 같은 작업을 받아 저장함 → 여기서는 내 선점만 풀고 끝
            attemptService.releaseAnalysisClaim(attemptId, claim.token());
            log.warn("분석 시작 저장 안 함(선점을 넘겨받은 요청이 있음): attemptId={} engineReportId={}", attemptId, engineReportId);
            throw e;
        }
    }

    private Video uploadedVideo(Long attemptId, Long videoId) {
        Video video = videoRepository.findById(videoId)
                .filter(found -> found.getAttempt().getId().equals(attemptId)) // 다른 회차의 영상은 없는 것처럼
                .orElseThrow(() -> new BusinessException(ErrorCode.VIDEO_NOT_FOUND));
        if (!video.isUploaded()) {
            throw new BusinessException(ErrorCode.VIDEO_NOT_UPLOADED);
        }

        return video;
    }

    // 엔진에 분석 요청: 엔진 발표 건 연결 → timeline 저장 → 영상 받기 주소 발급 → 요청. 엔진 리포트 id를 돌려줌
    private String requestEngine(Long proposalId, Attempt attempt, Video video, ObjectNode timelineObject,
                                 String timelineKey, String requestKey) {
        // 녹화 중 실시간 받아쓰기를 했으면(timeline.live_caption.live_id) 그 세션을 이 회차와 이어 둠 → 끝나면 질문 재료를 같은 발표로.
        // 이 제안·회차의 세션으로 확인 안 되면 받아쓰기 칸을 빼고 보냄 — 엔진이 남의 발표 받아쓰기를 이 리포트에 섞지 않게
        if (!liveQaRelay.linkAttempt(proposalId, timelineObject, attempt.getId())) {
            timelineObject.remove("live_caption");
        }
        // 엔진 발표 건(정답지)과 연결하고, 엔진이 그걸로 채점하게 timeline에 번호를 넣음 (안건 6 A)
        // 브라우저(엔진 리허설 화면 등)가 project_id를 보냈어도 서버가 아는 번호로 덮어씀 — 우리 제안의 정답지로 채점해야 해서
        timelineObject.put("project_id", engineProjectLinker.ensureProject(proposalId));
        // 사전 코칭 목표도 서버가 회차를 만들 때 고정한 값으로 덮어씀 (C9). 고른 것이 없는 회차·옛 회차는 [] → 엔진은 목표 없이 채점
        timelineObject.set("coaching_plans", jsonMapper.valueToTree(coachingPlanSnapshot.timelinePlans(attempt.getId())));
        // 발표 유형을 엔진의 상황(context)으로 넣음 (W-B2, 계약 C1·C3). 브라우저가 보낸 context는 project_id처럼 덮어씀.
        // 이 클래스는 트랜잭션이 없어 attempt.getProposal()의 지연 로딩 대신 제안을 다시 읽음
        PresentationStrategy strategy = proposalRepository.findById(proposalId)
                .map(Proposal::getPresentationStrategy).orElse(null);
        ArrayNode context = timelineObject.putArray("context");
        engineContext(strategy).forEach(context::add);
        // 저장소에도 이 글자를 저장해서, 영상 주소 만료로 다시 요청할 때도 같은 발표 건·같은 유형·같은 사전 코칭 목표로 채점됨 (회차별 기준 보존)
        String timelineJson = jsonMapper.writeValueAsString(timelineObject);
        objectStorage.put(timelineKey, timelineJson.getBytes(StandardCharsets.UTF_8), "application/json");

        return engineClient.requestAnalysis(
                objectStorage.createDownloadUrl(video.getStorageKey()), timelineJson,
                engineTitle(proposalId, attempt), attempt.getId(), requestKey);
    }

    /**
     * 회차 상태. 분석 중이면 엔진에 진행을 묻고, 끝났으면 결과를 저장한다.
     * 부르는 곳 두 군데: 분석 중 화면(5초마다)과 서버 주기 확인(AnalysisStatusPoller, 화면을 닫아도 결과가 저장되게).
     * 엔진·저장소가 잠깐 안 닿으면 상태를 그대로 두고, 기다려도 안 끝날 일이면 FAILED로 끝낸다 (화면에 502를 주지 않음).
     */
    public AttemptStatusResponse refreshStatus(Long proposalId, Long attemptId) {
        Attempt attempt = getAttemptEntity(proposalId, attemptId);
        if (attempt.getStatus() != AttemptStatus.ANALYZING) { // 분석 중이 아니면 엔진에 물을 것 없음
            return AttemptStatusResponse.from(attempt);
        }
        try {
            return checkEngine(attempt);
        } catch (BusinessException e) {
            if (isTemporary(e)) {
                // 잠깐 안 닿은 것뿐 분석이 실패한 건 아님 → 다음 확인에서 다시 (제한 시간이 지났으면 실패)
                log.warn("분석 진행 확인 실패, 다음에 다시: attemptId={} code={}", attemptId, e.getErrorCode());
                return waitOrGiveUp(attempt, null); // 엔진 단계를 모르니 stage는 비움
            }
            // 엔진이 작업·리포트를 모름(재시작 등), 리포트를 읽을 수 없음 → 기다려도 안 끝나니 실패로 끝냄
            log.warn("분석 결과를 처리하지 못해 실패로 끝냄: attemptId={} code={}", attemptId, e.getErrorCode());
            return attemptService.saveAnalysisFailed(attemptId, AttemptFailReason.ANALYSIS_FAILED);
        }
    }

    // 엔진 작업 상태에 따라: 진행 중이면 그대로, 끝났으면 저장, 실패면 이유를 봄
    // 영상 주소가 만료된 실패는 다시 요청하면 되는 실패라서 handleFailure에서 따로 봄
    private AttemptStatusResponse checkEngine(Attempt attempt) {
        EngineJob job = engineClient.fetchJob(attempt.getEngineReportId());
        if (job.isRunning()) {
            return waitOrGiveUp(attempt, job.stage());
        }
        if (job.isDone()) {
            return finishAnalysis(attempt);
        }
        return handleFailure(attempt, parseHeader(engineClient.fetchReport(attempt.getEngineReportId())));
    }

    // 아직 결과가 없음: 제한 시간 안이면 그대로 기다리고, 지났으면 실패로 끝냄 (엔진이 계속 안 닿거나 작업이 멈춘 경우)
    // 결과가 나온 회차는 여기 오지 않아서, 제한 시간 직후에 끝난 분석도 버리지 않음
    private AttemptStatusResponse waitOrGiveUp(Attempt attempt, String stage) {
        if (attempt.isAnalysisOverdue(analysisProperties.maxDuration(), LocalDateTime.now())) {
            log.warn("분석 제한 시간 초과: attemptId={}", attempt.getId());
            return attemptService.saveAnalysisFailed(attempt.getId(), AttemptFailReason.ANALYSIS_FAILED);
        }
        return AttemptStatusResponse.of(attempt, stage); // 엔진이 알려 준 분석 단계를 화면에 그대로
    }

    // 다음 확인에서 다시 해 볼 만한 실패 (엔진·저장소가 잠깐 안 닿음: 연결 실패·시간 초과·5xx)
    private static boolean isTemporary(BusinessException e) {
        return e.getErrorCode() == ErrorCode.ENGINE_UNAVAILABLE || e.getErrorCode() == ErrorCode.STORAGE_UNAVAILABLE;
    }

    // 끝난 분석의 리포트를 받아 저장 (가져오기와 같은 저장: 원본은 그대로, 맨 위 칸만 읽어 비교용 칸 채움)
    private AttemptStatusResponse finishAnalysis(Attempt attempt) {
        String reportJson = engineClient.fetchReport(attempt.getEngineReportId());
        EngineReportHeader header = parseHeader(reportJson);
        if (!header.isDone()) { // 작업은 done인데 리포트가 실패 표시면 실패로 처리
            return handleFailure(attempt, header);
        }
        if (!belongsTo(attempt, header)) { // 남의 리포트를 이 회차에 저장하지 않음
            return attemptService.saveAnalysisFailed(attempt.getId(), AttemptFailReason.ANALYSIS_FAILED);
        }
        AttemptStatusResponse done = attemptService.saveAnalysisDone(attempt.getId(), header, reportJson);
        liveQaRelay.sendQaMaterials(attempt.getId(), reportJson); // 저장이 끝난 뒤(트랜잭션 밖), 실패해도 결과에 영향 없음
        return done;
    }

    /**
     * 받은 리포트가 이 회차 것인지: 리포트 id · 회차(attemptId, 접수 때 보낸 값 그대로 돌아옴) · 엔진 발표 건(project_id = 이 제안)이
     * 모두 맞아야 함. 엔진이 중복 접수 키로 다른 제안의 작업을 돌려줬거나 다른 작업의 결과가 오면 저장하지 않음.
     * 옛 엔진이라 칸이 비어 있으면 그 칸은 보지 않음 (리포트 id는 늘 봄)
     */
    private boolean belongsTo(Attempt attempt, EngineReportHeader header) {
        // 제안을 다시 읽음: 이 클래스는 트랜잭션 밖이고(open-in-view도 꺼짐) attempt.getProposal()은 LAZY 프록시라
        // getEngineProjectId()를 부르면 LazyInitializationException. 다시 읽으면 분석 중 바뀐 발표 건 번호도 최신으로 봄
        String expectedProject = proposalRepository.findById(attempt.getProposal().getId())
                .map(proposal -> proposal.getEngineProjectId())
                .orElse(null);
        boolean sameReport = attempt.getEngineReportId().equals(header.engineReportId());
        boolean sameAttempt = header.attemptId() == null || header.attemptId().equals(String.valueOf(attempt.getId()));
        boolean sameProject = header.engineProjectId() == null || expectedProject == null
                || header.engineProjectId().equals(expectedProject);
        if (!(sameReport && sameAttempt && sameProject)) {
            log.warn("다른 회차·제안의 리포트라 저장하지 않음: attemptId={} report={} attempt={} project={}",
                    attempt.getId(), sameReport, sameAttempt, sameProject);
            return false;
        }
        boolean attemptUnchecked = header.attemptId() == null;
        boolean projectUnchecked = header.engineProjectId() == null || expectedProject == null;
        if (attemptUnchecked || projectUnchecked) { // 옛 엔진 리포트·발표 건을 못 읽은 리포트 → 리포트 id로만 저장. 나중에 추적할 수 있게 남김
            log.info("리포트 일부 칸은 대조하지 않고 저장: attemptId={} attemptUnchecked={} projectUnchecked={}",
                    attempt.getId(), attemptUnchecked, projectUnchecked);
        }
        return true;
    }

    // 실패: 영상 주소 만료면 한 번 다시 요청, 아니면 FAILED
    // 실패 이유(리포트)를 못 읽으면 refreshStatus가 받아서 처리 (잠깐 안 닿음 → 그대로, 그 밖 → ANALYSIS_FAILED)
    private AttemptStatusResponse handleFailure(Attempt attempt, EngineReportHeader header) {
        log.warn("엔진 분석 실패: attemptId={} code={}", attempt.getId(),
                header.error() == null ? null : header.error().code()); // 엔진 원래 코드는 로그에만

        if (!header.isMediaUrlExpired()) {
            String code = header.error() == null ? null : header.error().code();
            return attemptService.saveAnalysisFailed(attempt.getId(), AttemptFailReason.fromEngineCode(code));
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
        String timelineJson = jsonMapper.writeValueAsString(savedTimeline(video));
        // 새 접수라 새 멱등 키 (접수 번호 +1) — 만료로 실패한 작업을 돌려받지 않게
        String engineReportId = engineClient.requestAnalysis(
                objectStorage.createDownloadUrl(video.getStorageKey()), timelineJson,
                engineTitle(attempt.getProposal().getId(), attempt), attempt.getId(), attempt.nextAnalysisRequestKey(video.getId()));
        log.info("영상 주소 만료로 분석 다시 요청: attemptId={}", attempt.getId());
        return attemptService.saveReanalysis(attempt.getId(), attempt.getEngineReportId(), engineReportId);
    }

    // 브라우저가 보낸 timeline 파일 → JSON 객체. 객체가 아니면 엔진이 못 읽으니 미리 400
    private ObjectNode readTimeline(MultipartFile timeline) {
        if (timeline.getSize() > TimelineLimits.MAX_BYTES) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        try (var input = timeline.getInputStream()) {
            return TimelineLimits.read(input);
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

    /**
     * 발표 유형 → 엔진 timeline.context (계약 C1). 설득형 = ["request"](R1·R2), 청중 참여형 = ["engagement"](P1·P2),
     * 기업 발표(예전 값)·안 고름 = [](공통 기준). 엔진은 모르는 값을 무시하므로 engagement는 엔진 W-E7 전에도 보내도 됨
     */
    static List<String> engineContext(PresentationStrategy strategy) {
        if (strategy == null) {
            return List.of();
        }
        return switch (strategy) {
            case PERSUASIVE -> List.of("request");
            case ENGAGEMENT -> List.of("engagement");
            case CORPORATE -> List.of();
        };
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
