package com.captainq.coach.qa;

import com.captainq.coach.global.entity.BaseTimeEntity;
import com.captainq.coach.proposal.Proposal;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;

/**
 * 질의응답 연습에서 사용자가 직접 추가한 질문 (제안마다 여러 개, 연습 중에 꼭 물어봄).
 * 고칠 때는 한 줄씩 고치지 않고 목록 전체를 지우고 다시 만든다 (QaQuestionService.updateQuestions) → 변경 메서드가 없음
 */
@Entity
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class QaQuestion extends BaseTimeEntity {

    public static final int MAX_TEXT_LENGTH = 500;

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "proposal_id", nullable = false)
    private Proposal proposal;

    @Column(nullable = false, length = MAX_TEXT_LENGTH)
    private String text;

    // 화면에 보이는 순서 (0부터). (proposal_id, orderNo)에 유니크 제약을 두지 않음:
    // 목록을 통째로 바꿀 때 Hibernate는 지우기보다 넣기를 먼저 실행해서, 제약이 있으면 잠깐 겹쳐 실패함
    private int orderNo;

    private QaQuestion(Proposal proposal, int orderNo, String text) {
        this.proposal = proposal;
        this.orderNo = orderNo;
        this.text = text;
    }

    // 사용자가 추가한 질문
    public static QaQuestion added(Proposal proposal, int orderNo, String text) {
        return new QaQuestion(proposal, orderNo, text);
    }
}
