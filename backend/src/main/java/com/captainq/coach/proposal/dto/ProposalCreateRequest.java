package com.captainq.coach.proposal.dto;

import com.captainq.coach.proposal.Proposal;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import java.time.LocalDate;

public record ProposalCreateRequest(@NotBlank(message = "제안 이름을 입력해 주세요")
                                    @Size(max = 255, message = "제안 이름은 255자까지 쓸 수 있어요")
                                    String title,
                                    String clientName,
                                    LocalDate proposalDueDate,
                                    LocalDate presentationDate,
                                    Integer presentationMinutes,
                                    Integer qaMinutes
) {
    public Proposal toEntity() {
        return Proposal.builder()
                .title(title)
                .clientName(clientName)
                .proposalDueDate(proposalDueDate)
                .presentationDate(presentationDate)
                .presentationMinutes(presentationMinutes)
                .qaMinutes(qaMinutes)
                .build();
    }
}
