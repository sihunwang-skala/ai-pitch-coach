package com.captainq.coach.proposal;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.attempt.AttemptStatus;
import com.captainq.coach.attempt.VideoSource;
import com.captainq.coach.document.Document;
import com.captainq.coach.document.SlidePreview;
import com.captainq.coach.document.DocumentRepository;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.attempt.AnalysisProperties;
import com.captainq.coach.attempt.AttemptService;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import java.time.LocalDateTime;
import com.captainq.coach.keymessage.KeyMessageRepository;
import com.captainq.coach.live.LiveSessionRepository;
import com.captainq.coach.live.QaReportRepository;
import com.captainq.coach.practice.PracticeRepository;
import com.captainq.coach.proposal.dto.ProposalCreateRequest;
import com.captainq.coach.proposal.dto.ProposalDetailResponse;
import com.captainq.coach.proposal.dto.ProposalSummaryResponse;
import com.captainq.coach.proposal.dto.ProposalUpdateRequest;
import com.captainq.coach.qa.QaQuestionRepository;
import com.captainq.coach.script.ScriptSlideRepository;
import com.captainq.coach.video.Video;
import com.captainq.coach.video.VideoRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class ProposalService {

    private static final ZoneId SEOUL = ZoneId.of("Asia/Seoul"); // '지난 발표'를 가르는 오늘 날짜

    private final ProposalRepository proposalRepository;
    private final AttemptRepository attemptRepository;
    private final DocumentRepository documentRepository;
    private final VideoRepository videoRepository;
    private final QaQuestionRepository qaQuestionRepository; // 질의응답 연습 · 내가 추가한 질문
    private final KeyMessageRepository keyMessageRepository; // 꼭 전달할 메시지
    private final ScriptSlideRepository scriptSlideRepository; // 발표 스크립트
    private final LiveSessionRepository liveSessionRepository; // 녹화 중 받아쓰기 세션 (줄은 DB가 같이 지움, 번호만 읽음)
    private final QaReportRepository qaReportRepository;       // 질의응답 리포트 (줄은 DB가 같이 지움, 발표 번호만 읽음)
    private final PracticeRepository practiceRepository;       // 부분 연습 (줄은 DB가 같이 지움, 녹음 폴더 회차만 읽음)
    private final ProposalCleanup proposalCleanup; // 지울 파일·Q&A 발표를 기록하고 커밋 뒤 지움 (실패하면 다시 시도)
    private final AnalysisProperties analysisProperties;
    private final ProposalAccess proposalAccess;   // 내 제안인지 (주소의 제안은 ProposalAccessInterceptor가 먼저 막음)

    // 내 제안 목록 (최근 작업순). 로그인 강제 전(auth.required=false)에 로그인 없이 부르면 예전처럼 전체
    // 카드의 준비 단계·최근 점수는 제안마다 발표 자료·회차를 보고 계산 (제안 홈과 같은 규칙, ProposalProgress)
    // 질의응답 연습 ✓도 제안 홈과 같은 기준(리포트가 있는지)으로 — 홈 카드에만 ✓가 안 붙던 것 (12/4 인서 님)
    public List<ProposalSummaryResponse> getProposals(){
        List<Proposal> proposals = proposalAccess.currentUserId()
                .map(proposalRepository::findAllByOwnerIdOrderByUpdatedAtDesc)
                .orElseGet(() -> proposalAccess.anonymousAllowed() ? proposalRepository.findAllByOrderByUpdatedAtDesc() : List.of());
        LocalDate today = LocalDate.now(SEOUL);
        return proposals.stream()
                .map(proposal -> ProposalSummaryResponse.from(proposal, progressOf(proposal),
                        qaReportRepository.existsByProposalId(proposal.getId()), today))
                .toList();
    }

    // 제안 하나의 준비 단계·최근 점수. 제안이 적어서(사람마다 몇 개) 제안마다 두 번 조회함
    private ProposalProgress progressOf(Proposal proposal) {
        boolean slidesUploaded = documentRepository.findByProposalIdAndType(proposal.getId(), DocumentType.SLIDES).isPresent();
        Attempt latestDone = attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(proposal.getId()).stream()
                .filter(attempt -> attempt.getStatus() == AttemptStatus.DONE)
                .reduce((first, second) -> second) // 회차 순이라 마지막이 가장 최근
                .orElse(null);
        return ProposalProgress.of(slidesUploaded, latestDone);
    }

    // 새 제안 생성 후 id 반환. 주인 = 로그인한 사용자 (로그인 강제 전 로그인 없이 만들면 소유자 확인 전까지 격리)
    @Transactional
    public Long createProposal(ProposalCreateRequest request){
        Proposal proposal = request.toEntity();
        proposalAccess.currentUserId().ifPresent(proposal::assignOwner);
        Proposal savedProposal = proposalRepository.save(proposal);
        return savedProposal.getId();
    }

    // 제안 단건 조회
    public ProposalDetailResponse getProposal(Long id){
        return ProposalDetailResponse.from(getProposalEntity(id));
    }

    // 제안 기본 정보 수정
    @Transactional
    public void updateProposal(Long id, ProposalUpdateRequest request) {
        Proposal proposal = getProposalEntity(id);
        proposal.update(request.title(),
                request.clientName(),
                request.proposalDueDate(),
                request.presentationDate(),
                request.presentationMinutes(),
                request.qaMinutes(),
                request.presentationStrategy());
    }

    // 제안 삭제 — 분석 중인 회차가 있으면 409. 딸린 줄을 먼저 지우고(FK), 파일·엔진·Q&A 쪽은 커밋 뒤에 지움(파일·Q&A는 실패하면 다시). 없는 제안이면 404
    @Transactional
    public void deleteProposal(Long id) {
        attemptRepository.lockAnalysisStart(AttemptService.ANALYSIS_START_LOCK);
        Proposal proposal = proposalRepository.findByIdForUpdate(id)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));

        // 분석 중인 회차가 있으면 지우지 않음 — 지우면 엔진 결과를 돌려줄 회차가 없어짐 (회차 취소와 같은 규칙)
        List<Attempt> attempts = attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(id);
        boolean analyzing = attempts.stream()
                .anyMatch(attempt -> attempt.getStatus() == AttemptStatus.ANALYZING
                        || attempt.isAnalysisClaimed(analysisProperties.claimTimeout(), LocalDateTime.now()));
        if (analyzing) {
            throw new BusinessException(ErrorCode.PROPOSAL_ANALYZING);
        }

        // 지울 파일 키를 DB 줄을 지우기 전에 모아 둠 — 줄을 지운 뒤에는 키를 알 수 없음. 영상과 문서는 지우는 저장소가 달라 따로
        List<Video> videos = videoRepository.findAllByAttemptProposalId(id);
        // 업로드 주소가 아직 살아 있을 수 있는 영상의 회차 폴더는 주소가 끝난 뒤 한 번 더 지움 (늦게 도착하는 영상, ProposalCleanup)
        List<ProposalCleanupTask> lateVideoTasks = new ArrayList<>(proposalCleanup.lateVideoFolderTasks(id, videos));
        // 부분 연습 녹음도 같은 이유로 (practices/{회차}/, W-B5). 연습 줄은 회차를 지우면 FK(ON DELETE CASCADE)로 같이 지워짐
        lateVideoTasks.addAll(proposalCleanup.latePracticeFolderTasks(id, practiceRepository.findAttemptIdsWithLiveUpload(
                id, proposalCleanup.uploadUrlLiveSince())));
        List<Document> documents = documentRepository.findAllByProposalId(id);

        List<String> videoKeys = new ArrayList<>();
        for (Video video : videos) {
            videoKeys.add(video.getStorageKey());
            if (video.getTimelineKey() != null) { // 분석 전인 영상은 timeline이 없음
                videoKeys.add(video.getTimelineKey());
            }
        }
        List<String> documentKeys = documents.stream().map(Document::getStorageKey).toList();
        // 발표 자료의 장표 그림 (ObjectStorage의 slides/…). 그림이 없는 문서는 빈 리스트
        List<String> slidePreviewKeys = documents.stream()
                .flatMap(document -> new SlidePreview(id, document.getId(), document.getVersion(),
                        document.getPreviewPages()).keys().stream())
                .toList();
        // 우리 앱에서 분석을 요청한 회차의 엔진 리포트(영상·전사·채점)만 같이 지움. 업로드 중이던 회차는 null
        // 가져온 회차(ENGINE)는 엔진 화면에서 만든 원본이라 남김 — 엔진에서 계속 볼 수 있고, 다른 제안으로 다시 가져올 수 있게
        List<String> engineReportIds = attempts.stream()
                .filter(attempt -> attempt.getVideoSource() != VideoSource.ENGINE)
                .map(Attempt::getEngineReportId)
                .filter(engineReportId -> engineReportId != null)
                .toList();

        String engineProjectId = proposal.getEngineProjectId(); // 줄을 지우기 전에 꺼내 둠

        // Q&A 서버에 남은 발표(발표 글·문답) 번호 (LiveSessionService.talkIdFor 규칙)
        //  - 녹화 회차: 받아쓰기 세션 번호. 리포트에 저장된 번호도 혹시 몰라 같이
        //  - 영상을 올린 회차: "attempt-{회차 id}" — 세션 줄이 없어 리포트를 열기 전이면 어디에도 안 남음 (#256 지원 님 P2).
        //    실제로 Q&A를 시작했는지 몰라서 분석이 끝난 회차는 모두 보냄 (시작 안 했으면 unknown_talk → 지운 것으로 봄)
        List<String> engineLiveIds = liveSessionRepository.findEngineLiveIdsByProposalId(id); // 엔진 받아쓰기 세션 번호 (줄을 지우기 전에)
        Set<String> talkIds = new LinkedHashSet<>(engineLiveIds);
        talkIds.addAll(qaReportRepository.findTalkIdsByProposalId(id));
        attempts.stream()
                .filter(attempt -> attempt.getStatus() == AttemptStatus.DONE && attempt.getId() != null)
                .forEach(attempt -> talkIds.add("attempt-" + attempt.getId()));

        // 키가 DB에 안 남은 파일까지 치울 폴더 (옛 버전 문서·장표 그림, 끝내지 않은 업로드, 회차 폴더의 남은 파일)
        // 숫자 id 뒤에 "/"를 붙여 다른 제안 폴더(예 7 → 70)는 건드리지 않음
        List<String> folders = new ArrayList<>(List.of(
                "proposals/" + id + "/",          // 문서 원본 (모든 버전)
                "proposals/staging/" + id + "/",  // 주소만 받고 완료하지 않은 문서 업로드
                SlidePreview.folderOf(id)));      // 장표 그림 (모든 버전)
        attempts.stream().map(Attempt::getId).filter(attemptId -> attemptId != null)
                .forEach(attemptId -> {
                    folders.add("videos/" + attemptId + "/");    // 회차의 영상·timeline (videos/{회차}/{영상}/…)
                    folders.add("practices/" + attemptId + "/"); // 회차의 부분 연습 녹음 (practices/{회차}/{연습}.{확장자})
                });

        // DB 줄 지우기 — 가리키는 쪽을 먼저 (영상 → 회차 → 문서·질문·메시지 → 제안). 순서가 바뀌면 FK 제약에 걸림
        // 받아쓰기 세션·질의응답 리포트·다시 출제 기록(live_session, qa_report, qa_review_state)은 FK가 ON DELETE CASCADE라 제안과 같이 지워짐
        videoRepository.deleteAll(videos);
        attemptRepository.deleteAllByProposalId(id);
        documentRepository.deleteAllByProposalId(id);
        qaQuestionRepository.deleteAllByProposalId(id);
        keyMessageRepository.deleteAllByProposalId(id);
        scriptSlideRepository.deleteAllByProposalId(id);
        proposalRepository.delete(proposal);

        // 파일·Q&A 발표는 지울 목록을 같은 트랜잭션에 정리 작업으로 적고, 커밋 뒤에 지움 (ProposalCleanup)
        // 커밋이 실패했는데 파일만 사라지는 일을 막고, 커밋 뒤 지우기가 실패하면 작업이 남아 나중에 다시 함. 요청은 성공
        // 키로 하나씩 + 폴더째: 폴더 지우기는 S3 목록 보기 권한이 필요해서, 권한이 없어도 DB에 있던 파일은 지워지게
        List<ProposalCleanupTask> cleanupTasks = new ArrayList<>();
        videoKeys.forEach(key -> cleanupTasks.add(ProposalCleanupTask.of(id, ProposalCleanupKind.OBJECT_KEY, key)));
        slidePreviewKeys.forEach(key -> cleanupTasks.add(ProposalCleanupTask.of(id, ProposalCleanupKind.OBJECT_KEY, key)));
        documentKeys.forEach(key -> cleanupTasks.add(ProposalCleanupTask.of(id, ProposalCleanupKind.DOCUMENT_KEY, key)));
        folders.forEach(folder -> cleanupTasks.add(ProposalCleanupTask.of(id, ProposalCleanupKind.OBJECT_FOLDER, folder)));
        talkIds.forEach(talkId -> cleanupTasks.add(ProposalCleanupTask.of(id, ProposalCleanupKind.QA_TALK, talkId)));
        engineLiveIds.forEach(liveId ->
                cleanupTasks.add(ProposalCleanupTask.of(id, ProposalCleanupKind.ENGINE_LIVE_SESSION, liveId)));
        engineReportIds.forEach(report -> cleanupTasks.add(ProposalCleanupTask.of(id, ProposalCleanupKind.ENGINE_REPORT, report)));
        if (engineProjectId != null) {
            cleanupTasks.add(ProposalCleanupTask.of(id, ProposalCleanupKind.ENGINE_PROJECT, engineProjectId));
        }
        proposalCleanup.schedule(cleanupTasks);
        proposalCleanup.scheduleLater(lateVideoTasks);
        proposalCleanup.scheduleStagingRecheck(id);
    }

    // 다른 메서드(수정·삭제)에서도 재사용할 "엔티티 꺼내기" 도우미
    private Proposal getProposalEntity(Long id){
        return proposalRepository.findById(id)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
    }
}
