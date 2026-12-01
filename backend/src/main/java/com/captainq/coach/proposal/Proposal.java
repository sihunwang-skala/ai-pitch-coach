package com.captainq.coach.proposal;

import com.captainq.coach.global.entity.BaseTimeEntity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import com.captainq.coach.document.DocumentType;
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

    // 엔진 발표 건에 마지막으로 보낸 발표 자료(SLIDES) 버전. 안 보냈으면 null.
    // 같은 버전이면 분석할 때마다 다시 보내지 않으려고 (EngineProjectLinker). 발표 건을 새로 만들면 null로 돌아감
    private Integer engineSlidesVersion;

    // 엔진 발표 건에 글로 보낸 RFP·제안서 버전 (발표 자료와 같은 규칙). 엔진은 이 글로 숫자 대조·발표 전략을 만듦
    private Integer engineRfpVersion;
    private Integer engineProposalDocVersion;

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

    /**
     * 문서를 지움: 엔진 발표 건에 그 종류를 보낸 적이 있으면 보낸 버전을 0으로 (안 보냈으면 그대로 null).
     * 0 = "엔진에 지운 문서가 남아 있음". 버전은 1부터라 0과 겹치지 않아서, 지운 뒤 다시 올린 v1도 "아직 안 보낸 버전"으로 보고 보냄.
     * 다시 안 올리면 다음 분석 때 EngineProjectLinker가 엔진 발표 건에서 그 자료를 비움 (지운 자료로 분석하지 않게)
     */
    public void markEngineDocumentRemoved(DocumentType type) {
        switch (type) {
            case SLIDES -> engineSlidesVersion = engineSlidesVersion == null ? null : 0;
            case RFP -> engineRfpVersion = engineRfpVersion == null ? null : 0;
            case PROPOSAL_DOC -> engineProposalDocVersion = engineProposalDocVersion == null ? null : 0;
        }
    }
}
