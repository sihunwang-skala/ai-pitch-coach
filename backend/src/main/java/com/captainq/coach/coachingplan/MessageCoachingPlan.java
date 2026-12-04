package com.captainq.coach.coachingplan;

import com.captainq.coach.global.entity.BaseTimeEntity;
import com.captainq.coach.proposal.Proposal;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;

/**
 * 제안·메시지 하나의 사전 코칭 (작업 문서 W3 C9). 지금 판본(revision)에서 엔진이 준 후보와, 그중 고른 것 하나.
 * 판본이 바뀌면(대본·장표·메시지·자료) refresh로 후보를 바꾸고 고른 것을 지움 → 화면은 다시 고르게 함.
 * 회차를 만들 때 고른 것이 있고 판본이 그대로면 AttemptCoachingPlan으로 복사됨 (V9)
 */
@Entity
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class MessageCoachingPlan extends BaseTimeEntity {

    public static final int MESSAGE_ID_LENGTH = 20;

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "proposal_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private Proposal proposal;

    @Column(nullable = false, length = MESSAGE_ID_LENGTH)
    private String messageId; // 엔진 메시지 고정 ID ("M3")

    @Column(nullable = false, length = 300)
    private String messageText; // 이 판본을 만들 때의 메시지 글 — 회차 스냅샷 때 판본을 다시 계산하는 데 씀

    @Column(nullable = false, length = 64)
    private String revision;

    private Integer slideNo;

    @Column(columnDefinition = "text")
    private String sourceQuote;

    @Column(columnDefinition = "text")
    private String scriptQuote;

    @Column(nullable = false, columnDefinition = "text")
    private String candidatesJson; // [{kind, instruction, anchorText}] — 모양은 CoachingPlanService가 읽고 씀

    // 대본·자료 revision과 별개다. 추천 규칙만 바뀌어도 불변 회차 스냅샷은 유지한다.
    static final int CURRENT_CANDIDATE_VERSION = 2;

    @Column(nullable = false)
    private int candidateVersion;

    @Enumerated(EnumType.STRING)
    @Column(length = 10)
    private CoachingPlanKind selectedKind; // 안 골랐으면 null

    private MessageCoachingPlan(Proposal proposal, String messageId, CoachingContext context, String sourceQuote,
                                String scriptQuote, String candidatesJson) {
        this.proposal = proposal;
        this.messageId = messageId;
        refresh(context, sourceQuote, scriptQuote, candidatesJson);
    }

    public static MessageCoachingPlan suggested(Proposal proposal, String messageId, CoachingContext context,
                                                String sourceQuote, String scriptQuote, String candidatesJson) {
        return new MessageCoachingPlan(proposal, messageId, context, sourceQuote, scriptQuote, candidatesJson);
    }

    // 새 판본의 후보로 바꿈. 예전 판본에서 고른 것은 지움 (자료·대본이 바뀌면 다시 골라야 함, C9)
    public void refresh(CoachingContext context, String sourceQuote, String scriptQuote, String candidatesJson) {
        this.messageText = context.messageText();
        this.revision = context.revision();
        this.slideNo = context.slideNo();
        this.sourceQuote = sourceQuote;
        this.scriptQuote = scriptQuote;
        this.candidatesJson = candidatesJson;
        this.candidateVersion = CURRENT_CANDIDATE_VERSION;
        this.selectedKind = null;
    }

    // 같은 판본에서 원래 선택을 보호해 후보 교체를 보류해도 현재 규칙은 이미 확인했다.
    void markCandidatesChecked() {
        candidateVersion = CURRENT_CANDIDATE_VERSION;
    }

    // kind가 null이면 선택 해제
    public void select(CoachingPlanKind kind) {
        if (kind == null && selectedKind != null) {
            // 보호하던 선택을 푼 뒤 첫 조회에서는 지금 규칙의 후보를 다시 받을 수 있게 한다.
            candidateVersion = 0;
        }
        this.selectedKind = kind;
        touch();
    }
}
