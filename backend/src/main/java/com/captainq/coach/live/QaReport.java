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
import jakarta.persistence.ManyToOne;
import jakarta.persistence.Table;
import jakarta.persistence.UniqueConstraint;
import lombok.AccessLevel;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;

/**
 * 질의응답 연습 한 번의 리포트 (Q&A 서버 GET /api/talk/{talk_id}/report 원본 그대로, 시훈 님 #188).
 * Q&A 서버는 리포트를 메모리에만 최근 20회 들고 있어서 다시 켜지면 사라짐 → 받은 것을 여기 남겨 두고 화면이 다시 볼 수 있게.
 * 연습 번호(practice)는 review_state를 이어 주면 발표가 바뀌어도 이어지지만, 기록이 끊기면 1부터 다시라 발표(talkId)까지 같이 봄
 */
@Entity
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
@Table(uniqueConstraints = @UniqueConstraint(columnNames = {"proposal_id", "talk_id", "practice"}))
public class QaReport extends BaseTimeEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "proposal_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private Proposal proposal;

    @Column(name = "talk_id", nullable = false, length = 64)
    private String talkId;

    @Column(nullable = false)
    private int practice;

    // 리포트 원본 JSON (질문·답 받아쓰기가 들어 있어 로그에 찍지 않음)
    @Column(nullable = false, columnDefinition = "text")
    private String reportJson;

    public QaReport(Proposal proposal, String talkId, int practice, String reportJson) {
        this.proposal = proposal;
        this.talkId = talkId;
        this.practice = practice;
        this.reportJson = reportJson;
    }

    // 같은 연습을 다시 받음 (채점이 끝난 뒤 다시 본 것 등) → 최신 원본으로
    public void replace(String reportJson) {
        this.reportJson = reportJson;
    }
}
