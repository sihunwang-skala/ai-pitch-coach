package com.captainq.coach.video;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.attempt.AttemptStatus;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.storage.PresignedUpload;
import com.captainq.coach.global.storage.StorageProperties;
import com.captainq.coach.proposal.ProposalCleanup;
import com.captainq.coach.proposal.ProposalAccess;
import com.captainq.coach.video.dto.VideoCompleteResponse;
import com.captainq.coach.video.dto.VideoUploadRequest;
import com.captainq.coach.video.dto.VideoUploadResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Duration;
import java.time.LocalDateTime;
import java.time.temporal.ChronoUnit;
import java.time.ZoneId;
import java.util.Map;
import java.util.Optional;

/**
 * 영상 올리기: 업로드 주소 발급 → (브라우저가 S3에 직접 PUT) → 완료 확인 → 다시 보기 주소.
 * 영상 파일은 우리 서버를 거치지 않는다. 우리는 주소를 발급하고, 다 올라갔는지 확인만 한다.
 */
@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class VideoService {

    public static final long MAX_SIZE_BYTES = 3L * 1024 * 1024 * 1024; // 3GiB — 프론트 MAX_VIDEO_BYTES와 같음. 엔진 MEDIA_MAX_MB(3584)는 이보다 조금 크게 둠
    private static final ZoneId SEOUL = ZoneId.of("Asia/Seoul");

    // 올릴 수 있는 형식 → 저장할 때 붙일 확장자. 브라우저 녹화(MediaRecorder)는 크롬 webm, 사파리 mp4
    private static final Map<String, String> EXTENSIONS = Map.of(
            "video/mp4", ".mp4",
            "video/webm", ".webm",
            "video/quicktime", ".mov");

    private final VideoRepository videoRepository;
    private final AttemptRepository attemptRepository;
    private final ObjectStorage objectStorage;
    private final StorageProperties storageProperties;
    private final ProposalCleanup cleanup;
    private final VideoUploadQuota quota;
    private final ProposalAccess proposalAccess; // 영상 주소는 제안 주소 밖이라 여기서 내 제안의 영상인지 확인

    // 업로드 주소 발급. 영상 줄을 PENDING으로 만들고, 그 id로 객체 키를 정해 주소를 서명한다
    @Transactional
    public VideoUploadResponse requestUpload(VideoUploadRequest request) {
        Attempt attempt = attemptRepository.findByIdForUpdate(request.attemptId())
                .filter(found -> proposalAccess.canAccess(found.getProposal().getId())) // 남의 제안 회차는 없는 것처럼
                .orElseThrow(() -> new BusinessException(ErrorCode.ATTEMPT_NOT_FOUND));
        if (attempt.getStatus() != AttemptStatus.UPLOADING) { // 분석 중·끝난 회차에는 더 올리지 않음
            throw new BusinessException(ErrorCode.ATTEMPT_INVALID_STATUS);
        }
        // 브라우저 녹화(MediaRecorder)는 "video/webm;codecs=vp9,opus"처럼 코덱을 붙여서, ; 앞(형식)만 씀
        // 서명·DB·응답 헤더 모두 이 값으로 → 프론트는 받은 헤더를 그대로 넣어 PUT 하면 서명과 맞음
        String contentType = baseContentType(request.contentType());
        String extension = Optional.ofNullable(EXTENSIONS.get(contentType))
                .orElseThrow(() -> new BusinessException(ErrorCode.VIDEO_INVALID_FORMAT));
        if (request.sizeBytes() > MAX_SIZE_BYTES) {
            throw new BusinessException(ErrorCode.VIDEO_TOO_LARGE);
        }

        Long owner = attempt.getProposal().getOwnerId();
        LocalDateTime now = LocalDateTime.now();
        Duration ttl = storageProperties.uploadUrlTtl();
        LocalDateTime cutoff = now.minus(ttl);
        var recent = videoRepository.findTopByAttemptIdAndCreatedAtAfterOrderByIdDesc(attempt.getId(), cutoff);
        if (recent.isPresent()) {
            Video reserved = recent.get();
            if (reserved.isUploaded() || reserved.getDeclaredSizeBytes() != request.sizeBytes()
                    || !reserved.getContentType().equals(contentType)) {
                throw new BusinessException(ErrorCode.VIDEO_UPLOAD_LIMIT);
            }
            Duration remaining = Duration.between(now, reserved.getCreatedAt().plus(ttl)).truncatedTo(ChronoUnit.SECONDS);
            if (remaining.isZero() || remaining.isNegative()) {
                throw new BusinessException(ErrorCode.VIDEO_UPLOAD_LIMIT);
            }
            return uploadResponse(reserved, remaining);
        }
        if (owner != null) {
            quota.reserve(owner, request.sizeBytes(), now, cutoff);
        }

        Video video = videoRepository.save(Video.requested(attempt, contentType, request.sizeBytes()));
        video.assignStorageKey("videos/" + attempt.getId() + "/" + video.getId() + "/upload" + extension);
        VideoUploadResponse response = uploadResponse(video, ttl);
        cleanup.scheduleVideoUploadCleanup(attempt.getProposal().getId(), video.getStorageKey(), LocalDateTime.now().plus(ttl));
        return response;
    }

    private VideoUploadResponse uploadResponse(Video video, Duration ttl) {
        PresignedUpload upload = objectStorage.createUploadUrl(video.getStorageKey(), video.getContentType(),
                video.getDeclaredSizeBytes(), ttl);
        return new VideoUploadResponse(video.getId(), upload.url(), upload.headers(),
                LocalDateTime.ofInstant(upload.expiresAt(), SEOUL));
    }

    // Lock the DB row across verification and promotion, including retries after an uncertain commit.
    @Transactional
    public VideoCompleteResponse completeUpload(Long videoId) {
        Video video = requireAccessible(videoRepository.findByIdForUpdate(videoId));
        if (video.isUploaded()) {
            return VideoCompleteResponse.from(video);
        }

        String uploadKey = video.getStorageKey();
        String finalKey = uploadKey.substring(0, uploadKey.lastIndexOf('/') + 1)
                + "confirmed" + EXTENSIONS.get(video.getContentType());
        var finalized = objectStorage.findSize(finalKey);
        if (finalized.isEmpty()) {
            requireUploadSize(video, objectStorage.findSize(uploadKey));
            if (!objectStorage.copy(uploadKey, finalKey)) {
                throw new BusinessException(ErrorCode.VIDEO_UPLOAD_INCOMPLETE);
            }
            finalized = objectStorage.findSize(finalKey);
        }
        if (finalized.isPresent() && finalized.get() != video.getDeclaredSizeBytes()) {
            objectStorage.deleteOrThrow(finalKey);
        }
        requireUploadSize(video, finalized);
        // Legacy pending rows already have an outstanding PUT to the old original key.
        if (uploadKey.substring(uploadKey.lastIndexOf('/') + 1).startsWith("original.")) {
            cleanup.scheduleVideoUploadCleanup(video.getAttempt().getProposal().getId(), uploadKey,
                    LocalDateTime.now().plus(storageProperties.uploadUrlTtl()));
        }
        video.assignStorageKey(finalKey);
        video.markUploaded(finalized.orElseThrow());
        return VideoCompleteResponse.from(video);
    }

    private void requireUploadSize(Video video, Optional<Long> actualSize) {
        if (actualSize.isEmpty() || actualSize.get() != video.getDeclaredSizeBytes()
                || actualSize.get() > MAX_SIZE_BYTES) {
            throw new BusinessException(ErrorCode.VIDEO_UPLOAD_INCOMPLETE);
        }
    }

    // 다시 보기 주소 (presigned GET). 컨트롤러가 이 주소로 302를 보냄
    public String getDownloadUrl(Long videoId) {
        Video video = getVideoEntity(videoId);
        if (!video.isUploaded()) {
            throw new BusinessException(ErrorCode.VIDEO_NOT_UPLOADED);
        }
        return objectStorage.createDownloadUrl(video.getStorageKey());
    }

    // "video/webm;codecs=vp9,opus" → "video/webm"
    static String baseContentType(String contentType) {
        int semicolon = contentType.indexOf(';');
        String base = semicolon < 0 ? contentType : contentType.substring(0, semicolon);
        return base.trim().toLowerCase();
    }

    private Video getVideoEntity(Long videoId) {
        return requireAccessible(videoRepository.findById(videoId));
    }

    private Video requireAccessible(Optional<Video> candidate) {
        return candidate
                .filter(found -> proposalAccess.canAccess(found.getAttempt().getProposal().getId())) // 남의 제안 영상은 없는 것처럼
                .orElseThrow(() -> new BusinessException(ErrorCode.VIDEO_NOT_FOUND));
    }
}
