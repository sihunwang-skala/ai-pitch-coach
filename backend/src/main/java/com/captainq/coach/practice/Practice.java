package com.captainq.coach.practice;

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
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.annotations.OnDelete;
import org.hibernate.annotations.OnDeleteAction;
import org.hibernate.type.SqlTypes;

import java.time.LocalDateTime;
import java.util.UUID;

/**
 * 부분 연습 한 번 (이 문장 다시 말하기, 작업 문서 W3 C6). 분석이 끝난 회차의 메시지 하나를 음성만 다시 녹음함.
 * 상태는 토큰이 맞을 때만 바뀜 — 임대가 끝난 뒤 다른 요청이 다시 접수했으면 이전 호출의 늦은 응답은 버림 (V8)
 */
@Entity
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)
public class Practice extends BaseTimeEntity {

    public static final int MESSAGE_ID_LENGTH = 20;
    public static final int MAX_LINE_LENGTH = 300;

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "attempt_id", nullable = false)
    @OnDelete(action = OnDeleteAction.CASCADE)
    private Attempt attempt;

    @Column(nullable = false, length = MESSAGE_ID_LENGTH)
    private String messageId;

    @Column(nullable = false)
    private int tryNo;

    @Column(nullable = false, length = MAX_LINE_LENGTH)
    private String line;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private PracticeStatus status;

    @Column(length = 30)
    private String failReason;

    @Column(nullable = false, length = 300)
    private String audioKey;

    // 처음 분석 접수 때 audioKey를 복사해 고정한 녹음. 엔진·다시 듣기는 이것만 씀 (#350 지원 님). 접수 전이면 null
    @Column(length = 300)
    private String analyzedKey;

    @Column(nullable = false)
    private long sizeBytes;

    @JdbcTypeCode(SqlTypes.JSON)   // PostgreSQL jsonb로 저장
    @Column(columnDefinition = "jsonb")
    private String resultJson;

    @Column(length = 36)
    private String analysisToken;

    private LocalDateTime leaseUntil;

    private Practice(Attempt attempt, String messageId, int tryNo, String line, long sizeBytes) {
        this.attempt = attempt;
        this.messageId = messageId;
        this.tryNo = tryNo;
        this.line = line;
        this.sizeBytes = sizeBytes;
        this.status = PracticeStatus.UPLOADING;
        this.audioKey = "practices/" + attempt.getId() + "/pending"; // id가 저장할 때 정해져서 저장 직후 assignAudioKey로 바꿈
    }

    public static Practice requested(Attempt attempt, String messageId, int tryNo, String line, long sizeBytes) {
        return new Practice(attempt, messageId, tryNo, line, sizeBytes);
    }

    // 키는 서버가 만든 값만으로: practices/{회차}/{연습}.{확장자} (C6)
    void assignAudioKey(String extension) {
        this.audioKey = "practices/" + attempt.getId() + "/" + id + "." + extension;
    }

    // 고정할 복사본 키 후보: practices/{회차}/{연습}-{임의}.{확장자} — 같은 폴더라 제안 삭제 정리가 같이 지움.
    // 접수할 때마다 새 이름이라, 동시에 온 다른 요청의 복사가 이미 고정한 녹음을 덮어쓰지 않음
    static String analyzedKeyCandidate(String audioKey) {
        int dot = audioKey.lastIndexOf('.');
        return audioKey.substring(0, dot) + "-" + UUID.randomUUID() + audioKey.substring(dot);
    }

    // 처음 한 번만 고정 (엔진은 practice_id로 결과를 캐시해서, 한 번 보낸 녹음을 바꾸면 다른 녹음에 옛 결과가 붙음)
    void freezeAudio(String key) {
        if (analyzedKey == null) {
            this.analyzedKey = key;
        }
    }

    // 업로드 주소를 다시 줄 수 있는지: 실제로 올리는 중이고 아직 엔진에 보낸 적이 없음 (#350 인서 님 — 임대가 끝난 접수는 같은 녹음으로 analyze만)
    public boolean acceptsUpload() {
        return status == PracticeStatus.UPLOADING && analyzedKey == null;
    }

    // 다시 듣기 키: 고정한 녹음, 아직 접수 전이면 올린 원본
    public String playbackKey() {
        return analyzedKey != null ? analyzedKey : audioKey;
    }

    // 업로드 주소를 다시 줌 — 늦게 도착하는 녹음을 제안 삭제 때 한 번 더 치우는 기준 시각(updatedAt)을 바꿈
    void uploadUrlReissued() {
        touch();
    }

    // 지금 실제로 분석 중인지 (임대가 남은 ANALYZING)
    public boolean isAnalyzing(LocalDateTime now) {
        return status == PracticeStatus.ANALYZING && leaseUntil != null && leaseUntil.isAfter(now);
    }

    // 화면에 보일 상태: 임대가 끝난 ANALYZING은 같은 녹음으로 다시 접수할 수 있는 UPLOADING (재시작·응답 유실 복구)
    public PracticeStatus visibleStatus(LocalDateTime now) {
        return status == PracticeStatus.ANALYZING && !isAnalyzing(now) ? PracticeStatus.UPLOADING : status;
    }

    // 분석 접수: 새 토큰과 임대. 이전 토큰은 무효가 됨
    void claim(String token, LocalDateTime leaseUntil) {
        this.status = PracticeStatus.ANALYZING;
        this.analysisToken = token;
        this.leaseUntil = leaseUntil;
    }

    public boolean holds(String token) {
        return status == PracticeStatus.ANALYZING && token != null && token.equals(analysisToken);
    }

    // 엔진이 바쁨·연결 실패: 같은 녹음으로 다시 접수할 수 있게 (내 토큰일 때만)
    boolean release(String token) {
        if (!holds(token)) {
            return false;
        }
        this.status = PracticeStatus.UPLOADING;
        clearLease();
        return true;
    }

    void complete(String token, String resultJson) {
        if (holds(token)) {
            this.status = PracticeStatus.DONE;
            this.resultJson = resultJson;
            clearLease();
        }
    }

    // 확정 실패 (길이·음원 오류 등). 완료 횟수에 안 들어감
    void fail(String token, String reason) {
        if (holds(token)) {
            this.status = PracticeStatus.FAILED;
            this.failReason = reason;
            clearLease();
        }
    }

    private void clearLease() {
        this.analysisToken = null;
        this.leaseUntil = null;
    }
}
