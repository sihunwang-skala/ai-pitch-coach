package com.captainq.coach.proposal.dto;

import com.captainq.coach.proposal.PresentationStrategy;
import com.captainq.coach.proposal.Proposal;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;

import java.time.LocalDate;

public record ProposalCreateRequest(@NotBlank(message = "제안 이름을 입력해 주세요")
                                    @Size(max = 255, message = "제안 이름은 255자까지 쓸 수 있어요")
                                    String title,
                                    @Size(max = 255, message = "발주처는 255자까지 쓸 수 있어요") String clientName,
                                    LocalDate proposalDueDate,
                                    LocalDate presentationDate,
                                    @Positive(message = "시간은 1분 이상이어야 해요") Integer presentationMinutes,
                                    @Positive(message = "시간은 1분 이상이어야 해요") Integer qaMinutes,
                                    PresentationStrategy presentationStrategy // 제안 전략. 안 골랐으면 null
) {
    public Proposal toEntity() {
        return Proposal.builder()
                .title(title)
                .clientName(clientName)
                .proposalDueDate(proposalDueDate)
                .presentationDate(presentationDate)
                .presentationMinutes(presentationMinutes)
                .qaMinutes(qaMinutes)
                .presentationStrategy(presentationStrategy)
                .build();
    }
}
