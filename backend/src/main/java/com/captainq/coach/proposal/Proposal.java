package com.captainq.coach.proposal;

import com.captainq.coach.global.entity.BaseTimeEntity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import lombok.AccessLevel;
import lombok.Builder;
import lombok.Getter;
import lombok.NoArgsConstructor;

import java.time.LocalDate;

@Entity
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class Proposal extends BaseTimeEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false)
    private String title;

    private String clientName;

    private LocalDate proposalDueDate;

    private LocalDate presentationDate;

    private Integer presentationMinutes;

    private Integer qaMinutes;

    private int currentStep;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private ProposalStatus status;

    @Column(unique = true)
    private String engineProjectId;

    @Builder
    private Proposal(String title, String clientName, LocalDate proposalDueDate,
                     LocalDate presentationDate, Integer presentationMinutes, Integer qaMinutes){
        this.title = title;
        this.clientName = clientName;
        this.proposalDueDate = proposalDueDate;
        this.presentationDate = presentationDate;
        this.presentationMinutes = presentationMinutes;
        this.qaMinutes = qaMinutes;
        this.currentStep = 1;
        this.status = ProposalStatus.IN_PROGRESS;
    }

    @Override
    public void touch() {
        super.touch();
    }

    // 설정 폼 값으로 기본 정보 수정 (setter 대신 의미 있는 메서드 하나로)
    public void update(String title, String clientName, LocalDate proposalDueDate,
                       LocalDate presentationDate, Integer presentationMinutes, Integer qaMinutes) {
        this.title = title;
        this.clientName = clientName;
        this.proposalDueDate = proposalDueDate;
        this.presentationDate = presentationDate;
        this.presentationMinutes = presentationMinutes;
        this.qaMinutes = qaMinutes;
    }
}
