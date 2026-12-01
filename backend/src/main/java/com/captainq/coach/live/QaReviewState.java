package com.captainq.coach.live;

import com.captainq.coach.global.entity.BaseTimeEntity;
import com.captainq.coach.proposal.Proposal;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.OneToOne;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;

/**
 * 제안 하나의 질의응답 "다시 출제" 기록 (Q&A 서버의 review_state, 시훈 님 #188). 틀렸거나 부족했던 질문을 다음 연습에 다시 묻는 데 씀.
 * Q&A 서버는 메모리에만 들고 있어서, 리포트·next_round 응답에 온 것을 여기 남기고 새 발표 /api/talk/start 때 그대로 돌려줌.
 * 안 돌려주면 다시 켜지거나 녹화를 새로 할 때 기록이 사라짐. 글 모양은 Q&A 서버만 알아서 그대로 저장
 */
@Entity
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class QaReviewState extends BaseTimeEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @OneToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "proposal_id", nullable = false, unique = true)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private Proposal proposal;

    @Column(nullable = false, columnDefinition = "text")
    private String stateJson;

    public QaReviewState(Proposal proposal, String stateJson) {
        this.proposal = proposal;
        this.stateJson = stateJson;
    }

    public void replace(String stateJson) {
        this.stateJson = stateJson;
    }
}
