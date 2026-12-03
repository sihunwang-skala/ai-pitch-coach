package com.captainq.coach.practice;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.attempt.AttemptStatus;
import com.captainq.coach.engine.dto.EnginePracticeResult;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.storage.PresignedUpload;
import com.captainq.coach.practice.dto.PracticeCreateRequest;
import com.captainq.coach.practice.dto.PracticeCreateResponse;
import com.captainq.coach.practice.dto.PracticeUploadUrlResponse;
import com.captainq.coach.practice.dto.PracticeView;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.time.Duration;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;

/**
 * 부분 연습의 DB 단계 (C6 상태 표). 짧은 트랜잭션만 — 엔진 호출은 PracticeService가 이 밖에서 함.
 * 잠금 순서: 사용자(advisory) → 회차 줄 → 연습 줄. 상태 변경은 지금 토큰을 가진 요청만
 */
@Component
@RequiredArgsConstructor
@Transactional
public class PracticeStore {

    static final int MAX_DONE = 3;                              // 같은 회차·메시지의 완료 상한 (F5)
    static final int MAX_TRIES = 10;                            // 같은 회차·메시지의 만들기 상한 (안 올림·실패 포함) — 업로드 주소를 끝없이 주지 않게
    static final long MAX_AUDIO_BYTES = 10L * 1024 * 1024;      // 10MB
    static final Duration LEASE = Duration.ofSeconds(180);      // 분석 접수 임대 (엔진 호출 제한 120초 + 여유)
    static final int OWNER_LOCK_SPACE = 31_002;                 // 사용자 잠금 공간 (회차 분석 시작 잠금 31_0001과 다름)
    static final String OWNER_BUSY_MESSAGE = "다른 부분 연습을 분석하고 있어요. 그 분석이 끝난 뒤 다시 시도해 주세요";
    static final String LIMIT_REACHED = "PRACTICE_LIMIT";       // 결과가 왔지만 그사이 완료 3건이 채워짐 (완료 4건이 생기지 않게)
    private static final ZoneId SEOUL = ZoneId.of("Asia/Seoul");

    // 받는 녹음 형식(MIME의 ; 앞) → 저장 확장자 (C6: mp4는 m4a)
    private static final Map<String, String> EXTENSIONS = Map.of(
            "audio/webm", "webm",
            "audio/ogg", "ogg",
            "audio/mp4", "m4a",
            "audio/wav", "wav");

    private final PracticeRepository practiceRepository;
    private final AttemptRepository attemptRepository;
    private final ObjectStorage objectStorage;
    private final JsonMapper jsonMapper;

    // 만들기: 회차 잠금 안에서 번호를 정함 (UNIQUE(attempt_id, message_id, try_no)). 실패·미전송은 완료 3회에 안 들어가고, 전체 만들기는 10번까지
    public PracticeCreateResponse create(Long proposalId, Long attemptId, PracticeCreateRequest request) {
        Attempt attempt = attemptRepository.findByIdForUpdate(attemptId)
                .filter(found -> found.getProposal().getId().equals(proposalId))
                .orElseThrow(() -> new BusinessException(ErrorCode.ATTEMPT_NOT_FOUND));
        if (attempt.getStatus() != AttemptStatus.DONE) {
            throw new BusinessException(ErrorCode.REPORT_NOT_DONE);
        }
        if (!reportMessageIds(attempt).contains(request.messageId())) {
            throw new BusinessException(ErrorCode.PRACTICE_MESSAGE_NOT_FOUND);
        }
        String contentType = baseContentType(request.contentType());
        String extension = EXTENSIONS.get(contentType);
        if (extension == null || request.sizeBytes() <= 0 || request.sizeBytes() > MAX_AUDIO_BYTES) {
            throw new BusinessException(ErrorCode.PRACTICE_AUDIO_INVALID);
        }
        long done = practiceRepository.countByAttemptIdAndMessageIdAndStatus(attemptId, request.messageId(),
                PracticeStatus.DONE);
        if (done >= MAX_DONE) {
            throw new BusinessException(ErrorCode.PRACTICE_LIMIT);
        }
        int tryNo = practiceRepository.findLastTryNo(attemptId, request.messageId()) + 1;
        if (tryNo > MAX_TRIES) { // 완료 3건은 위에서, 여기는 안 올리거나 실패한 것까지 센 전체 (번호는 지우지 않아 빈틈없이 늘어남)
            throw new BusinessException(ErrorCode.PRACTICE_TRY_LIMIT);
        }
        Practice practice = practiceRepository.save(Practice.requested(attempt, request.messageId(), tryNo,
                request.line(), request.sizeBytes()));
        practice.assignAudioKey(extension);
        PresignedUpload upload = objectStorage.createUploadUrl(practice.getAudioKey(), contentType, request.sizeBytes());
        return new PracticeCreateResponse(practice.getId(), tryNo, done, upload.url(), upload.headers(),
                LocalDateTime.ofInstant(upload.expiresAt(), SEOUL));
    }

    // 업로드 주소 재발급: 실제로 올리는 중이고 아직 분석에 보낸 적 없는 연습에만 (#350 인서 님).
    // 임대가 끝난 접수·엔진 바쁨으로 되돌린 접수는 엔진이 이미 그 녹음을 받았을 수 있어서 같은 녹음으로 analyze만 다시
    public PracticeUploadUrlResponse reissueUploadUrl(Long proposalId, Long attemptId, Long practiceId) {
        attempt(proposalId, attemptId);
        Practice practice = practiceForUpdate(attemptId, practiceId);
        if (!practice.acceptsUpload()) {
            throw new BusinessException(ErrorCode.ATTEMPT_INVALID_STATUS);
        }
        practice.uploadUrlReissued();
        PresignedUpload upload = objectStorage.createUploadUrl(practice.getAudioKey(),
                contentTypeOf(practice.getAudioKey()), practice.getSizeBytes());
        return new PracticeUploadUrlResponse(upload.url(), upload.headers(),
                LocalDateTime.ofInstant(upload.expiresAt(), SEOUL));
    }

    /**
     * 분석 접수 전에 녹음을 고정해야 하면 복사할 원본 키 (아직 고정 전이고 끝나지도 분석 중이지도 않음). 아니면 empty.
     * 복사(저장소 호출)는 PracticeService가 트랜잭션 밖에서 함
     */
    @Transactional(readOnly = true)
    public Optional<String> freezeSource(Long proposalId, Long attemptId, Long practiceId, LocalDateTime now) {
        attempt(proposalId, attemptId);
        Practice practice = practice(attemptId, practiceId);
        boolean answered = practice.getStatus() == PracticeStatus.DONE || practice.getStatus() == PracticeStatus.FAILED
                || practice.isAnalyzing(now);
        return answered || practice.getAnalyzedKey() != null ? Optional.empty() : Optional.of(practice.getAudioKey());
    }

    /**
     * 분석 접수 (C6: 사용자·회차 순서로 잠그고 완료 수·활성 분석을 확인한 뒤 180초 임대와 토큰을 기록).
     * 이미 DONE(또는 FAILED)이면 한도 확인보다 먼저 그대로, 같은 연습이 분석 중이면 그대로(202).
     * 처음 접수면 frozen(트랜잭션 밖에서 복사해 둔 녹음)을 고정하고, 이미 고정했으면 그 녹음 그대로 (frozen은 안 씀)
     */
    public PracticeClaim claim(Long proposalId, Long attemptId, Long practiceId, FrozenAudio frozen, LocalDateTime now) {
        Long ownerId = attempt(proposalId, attemptId).getProposal().getOwnerId();
        if (ownerId != null) { // 주인 없는 옛 제안(로그인 전)은 사용자 슬롯 없이 (회차 분석 한도와 같은 규칙)
            practiceRepository.lockOwner(OWNER_LOCK_SPACE, Long.hashCode(ownerId));
        }
        Attempt attempt = attemptRepository.findByIdForUpdate(attemptId)
                .orElseThrow(() -> new BusinessException(ErrorCode.ATTEMPT_NOT_FOUND));
        Practice practice = practiceForUpdate(attemptId, practiceId);
        if (practice.getStatus() == PracticeStatus.DONE || practice.getStatus() == PracticeStatus.FAILED
                || practice.isAnalyzing(now)) {
            return PracticeClaim.answered(view(practice, now));
        }
        // 끝까지 안 올라감 (S3는 서명 크기와 다르면 막지만 로컬 저장소는 안 막음). 크기는 복사본에서 잠그기 전에 잼 (#350 인서 님)
        if (practice.getAnalyzedKey() == null && (frozen == null || frozen.size() != practice.getSizeBytes())) {
            throw new BusinessException(ErrorCode.PRACTICE_AUDIO_NOT_UPLOADED);
        }
        if (doneCount(practice) >= MAX_DONE) {
            throw new BusinessException(ErrorCode.PRACTICE_LIMIT);
        }
        if (ownerId != null && practiceRepository.countAnalyzingByOwner(ownerId, practice.getId(), now) > 0) {
            throw new BusinessException(ErrorCode.ANALYSIS_QUEUE_FULL, OWNER_BUSY_MESSAGE);
        }
        practice.freezeAudio(frozen == null ? null : frozen.key()); // 이미 고정했으면 그대로
        String token = UUID.randomUUID().toString();
        practice.claim(token, now.plus(LEASE));
        return PracticeClaim.started(token, practice, attempt.getEngineReportId());
    }

    // 엔진이 바쁨·연결 실패: 같은 녹음으로 다시 접수할 수 있게 UPLOADING으로 (내 토큰일 때만)
    public void release(Long practiceId, String token) {
        practiceRepository.findByIdForUpdate(practiceId).ifPresent(practice -> practice.release(token));
    }

    /**
     * 엔진 결과 저장. 내 토큰이 아니면(임대가 끝나 다른 요청이 다시 접수함) 버리고 지금 상태를 돌려줌.
     * 회차 줄을 잠그고 완료 수를 다시 셈 → 같은 메시지 완료가 4건이 되지 않음. 제안을 그사이 지웠으면 null
     */
    public PracticeView complete(Long practiceId, String token, EnginePracticeResult result, LocalDateTime now) {
        Practice practice = lockedWithAttempt(practiceId);
        if (practice == null) {
            return null;
        }
        if (practice.holds(token)) {
            if (doneCount(practice) >= MAX_DONE) {
                practice.fail(token, LIMIT_REACHED);
            } else {
                practice.complete(token, jsonMapper.writeValueAsString(result));
            }
        }
        return view(practice, now);
    }

    // 확정 실패 (엔진 400·404). 완료 횟수에 안 들어가고 새 연습을 만들 수 있음
    public PracticeView fail(Long practiceId, String token, String reason, LocalDateTime now) {
        Practice practice = lockedWithAttempt(practiceId);
        if (practice == null) {
            return null;
        }
        practice.fail(token, reason);
        return view(practice, now);
    }

    @Transactional(readOnly = true)
    public PracticeView find(Long proposalId, Long attemptId, Long practiceId, LocalDateTime now) {
        attempt(proposalId, attemptId);
        return view(practice(attemptId, practiceId), now);
    }

    // 목록 (tryNo 순). 이 회차 리포트에 없는 메시지면 빈 목록
    @Transactional(readOnly = true)
    public List<PracticeView> list(Long proposalId, Long attemptId, String messageId, LocalDateTime now) {
        attempt(proposalId, attemptId);
        List<Practice> practices = practiceRepository.findAllByAttemptIdAndMessageIdOrderByTryNoAsc(attemptId, messageId);
        long done = practices.stream().filter(practice -> practice.getStatus() == PracticeStatus.DONE).count();
        return practices.stream().map(practice -> view(practice, done, now)).toList();
    }

    // 다시 듣기 키: 분석에 보낸(고정한) 녹음. 아직 접수 전이면 올린 원본 (다시 듣기 주소는 PracticeService가 발급)
    @Transactional(readOnly = true)
    public String audioKey(Long proposalId, Long attemptId, Long practiceId) {
        attempt(proposalId, attemptId);
        return practice(attemptId, practiceId).playbackKey();
    }

    private Practice lockedWithAttempt(Long practiceId) {
        Long attemptId = practiceRepository.findById(practiceId).map(found -> found.getAttempt().getId()).orElse(null);
        if (attemptId == null || attemptRepository.findByIdForUpdate(attemptId).isEmpty()) {
            return null;
        }
        return practiceRepository.findByIdForUpdate(practiceId).orElse(null);
    }

    private PracticeView view(Practice practice, LocalDateTime now) {
        return view(practice, doneCount(practice), now);
    }

    private PracticeView view(Practice practice, long completedCount, LocalDateTime now) {
        EnginePracticeResult result = practice.getResultJson() == null ? null
                : jsonMapper.readValue(practice.getResultJson(), EnginePracticeResult.class);
        return PracticeViews.of(practice, completedCount, now, result);
    }

    private long doneCount(Practice practice) {
        return practiceRepository.countByAttemptIdAndMessageIdAndStatus(practice.getAttempt().getId(),
                practice.getMessageId(), PracticeStatus.DONE);
    }

    // 주소의 제안과 회차가 맞아야 함 — 다른 제안의 회차는 없는 것처럼 404 (제안 소유는 인터셉터가 봄)
    private Attempt attempt(Long proposalId, Long attemptId) {
        return attemptRepository.findById(attemptId)
                .filter(found -> found.getProposal().getId().equals(proposalId))
                .orElseThrow(() -> new BusinessException(ErrorCode.ATTEMPT_NOT_FOUND));
    }

    // 연습이 그 회차 것이어야 함 — 다른 회차의 연습은 없는 것처럼 404
    private Practice practice(Long attemptId, Long practiceId) {
        return practiceRepository.findById(practiceId)
                .filter(found -> found.getAttempt().getId().equals(attemptId))
                .orElseThrow(() -> new BusinessException(ErrorCode.PRACTICE_NOT_FOUND));
    }

    private Practice practiceForUpdate(Long attemptId, Long practiceId) {
        return practiceRepository.findByIdForUpdate(practiceId)
                .filter(found -> found.getAttempt().getId().equals(attemptId))
                .orElseThrow(() -> new BusinessException(ErrorCode.PRACTICE_NOT_FOUND));
    }

    // 이 회차 리포트의 메시지 ID (report.messages.checks[].id). 엔진을 부르지 않고 회차에 저장된 리포트에서
    private Set<String> reportMessageIds(Attempt attempt) {
        Set<String> ids = new HashSet<>();
        if (attempt.getReportJson() == null) {
            return ids;
        }
        JsonNode checks = jsonMapper.readTree(attempt.getReportJson()).path("messages").path("checks");
        for (JsonNode check : checks) {
            JsonNode id = check.path("id");
            if (id.isString() && !id.asString().isBlank()) {
                ids.add(id.asString());
            }
        }
        return ids;
    }

    // "audio/webm;codecs=opus" → "audio/webm"
    static String baseContentType(String contentType) {
        int semicolon = contentType.indexOf(';');
        String base = semicolon < 0 ? contentType : contentType.substring(0, semicolon);
        return base.trim().toLowerCase();
    }

    private static String contentTypeOf(String audioKey) {
        String extension = audioKey.substring(audioKey.lastIndexOf('.') + 1);
        return EXTENSIONS.entrySet().stream()
                .filter(entry -> entry.getValue().equals(extension))
                .map(Map.Entry::getKey)
                .findFirst()
                .orElseThrow(() -> new IllegalStateException("모르는 녹음 확장자")); // 만들 때 정한 확장자만 있음
    }
}
