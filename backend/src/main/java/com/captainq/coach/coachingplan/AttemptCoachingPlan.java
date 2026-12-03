package com.captainq.coach.coachingplan;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.global.entity.BaseTimeEntity;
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
 * 회차를 만들 때 고정한 사전 코칭 계획 하나 (작업 문서 W3 C9, 불변). 분석 요청 timeline.coaching_plans로 보냄.
 * 만든 뒤에는 바꾸지 않음 → 나중에 대본·선택을 바꿔도 이 회차는 그때 값으로 분석·재분석됨. 회차를 지우면 같이 지워짐 (V9)
 */
@Entity
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class AttemptCoachingPlan extends BaseTimeEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "attempt_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private Attempt attempt;

    @Column(nullable = false, length = MessageCoachingPlan.MESSAGE_ID_LENGTH)
    private String messageId;

    @Column(nullable = false, length = 300)
    private String messageText;

    @Column(nullable = false, length = 64)
    private String revision;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 10)
    private CoachingPlanKind kind;

    @Column(nullable = false, columnDefinition = "text")
    private String instruction;

    @Column(nullable = false, columnDefinition = "text")
    private String anchorText;

    private Integer slideNo;

    @Column(columnDefinition = "text")
    private String sourceQuote;

    @Column(columnDefinition = "text")
    private String scriptQuote;

    private AttemptCoachingPlan(Attempt attempt, MessageCoachingPlan plan, CoachingCandidate chosen) {
        this.attempt = attempt;
        this.messageId = plan.getMessageId();
        this.messageText = plan.getMessageText();
        this.revision = plan.getRevision();
        this.kind = chosen.kind();
        this.instruction = chosen.instruction();
        this.anchorText = chosen.anchorText();
        this.slideNo = plan.getSlideNo();
        this.sourceQuote = plan.getSourceQuote();
        this.scriptQuote = plan.getScriptQuote();
    }

    public static AttemptCoachingPlan frozen(Attempt attempt, MessageCoachingPlan plan, CoachingCandidate chosen) {
        return new AttemptCoachingPlan(attempt, plan, chosen);
    }
}
