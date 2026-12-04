package com.captainq.coach.attempt;

import com.captainq.coach.proposal.ProposalCleanup;
import com.captainq.coach.proposal.ProposalCleanupKind;
import com.captainq.coach.proposal.ProposalCleanupTask;
import com.captainq.coach.attempt.dto.AttemptStatusResponse;
import com.captainq.coach.attempt.dto.AttemptSummaryResponse;
import com.captainq.coach.attempt.dto.ReportView;
import com.captainq.coach.coachingplan.CoachingPlanSnapshot;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.engine.dto.EngineReportHeader;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.video.Video;
import com.captainq.coach.video.VideoRepository;
import com.captainq.coach.global.usage.DailyUsageLimiter;
import com.captainq.coach.global.usage.UsageFeature;
import lombok.RequiredArgsConstructor;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;
import org.springframework.transaction.annotation.Transactional;

import java.time.Duration;
import java.time.LocalDateTime;
import java.util.List;
import java.util.UUID;

@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class AttemptService {

    private final AttemptRepository attemptRepository;
    private final ProposalRepository proposalRepository;
    private final ReportAssembler reportAssembler;
    private final VideoRepository videoRepository;
    private final ProposalCleanup cleanup;
    private final AnalysisProperties analysisProperties;
    private final DailyUsageLimiter dailyUsageLimiter;
    private final CoachingPlanSnapshot coachingPlanSnapshot; // 회차를 만들 때 고른 사전 코칭을 고정 (W-B8 C9, 엔진을 안 부름)

    // 분석 시작 잠금 번호 (pg_advisory_xact_lock). 앱 안에서 이 잠금만 쓰므로 아무 고정 값이면 됨
    public static final long ANALYSIS_START_LOCK = 31_0001L;
    // 사용자별 분석 한도(보안 점검 #37)의 안내. 코드는 화면이 이미 '시작만 다시'로 다루는 ANALYSIS_QUEUE_FULL을 그대로 씀 —
    // 새 코드를 쓰면 배포 때 이미 열려 있던 탭(옛 화면)이 다시 못 하는 실패로 보고 올린 영상까지 지움 (#291 리뷰)
    static final String USER_BUSY_MESSAGE = "이미 분석 중인 영상이 있어요. 그 분석이 끝난 뒤 다시 시도해 주세요";

    /**
     * 회차를 만들기 전에 오늘 분석 자리가 남았는지 (#139 인서 님 1) — 영상을 다 올린 뒤에야 "오늘은 끝"이 뜨지 않게.
     * 자리를 잡지는 않음(잡는 건 분석 시작 claimAnalysis). 그사이 다른 분석이 마지막 자리를 가져가면 분석 시작에서 429.
     * 분석 시작과 같은 잠금 안에서 셈 → 접수가 확정되는 순간과 겹쳐 같은 회차를 두 번 세지 않음 (#139 지원 님 P2).
     * 없는 제안은 한도보다 먼저 404. noRollbackFor: 거절 수(daily_usage.rejected)를 남기려고
     */
    @Transactional(noRollbackFor = BusinessException.class)
    public void checkAnalysisRoom(Long proposalId) {
        if (!proposalRepository.existsById(proposalId)) {
            throw new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND);
        }
        attemptRepository.lockAnalysisStart(ANALYSIS_START_LOCK);
        LocalDateTime since = LocalDateTime.now().minus(analysisProperties.claimTimeout());
        dailyUsageLimiter.checkAnalysis(attemptRepository.countFreshClaims(AttemptStatus.UPLOADING, since));
    }

    // 회차 만들기 — 영상을 올리기 전에 먼저 회차 번호를 받음 (업로드 중 상태로 시작)
    @Transactional
    public AttemptStatusResponse createAttempt(Long proposalId, VideoSource videoSource) {
        Proposal proposal = proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        if (videoSource == VideoSource.ENGINE) { // 엔진에서 가져온 회차는 가져오기 API로만 만듦
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        int attemptNo = nextAttemptNo(proposalId);
        Attempt attempt = videoSource == VideoSource.RECORDING
                ? Attempt.recorded(proposal, attemptNo)
                : Attempt.uploaded(proposal, attemptNo);
        Attempt savedAttempt;
        try {
            savedAttempt = attemptRepository.save(attempt); // IDENTITY라 여기서 바로 INSERT → 제약 위반도 여기서 남
        } catch (DataIntegrityViolationException e) {
            // 회차 만들기를 동시에 두 번 부르면 같은 회차 번호를 받아 unique 제약에 걸림 → 500 대신 409 (가져오기와 같은 처리)
            throw new BusinessException(ErrorCode.ATTEMPT_CREATE_CONFLICT);
        }
        // 업로드·실시간 녹화 둘 다 여기서 회차가 생김 → 이 순간 고른 사전 코칭을 이 회차에 고정 (뒤에 대본·선택을 바꿔도 이 회차는 그대로)
        coachingPlanSnapshot.freeze(proposalId, savedAttempt);
        proposal.touch();
        return AttemptStatusResponse.from(savedAttempt);
    }

    // 제안의 회차 목록 (회차 번호순) — 리포트의 회차 선택, 홈의 회차별 막대·발표 시간 추이
    public List<AttemptSummaryResponse> getAttempts(Long proposalId) {
        // 회차가 0개인 제안(빈 목록)과 없는 제안(404)을 화면이 구분하게. 제안 내용은 안 쓰니 있는지만 확인
        if (!proposalRepository.existsById(proposalId)) {
            throw new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND);
        }
        var saved = new java.util.HashMap<Long, Long>();
        videoRepository.savedRecordings(proposalId).forEach(row -> saved.put(row.getAttemptId(), row.getVideoId()));
        var analyzed = new java.util.HashMap<Long, Long>(); // 분석에 쓴 영상 (홈 '최근 연습' 썸네일)
        videoRepository.analyzedVideos(proposalId).forEach(row -> analyzed.put(row.getAttemptId(), row.getVideoId()));
        return attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(proposalId).stream()
                .map(attempt -> AttemptSummaryResponse.from(attempt, reportAssembler.totalItems(attempt),
                        saved.get(attempt.getId()), analyzed.get(attempt.getId())))
                .toList();
    }

    // ── 엔진 발표 건 번호 저장 (EngineProjectLinker가 엔진 호출 뒤에 부름). 돌려주는 값 = 제안에 실제로 남은 번호 ──

    // 처음 연결: 비어 있을 때만 저장. 다른 요청이 먼저 저장했으면 그 번호를 돌려줌 (내 번호는 버려야 함)
    @Transactional
    public String saveEngineProjectId(Long proposalId, String engineProjectId) {
        if (proposalRepository.linkEngineProjectIfAbsent(proposalId, engineProjectId) == 1) {
            return engineProjectId;
        }
        return currentEngineProjectId(proposalId);
    }

    // 다시 연결: 엔진에서 사라진 예전 번호일 때만 새 번호로. 다른 요청이 먼저 바꿨으면 그 번호를 돌려줌
    @Transactional
    public String replaceEngineProjectId(Long proposalId, String staleEngineProjectId, String engineProjectId) {
        if (proposalRepository.replaceEngineProject(proposalId, staleEngineProjectId, engineProjectId) == 1) {
            return engineProjectId;
        }
        return currentEngineProjectId(proposalId);
    }

    // 엔진 발표 건에 발표 자료를 보냈음: 보낸 버전을 남김 (같은 버전은 다음 분석 때 다시 안 보내려고). null = 지운 자료를 엔진에서 비웠음
    @Transactional
    // expected = 보내기 전에 읽은 기록. 그 사이 바뀌었으면(문서를 지움 등) 남기지 않음 (ProposalRepository.markEngineSlidesSent)
    public void saveEngineSlidesVersion(Long proposalId, String engineProjectId, Integer expected, Integer version) {
        proposalRepository.markEngineSlidesSent(proposalId, engineProjectId, expected, version);
    }

    // 엔진 발표 건에 RFP·제안서를 글로 보냈음: 종류별로 보낸 버전을 남김
    @Transactional
    public void saveEngineTextVersion(Long proposalId, String engineProjectId, DocumentType type,
                                      Integer expected, Integer version) {
        switch (type) {
            case RFP -> proposalRepository.markEngineRfpSent(proposalId, engineProjectId, expected, version);
            case PROPOSAL_DOC -> proposalRepository.markEngineProposalDocSent(proposalId, engineProjectId, expected, version);
            default -> throw new IllegalArgumentException("글로 보내는 문서가 아님: " + type); // 발표 자료는 saveEngineSlidesVersion
        }
    }

    private String currentEngineProjectId(Long proposalId) {
        return proposalRepository.findById(proposalId)
                .map(Proposal::getEngineProjectId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
    }

    // 회차 상태 (DB 그대로). 엔진 진행 확인은 AttemptAnalysisService.refreshStatus가 이걸 읽고 판단
    public AttemptStatusResponse getAttemptStatus(Long proposalId, Long attemptId) {
        return AttemptStatusResponse.from(getAttemptEntity(proposalId, attemptId));
    }

    // ── 아래 save~는 AttemptAnalysisService가 엔진 호출(트랜잭션 밖)을 끝낸 뒤 부르는 저장 단계 ──

    /**
     * 분석 요청이 접수됨: timeline 위치를 영상에 남기고 회차를 ANALYZING으로, 오늘 분석 사용량 +1.
     * 지금 살아 있는 선점이 이 요청(claimToken)의 것일 때만. 아니면 409 ANALYSIS_START_RETRY:
     * - 다른 요청이 넘겨받았거나 이미 분석 중 (넘겨받은 요청도 같은 멱등 키로 같은 작업 id를 받으니 그쪽이 저장함, #133 지원 님 P2)
     * - 선점이 만료됨: 만료된 선점은 하루 한도에서 더는 세지 않아서, 그 자리를 다른 회차가 가져갔을 수 있음.
     *   늦게 성공을 확정하면 한도를 넘음 (#139 지원 님 P1). 엔진이 이미 접수했어도 다시 시작하면 같은 멱등 키라 같은 작업 id를 받음
     * 분석 시작(claimAnalysis)과 같은 잠금을 먼저 잡음: 선점 → 사용으로 옮기는 순간이 한도를 세는 두 SQL 사이에 끼지 않게 (#139 지원 님 P2)
     */
    @Transactional
    public AttemptStatusResponse saveAnalysisStarted(Long attemptId, String claimToken, Long videoId,
                                                     String timelineKey, String engineReportId) {
        attemptRepository.lockAnalysisStart(ANALYSIS_START_LOCK); // 잠금 순서는 claimAnalysis와 같게: 분석 시작 잠금 → 회차 줄
        Attempt attempt = getAttemptForUpdate(attemptId);
        if (!attempt.isAnalysisClaimedBy(claimToken)
                || !attempt.isAnalysisClaimed(analysisProperties.claimTimeout(), LocalDateTime.now())) {
            throw new BusinessException(ErrorCode.ANALYSIS_START_RETRY); // 화면은 회차를 남기고 분석 시작만 다시
        }
        Video video = videoRepository.findById(videoId)
                .orElseThrow(() -> new BusinessException(ErrorCode.VIDEO_NOT_FOUND));
        video.assignTimelineKey(timelineKey);
        attempt.markAnalyzing(engineReportId);
        dailyUsageLimiter.recordUsed(UsageFeature.ANALYSIS);
        dailyUsageLimiter.recordAnalysisForAccount(attempt.getProposal().getOwnerId());
        return AttemptStatusResponse.from(attempt);
    }

    /**
     * 분석 시작 선점 — 엔진을 부르기 전에 짧은 트랜잭션으로 (컨벤션: 엔진 호출은 트랜잭션 밖).
     * 1) 분석 시작 요청을 한 줄로 세움 (DB 잠금) → 아래 확인과 선점 사이에 다른 요청이 끼어들지 않음
     * 2) 같은 회차가 이미 시작됐거나(올리는 중이 아님) 다른 요청이 선점 중이면 지금 상태만 돌려줌 — 한도에서 세지 않음
     * 3) 오늘 분석 한도(접수 + 지금 선점 중)를 다 썼으면 429 ANALYSIS_DAILY_LIMIT — 기다려도 안 풀려서 동시 한도보다 먼저 봄
     * 4) 팀 전체 진행 중 분석이 maxInFlight건이면 429 ANALYSIS_QUEUE_FULL ("잠시 뒤 다시", 로그인 전 사용량 제한, 지원 님 요청)
     * 5) 아니면 선점 시각을 적음 → 이 요청이 엔진을 부름
     * noRollbackFor: 429는 회차를 바꾸기 전에 던져서 되돌릴 게 없고, 하루 한도에 걸린 기록(daily_usage.rejected)은 남겨야 함
     */
    @Transactional(noRollbackFor = BusinessException.class)
    public AnalysisClaim claimAnalysis(Long attemptId) {
        attemptRepository.lockAnalysisStart(ANALYSIS_START_LOCK);
        Attempt attempt = getAttemptForUpdate(attemptId);
        LocalDateTime now = LocalDateTime.now();
        Duration claimTimeout = analysisProperties.claimTimeout();
        if (attempt.getStatus() != AttemptStatus.UPLOADING || attempt.isAnalysisClaimed(claimTimeout, now)) {
            return AnalysisClaim.alreadyStarted(AttemptStatusResponse.from(attempt));
        }
        dailyUsageLimiter.checkAnalysis(
                attemptRepository.countFreshClaims(AttemptStatus.UPLOADING, now.minus(claimTimeout)));
        long inFlight = attemptRepository.countAnalysesInFlight(
                AttemptStatus.ANALYZING, AttemptStatus.UPLOADING, now.minus(claimTimeout));
        if (inFlight >= analysisProperties.maxInFlight()) {
            throw new BusinessException(ErrorCode.ANALYSIS_QUEUE_FULL);
        }
        // 한 사람이 팀 전체 자리를 다 차지하지 않게 사용자별로도 셈 (보안 점검 #37). 주인 없는 옛 제안(로그인 전)은 팀 한도만
        Long ownerId = attempt.getProposal().getOwnerId();
        if (ownerId != null) {
            dailyUsageLimiter.checkAnalysisForAccount(ownerId, attemptRepository.countFreshClaimsByOwner(
                    ownerId, AttemptStatus.UPLOADING, now.minus(claimTimeout)));
        }
        if (ownerId != null && attemptRepository.countAnalysesInFlightByOwner(ownerId, AttemptStatus.ANALYZING,
                AttemptStatus.UPLOADING, now.minus(claimTimeout)) >= analysisProperties.maxInFlightPerUser()) {
            throw new BusinessException(ErrorCode.ANALYSIS_QUEUE_FULL, USER_BUSY_MESSAGE);
        }
        String token = UUID.randomUUID().toString();
        attempt.claimAnalysis(now, token);
        return AnalysisClaim.acquired(token);
    }

    // 엔진 요청·저장이 실패하면 선점을 풀어 줌 → 사용자가 같은 회차를 바로 다시 시작할 수 있음
    // 내 선점(token)일 때만: 만료 뒤 다른 요청이 넘겨받았으면 그 선점은 그대로 (#133 지원 님 P2)
    @Transactional
    public void releaseAnalysisClaim(Long attemptId, String token) {
        getAttemptForUpdate(attemptId).releaseAnalysisClaim(token);
    }

    // 영상 주소 만료로 엔진에 다시 요청함: 새 리포트 id로 바꿈
    // 화면 확인과 서버 주기 확인이 같이 다시 요청했으면 먼저 저장한 쪽만 남김 (횟수가 두 번 오르지 않게)
    @Transactional
    public AttemptStatusResponse saveReanalysis(Long attemptId, String previousEngineReportId, String engineReportId) {
        Attempt attempt = getAttemptForUpdate(attemptId);
        if (attempt.getStatus() == AttemptStatus.ANALYZING
                && previousEngineReportId.equals(attempt.getEngineReportId())) {
            attempt.markReanalyzing(engineReportId);
            // 실패한 예전 엔진 리포트는 더 안 씀 → 커밋 뒤에 엔진에서 지움
            if (!previousEngineReportId.equals(engineReportId)) {
                cleanup.engineReport(attempt.getProposal().getId(), previousEngineReportId);
            }
        } else if (!engineReportId.equals(attempt.getEngineReportId())) {
            cleanup.engineReport(attempt.getProposal().getId(), engineReportId);
        }
        return AttemptStatusResponse.from(attempt);
    }

    // 분석 끝: 리포트 저장. 상태 확인이 동시에 두 번 와서 이미 저장됐으면 그대로 돌려줌 (409로 깨지지 않게)
    @Transactional
    public AttemptStatusResponse saveAnalysisDone(Long attemptId, EngineReportHeader header, String reportJson) {
        Attempt attempt = getAttemptForUpdate(attemptId);
        if (attempt.getStatus() == AttemptStatus.ANALYZING) {
            attempt.markDone(attempt.getEngineReportId(), header.rubricVersion(), header.totalScore(),
                    header.durationSec(), reportJson);
            attempt.getProposal().touch(); // 내 제안 목록에서 위로
        }
        return AttemptStatusResponse.from(attempt);
    }

    // 분석 실패: 이유를 남김. 이미 끝난 회차면 그대로
    @Transactional
    public AttemptStatusResponse saveAnalysisFailed(Long attemptId, AttemptFailReason reason) {
        Attempt attempt = getAttemptForUpdate(attemptId);
        if (attempt.getStatus() == AttemptStatus.ANALYZING) {
            attempt.markFailed(reason);
        }
        return AttemptStatusResponse.from(attempt);
    }

    // 회차 취소 — 영상 올리기를 중간에 그만뒀거나 실패한 회차를 지움. 그 회차의 영상 줄과 저장된 파일도 같이
    @Transactional
    public void cancelAttempt(Long proposalId, Long attemptId) {
        attemptRepository.lockAnalysisStart(ANALYSIS_START_LOCK);
        Attempt attempt = getAttemptForUpdate(attemptId);
        if (!attempt.getProposal().getId().equals(proposalId)) {
            throw new BusinessException(ErrorCode.ATTEMPT_NOT_FOUND);
        }
        // 분석 중인 회차를 지우면 엔진 결과를 돌려줄 곳이 없어지고, 완료된 회차를 지우면 리포트·비교가 깨짐
        if (!attempt.isCancellable() || attempt.isAnalysisClaimed(analysisProperties.claimTimeout(), LocalDateTime.now())) {
            throw new BusinessException(ErrorCode.ATTEMPT_INVALID_STATUS);
        }

        List<Video> videos = videoRepository.findAllByAttemptId(attemptId);
        videoRepository.deleteAll(videos); // 영상이 회차를 가리켜서(FK) 영상 줄을 먼저
        attemptRepository.delete(attempt);

        // The folder covers staging, finalized copies and any prior timeline.
        cleanup.schedule(List.of(ProposalCleanupTask.of(proposalId, ProposalCleanupKind.OBJECT_FOLDER,
                "videos/" + attemptId + "/")));
        cleanup.scheduleLater(cleanup.lateVideoFolderTasks(proposalId, videos));

        // 실패한 회차는 엔진에도 실패 리포트가 남아 있음 (업로드 중이던 회차는 엔진 리포트가 없음)
        String engineReportId = attempt.getEngineReportId();
        if (engineReportId != null) {
            cleanup.engineReport(proposalId, engineReportId);
        }
    }

    // 다음 회차 번호 = 마지막 회차 번호 + 1, 회차가 없으면 1
    private int nextAttemptNo(Long proposalId) {
        return attemptRepository.findTopByProposalIdOrderByAttemptNoDesc(proposalId)
                .map(lastAttempt -> lastAttempt.getAttemptNo() + 1)
                .orElse(1);
    }

    // 상태를 바꾸는 저장 단계용 — 줄을 잠그고 읽어서 동시에 온 확인이 같은 회차를 두 번 바꾸지 않게
    private Attempt getAttemptForUpdate(Long attemptId) {
        return attemptRepository.findByIdForUpdate(attemptId)
                .orElseThrow(() -> new BusinessException(ErrorCode.ATTEMPT_NOT_FOUND));
    }

    // 주소의 제안과 회차가 맞아야 함 — 다른 제안의 회차는 없는 것처럼 404
    private Attempt getAttemptEntity(Long proposalId, Long attemptId) {
        return attemptRepository.findById(attemptId)
                .filter(found -> found.getProposal().getId().equals(proposalId))
                .orElseThrow(() -> new BusinessException(ErrorCode.ATTEMPT_NOT_FOUND));
    }

    // AI 코치가 물을 엔진 리포트 id. 리포트 화면(getReport)과 같은 규칙으로 막음
    public String getReportEngineId(Long proposalId, Long attemptId) {
        Attempt attempt = getAttemptEntity(proposalId, attemptId);
        if (attempt.getStatus() == AttemptStatus.FAILED) {
            throw new BusinessException(ErrorCode.ATTEMPT_ANALYSIS_FAILED);
        }
        if (attempt.getStatus() != AttemptStatus.DONE) {
            throw new BusinessException(ErrorCode.REPORT_NOT_READY);
        }
        return attempt.getEngineReportId();
    }

    // 발표 리포트 화면. 엔진을 부르지 않고 가져올 때 저장해 둔 report.json으로 만든다
    public ReportView getReport(Long proposalId, Long attemptId) {
        Attempt attempt = getAttemptEntity(proposalId, attemptId);
        // 리포트가 없는 회차: 프론트가 "기다리기"와 "다시 올리기"를 구분할 수 있게 코드를 나눔
        if (attempt.getStatus() == AttemptStatus.FAILED) {
            throw new BusinessException(ErrorCode.ATTEMPT_ANALYSIS_FAILED);
        }
        if (attempt.getStatus() != AttemptStatus.DONE) { // 업로드 중·분석 중
            throw new BusinessException(ErrorCode.REPORT_NOT_READY);
        }
        // 제안은 LAZY라 여기(트랜잭션 안)에서 꺼내 넘김
        Proposal proposal = attempt.getProposal();
        // 분석에 쓴 영상 (timeline이 붙은 것). 엔진에서 가져온 회차는 우리 저장소에 영상이 없어 null
        Long videoId = videoRepository.findTopByAttemptIdAndTimelineKeyIsNotNullOrderByIdDesc(attemptId)
                .map(Video::getId)
                .orElse(null);
        // 회차별 종합 점수 꺾은선에 쓸 회차를 고르려고 같은 제안의 회차 전체를 같이 넘김
        List<Attempt> attemptsOfProposal = attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(proposalId);
        return reportAssembler.assemble(attempt, proposal.getTitle(), proposal.getPresentationMinutes(), videoId,
                attemptsOfProposal);
    }

    // 엔진에서 받아 검사까지 끝난 리포트를 새 회차로 저장 (AttemptImportService가 엔진 호출 뒤에 부름)
    // 엔진 호출은 이미 끝났으니, 이 트랜잭션은 DB 작업만 해서 짧게 끝남
    @Transactional
    public Long saveImported(Long proposalId, String engineReportId, EngineReportHeader header, String reportJson) {
        // 제안을 이 트랜잭션 안에서 다시 꺼냄 — 밖에서 꺼낸 엔티티는 JPA가 관리하지 않아 touch()가 저장되지 않음
        Proposal proposal = proposalRepository.findByIdForUpdate(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));

        // 엔진 응답을 기다리는 동안 제안이 새 엔진 프로젝트와 연결됐을 수 있다.
        String linkedId = proposal.getEngineProjectId();
        if (!StringUtils.hasText(linkedId)) {
            throw new BusinessException(ErrorCode.ENGINE_PROJECT_NOT_LINKED);
        }
        if (!linkedId.equals(header.engineProjectId())) {
            throw new BusinessException(ErrorCode.REPORT_PROJECT_MISMATCH);
        }

        // 엔진을 기다리는 사이 같은 리포트를 다른 요청이 먼저 저장했는지 다시 확인 (버튼 두 번 누름)
        // 그래도 동시에 들어오면 engineReportId unique 제약이 마지막으로 막음
        if (attemptRepository.existsByEngineReportId(engineReportId)) {
            throw new BusinessException(ErrorCode.ATTEMPT_ALREADY_IMPORTED);
        }

        int attemptNo = nextAttemptNo(proposalId);

        // 연습 시각은 한국 시간으로 바꾼 값 (createdAt 그대로는 UTC라 9시간 틀림)
        Attempt attempt = Attempt.imported(proposal, attemptNo, engineReportId, header.rubricVersion(),
                header.totalScore(), header.durationSec(), header.createdAtInSeoul(), reportJson);
        Attempt savedAttempt = attemptRepository.save(attempt);

        proposal.touch(); // 내 제안 목록이 최근 작업순이라 위로 올라오게
        return savedAttempt.getId();
    }
}
