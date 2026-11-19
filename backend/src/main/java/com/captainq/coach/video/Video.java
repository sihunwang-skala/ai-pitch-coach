package com.captainq.coach.video;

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

/**
 * 회차의 발표 영상 한 개. 파일은 저장소(S3)에 있고, 여기에는 객체 키만 둔다 (서명 주소는 저장하지 않음).
 * 같은 회차에 다시 올리면 영상 줄이 하나 더 생기고, 분석 요청 때 고른 videoId를 쓴다.
 */
@Entity
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class Video extends BaseTimeEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "attempt_id", nullable = false)
    private Attempt attempt;

    // 객체 키는 id가 정해진 뒤에 붙임 (videos/{attemptId}/{videoId}/original.mp4) — 저장 직후 같은 트랜잭션에서 채움
    private String storageKey;

    private String timelineKey; // 분석 요청 때 받은 브라우저 감지 결과 위치. 분석 전이면 null

    @Column(nullable = false)
    private String contentType;

    @Column(nullable = false)
    private long declaredSizeBytes; // 업로드 주소를 받을 때 말한 크기

    private Long uploadedSizeBytes; // 완료 확인에서 저장소에 실제로 있던 크기. 확인 전이면 null

    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private VideoStatus status;

    private Video(Attempt attempt, String contentType, long declaredSizeBytes) {
        this.attempt = attempt;
        this.contentType = contentType;
        this.declaredSizeBytes = declaredSizeBytes;
        this.status = VideoStatus.PENDING;
    }

    // 업로드 주소를 발급할 때: 아직 올라간 것은 아님
    public static Video requested(Attempt attempt, String contentType, long declaredSizeBytes) {
        return new Video(attempt, contentType, declaredSizeBytes);
    }

    // 저장 직후 id로 만든 객체 키를 붙임
    public void assignStorageKey(String storageKey) {
        this.storageKey = storageKey;
    }

    // 완료 확인 통과: 실제 크기를 남기고 올리기 끝
    public void markUploaded(long uploadedSizeBytes) {
        this.uploadedSizeBytes = uploadedSizeBytes;
        this.status = VideoStatus.UPLOADED;
    }

    // 분석 요청 때 timeline을 저장한 위치 (재분석 때 다시 씀)
    public void assignTimelineKey(String timelineKey) {
        this.timelineKey = timelineKey;
    }

    public boolean isUploaded() {
        return status == VideoStatus.UPLOADED;
    }
}
