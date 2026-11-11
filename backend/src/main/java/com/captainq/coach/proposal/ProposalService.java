package com.captainq.coach.proposal;

import com.captainq.coach.proposal.dto.ProposalCreateRequest;
import com.captainq.coach.proposal.dto.ProposalSummaryResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class ProposalService {

    private final ProposalRepository proposalRepository;

    public List<ProposalSummaryResponse> getProposals(){
        return proposalRepository.findAllByOrderByUpdatedAtDesc()
                .stream().map(ProposalSummaryResponse::from)
                .toList();
    }

    @Transactional
    public Long createProposal(ProposalCreateRequest request){
        Proposal savedProposal = proposalRepository.save(request.toEntity());
        return savedProposal.getId();
    }
}
