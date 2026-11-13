package com.captainq.coach.proposal;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.proposal.dto.ProposalCreateRequest;
import com.captainq.coach.proposal.dto.ProposalDetailResponse;
import com.captainq.coach.proposal.dto.ProposalSummaryResponse;
import com.captainq.coach.proposal.dto.ProposalUpdateRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class ProposalService {

    private final ProposalRepository proposalRepository;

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

    // 다른 메서드(수정·삭제)에서도 재사용할 "엔티티 꺼내기" 도우미
    private Proposal getProposalEntity(Long id){
        return proposalRepository.findById(id)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
    }
}
