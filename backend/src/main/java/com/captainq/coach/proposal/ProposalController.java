package com.captainq.coach.proposal;

import com.captainq.coach.proposal.dto.ProposalCreateRequest;
import com.captainq.coach.proposal.dto.ProposalCreateResponse;
import com.captainq.coach.proposal.dto.ProposalDetailResponse;
import com.captainq.coach.proposal.dto.ProposalSummaryResponse;
import com.captainq.coach.proposal.dto.ProposalUpdateRequest;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@Tag(name = "제안")
@RestController
@RequestMapping("/api/proposals")
@RequiredArgsConstructor
public class ProposalController {

    private final ProposalService proposalService;

    @Operation(summary = "내 제안 목록")
    @GetMapping
    public List<ProposalSummaryResponse> getProposals(){
        return proposalService.getProposals();
    }

    @Operation(summary = "새 제안 만들기")
    @PostMapping
    public ResponseEntity<ProposalCreateResponse> createProposal(
            @Valid @RequestBody ProposalCreateRequest request){
        Long proposalId = proposalService.createProposal(request);
        return ResponseEntity.status(HttpStatus.CREATED).body(new ProposalCreateResponse(proposalId));
    }

    @Operation(summary = "제안 상세 조회")
    @GetMapping("/{id}")
    public ProposalDetailResponse getProposal(@PathVariable Long id){
        return proposalService.getProposal(id);
    }

    @Operation(summary = "제안 수정")
    @PatchMapping("/{id}")
    public ResponseEntity<Void> updateProposal(@PathVariable Long id,
                                               @Valid @RequestBody ProposalUpdateRequest request){
        proposalService.updateProposal(id, request);
        return ResponseEntity.noContent().build();
    }

    @Operation(summary = "제안 삭제 (분석 중인 회차가 있으면 409)")
    @DeleteMapping("/{id}")
    public ResponseEntity<Void> deleteProposal(@PathVariable Long id){
        proposalService.deleteProposal(id);
        return ResponseEntity.noContent().build();
    }
}
