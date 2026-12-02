package com.captainq.coach.proposal;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.attempt.AttemptStatus;
import com.captainq.coach.attempt.VideoSource;
import com.captainq.coach.document.Document;
import com.captainq.coach.document.SlidePreview;
import com.captainq.coach.document.DocumentRepository;
import com.captainq.coach.document.DocumentStorage;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.transaction.AfterCommit;
import com.captainq.coach.keymessage.KeyMessageRepository;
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
import java.util.List;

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
    private final DocumentStorage documentStorage; // 문서 파일 (아직 로컬 폴더 저장소)
    private final ObjectStorage objectStorage;     // 영상·timeline 파일 (로컬 폴더 / 배포 S3)
    private final EngineClient engineClient;       // 회차의 엔진 리포트 지우기 (커밋 뒤에만)
    private final ProposalAccess proposalAccess;   // 내 제안인지 (주소의 제안은 ProposalAccessInterceptor가 먼저 막음)

    // 내 제안 목록 (최근 작업순). 로그인 강제 전(auth.required=false)에 로그인 없이 부르면 예전처럼 전체
    // 카드의 준비 단계·최근 점수는 제안마다 발표 자료·회차를 보고 계산 (제안 홈과 같은 규칙, ProposalProgress)
    public List<ProposalSummaryResponse> getProposals(){
        List<Proposal> proposals = proposalAccess.currentUserId()
                .map(proposalRepository::findAllByOwnerIdOrderByUpdatedAtDesc)
                .orElseGet(() -> proposalAccess.anonymousAllowed() ? proposalRepository.findAllByOrderByUpdatedAtDesc() : List.of());
        LocalDate today = LocalDate.now(SEOUL);
        return proposals.stream()
                .map(proposal -> ProposalSummaryResponse.from(proposal, progressOf(proposal), today))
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

    // 새 제안 생성 후 id 반환. 주인 = 로그인한 사용자 (로그인 강제 전 로그인 없이 만들면 주인 없음 → 다음에 켤 때 user1에게)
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
                request.qaMinutes());
    }

    // 제안 삭제 — 분석 중인 회차가 있으면 409. 딸린 영상·회차·문서 줄을 먼저 지우고(FK), 파일은 커밋 뒤에 지움. 없는 제안이면 404
    @Transactional
    public void deleteProposal(Long id) {
        Proposal proposal = getProposalEntity(id);

        // 분석 중인 회차가 있으면 지우지 않음 — 지우면 엔진 결과를 돌려줄 회차가 없어짐 (회차 취소와 같은 규칙)
        List<Attempt> attempts = attemptRepository.findAllByProposalIdOrderByAttemptNoAsc(id);
        boolean analyzing = attempts.stream()
                .anyMatch(attempt -> attempt.getStatus() == AttemptStatus.ANALYZING);
        if (analyzing) {
            throw new BusinessException(ErrorCode.PROPOSAL_ANALYZING);
        }

        // 지울 파일 키를 DB 줄을 지우기 전에 모아 둠 — 줄을 지운 뒤에는 키를 알 수 없음. 영상과 문서는 지우는 저장소가 달라 따로
        List<Video> videos = videoRepository.findAllByAttemptProposalId(id);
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

        // DB 줄 지우기 — 가리키는 쪽을 먼저 (영상 → 회차 → 문서·질문·메시지 → 제안). 순서가 바뀌면 FK 제약에 걸림
        videoRepository.deleteAll(videos);
        attemptRepository.deleteAllByProposalId(id);
        documentRepository.deleteAllByProposalId(id);
        qaQuestionRepository.deleteAllByProposalId(id);
        keyMessageRepository.deleteAllByProposalId(id);
        scriptSlideRepository.deleteAllByProposalId(id);
        proposalRepository.delete(proposal);

        // 파일은 커밋 뒤에 지움 — 커밋이 실패했는데 파일만 사라지는 일을 막음. 지우지 못해도 경고 로그만 남고 요청은 성공
        AfterCommit.run(() -> {
            videoKeys.forEach(objectStorage::delete);
            documentKeys.forEach(documentStorage::delete);
            slidePreviewKeys.forEach(objectStorage::delete);
            engineReportIds.forEach(engineClient::deleteReport); // 실패해도 로그만 (EngineClient.deleteReport)
            if (engineProjectId != null) { // 엔진 발표 건(정답지)도 지움 — 첫 분석 전이면 연결이 없어 null
                engineClient.deleteProject(engineProjectId);
            }
        });

    }

    // 다른 메서드(수정·삭제)에서도 재사용할 "엔티티 꺼내기" 도우미
    private Proposal getProposalEntity(Long id){
        return proposalRepository.findById(id)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
    }
}
