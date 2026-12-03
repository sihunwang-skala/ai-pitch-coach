package com.captainq.coach.proposal;

import com.captainq.coach.global.entity.BaseTimeEntity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.Table;
import lombok.AccessLevel;
import org.hibernate.annotations.DynamicUpdate;
import lombok.Builder;
import lombok.Getter;
import lombok.NoArgsConstructor;

import java.time.LocalDate;
import java.time.LocalDateTime;

// DynamicUpdate: 바뀐 칸만 UPDATE (touch()가 updatedAt만 쓰게). 엔진에 보낸 버전·발표 건 번호는 다른 요청이 쿼리로 바꾸는 칸이라
// 엔티티 전체를 쓰면 그 사이 바뀐 값을 예전 값으로 덮을 수 있음 (#149 인서 님)
@DynamicUpdate
@Entity
@Table(indexes = @Index(name = "idx_proposal_owner", columnList = "owner_id"))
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

    // 제안 전략 (발표 종류). 안 골랐으면 null
    @Enumerated(EnumType.STRING)
    @Column(length = 30)
    private PresentationStrategy presentationStrategy;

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

    // 주인 (users.id). 목록·조회는 내 것만 (ProposalAccess). 회차·문서·리포트·질의응답은 제안을 따라감.
    // null = 소유자가 확인되지 않은 제안. 확인된 이관 전까지 일반 사용자의 조회에서 제외한다.
    @Column(name = "owner_id", updatable = false)
    private Long ownerId;

    // 마지막으로 올린 발표 대본 파일 이름과 올린 때 (파일은 저장하지 않음, V13). 안 올렸거나 지웠으면 둘 다 null.
    // 있으면 제안 홈·내 제안 카드의 ② 발표 스크립트가 완료
    private String scriptFileName;
    private LocalDateTime scriptImportedAt;

    @Builder
    private Proposal(String title, String clientName, LocalDate proposalDueDate,
                     LocalDate presentationDate, Integer presentationMinutes, Integer qaMinutes,
                     PresentationStrategy presentationStrategy){
        this.title = title;
        this.clientName = clientName;
        this.proposalDueDate = proposalDueDate;
        this.presentationDate = presentationDate;
        this.presentationMinutes = presentationMinutes;
        this.qaMinutes = qaMinutes;
        this.presentationStrategy = presentationStrategy;
        this.currentStep = 1;
        this.status = ProposalStatus.IN_PROGRESS;
    }

    public void assignOwner(Long ownerId) {
        if (ownerId == null || (this.ownerId != null && !this.ownerId.equals(ownerId))) {
            throw new IllegalStateException("제안 소유자는 생성 시 지정합니다");
        }
        this.ownerId = ownerId;
    }

    // 발표 대본을 올림 (다시 올리면 덮어씀)
    public void recordScriptImport(String fileName, LocalDateTime importedAt) {
        this.scriptFileName = fileName;
        this.scriptImportedAt = importedAt;
    }

    // 발표 대본 기록을 지움 (대본 지우기에서만 — 발표 자료가 바뀌어 스크립트를 다시 만들어도 남김)
    public void clearScriptImport() {
        this.scriptFileName = null;
        this.scriptImportedAt = null;
    }

    public boolean isScriptImported() {
        return scriptImportedAt != null;
    }

    @Override
    public void touch() {
        super.touch();
    }

    // 설정 폼 값으로 기본 정보 수정 (setter 대신 의미 있는 메서드 하나로)
    public void update(String title, String clientName, LocalDate proposalDueDate,
                       LocalDate presentationDate, Integer presentationMinutes, Integer qaMinutes,
                       PresentationStrategy presentationStrategy) {
        this.title = title;
        this.clientName = clientName;
        this.proposalDueDate = proposalDueDate;
        this.presentationDate = presentationDate;
        this.presentationMinutes = presentationMinutes;
        this.qaMinutes = qaMinutes;
        this.presentationStrategy = presentationStrategy;
    }
}
