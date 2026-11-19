package com.captainq.coach.proposal;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.attempt.AttemptStatus;
import com.captainq.coach.document.Document;
import com.captainq.coach.document.DocumentRepository;
import com.captainq.coach.document.DocumentStorage;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.proposal.dto.ProposalCreateRequest;
import com.captainq.coach.proposal.dto.ProposalDetailResponse;
import com.captainq.coach.proposal.dto.ProposalSummaryResponse;
import com.captainq.coach.proposal.dto.ProposalUpdateRequest;
import com.captainq.coach.video.Video;
import com.captainq.coach.video.VideoRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

import java.util.ArrayList;
import java.util.List;

@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class ProposalService {

    private final ProposalRepository proposalRepository;
    private final AttemptRepository attemptRepository;
    private final DocumentRepository documentRepository;
    private final VideoRepository videoRepository;
    private final DocumentStorage documentStorage; // 문서 파일 (아직 로컬 폴더 저장소)
    private final ObjectStorage objectStorage;     // 영상·timeline 파일 (로컬 폴더 / 배포 S3)

    // 제안 목록 (최근 작업순)
    public List<ProposalSummaryResponse> getProposals(){
        return proposalRepository.findAllByOrderByUpdatedAtDesc()
                .stream().map(ProposalSummaryResponse::from)
                .toList();
    }

    // 새 제안 생성 후 id 반환
    @Transactional
    public Long createProposal(ProposalCreateRequest request){
        Proposal savedProposal = proposalRepository.save(request.toEntity());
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

        // DB 줄 지우기 — 가리키는 쪽을 먼저 (영상 → 회차 → 문서 → 제안). 순서가 바뀌면 FK 제약에 걸림
        videoRepository.deleteAll(videos);
        attemptRepository.deleteAllByProposalId(id);
        documentRepository.deleteAllByProposalId(id);
        proposalRepository.delete(proposal);

        // 파일은 커밋 뒤에 지움 — 커밋이 실패했는데 파일만 사라지는 일을 막음. 지우지 못해도 경고 로그만 남고 요청은 성공
        afterCommit(() -> {
            videoKeys.forEach(objectStorage::delete);
            documentKeys.forEach(documentStorage::delete);
        });

        // 엔진 쪽: 지금은 engineProjectId를 채우는 코드가 없어 모든 제안에서 null → 지울 발표 건이 없음.
        // 제안을 만들 때 엔진 발표 건을 같이 만드는 기능이 생기면 여기서 엔진 DELETE /api/projects/{pid}도 부를 것
        // (그때 발표 건의 리포트도 같이 지우는지 은주 님께 확인)
        // TODO: 회차의 engineReportId 리포트도 엔진에서 지우기 (엔진에 리포트 삭제 API가 있는지 승민 님이 은주 님께 확인 중).
        // 지금은 회차를 지워도 엔진에 분석 결과·전사가 남고, 그 리포트가 다른 제안의 가져오기 후보에 다시 뜸
    }

    // 트랜잭션이 있으면 커밋 뒤에, 없으면(단위 테스트) 바로 실행 — AttemptService.afterCommit과 같은 것
    // TODO: 두 곳에서 쓰게 됐으니 global/ 아래 공통으로 옮길지 승민 님과 정하기
    private void afterCommit(Runnable action) {
        if (!TransactionSynchronizationManager.isSynchronizationActive()) {
            action.run();
            return;
        }
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override
            public void afterCommit() {
                action.run();
            }
        });
    }

    // 다른 메서드(수정·삭제)에서도 재사용할 "엔티티 꺼내기" 도우미
    private Proposal getProposalEntity(Long id){
        return proposalRepository.findById(id)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
    }
}
