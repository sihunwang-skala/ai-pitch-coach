package com.captainq.coach.video;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.attempt.AttemptStatus;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.storage.PresignedUpload;
import com.captainq.coach.proposal.ProposalAccess;
import com.captainq.coach.video.dto.VideoCompleteResponse;
import com.captainq.coach.video.dto.VideoUploadRequest;
import com.captainq.coach.video.dto.VideoUploadResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDateTime;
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

    // 3GiB — 프론트 MAX_VIDEO_BYTES · ErrorCode.VIDEO_TOO_LARGE 문구와 같음. S3 한 번 PUT 한도(5GB) 안.
    // 엔진도 이만큼 받아야 함: 엔진 MEDIA_MAX_MB(기본 2048)를 3072 이상으로, 영상 임시 디스크(emptyDir)도 넉넉히
    public static final long MAX_SIZE_BYTES = 3L * 1024 * 1024 * 1024;
    private static final ZoneId SEOUL = ZoneId.of("Asia/Seoul");

    // 올릴 수 있는 형식 → 저장할 때 붙일 확장자. 브라우저 녹화(MediaRecorder)는 크롬 webm, 사파리 mp4
    private static final Map<String, String> EXTENSIONS = Map.of(
            "video/mp4", ".mp4",
            "video/webm", ".webm",
            "video/quicktime", ".mov");

    private final VideoRepository videoRepository;
    private final AttemptRepository attemptRepository;
    private final ObjectStorage objectStorage;
    private final ProposalAccess proposalAccess; // 영상 주소는 제안 주소 밖이라 여기서 내 제안의 영상인지 확인

    // 업로드 주소 발급. 영상 줄을 PENDING으로 만들고, 그 id로 객체 키를 정해 주소를 서명한다
    @Transactional
    public VideoUploadResponse requestUpload(VideoUploadRequest request) {
        Attempt attempt = attemptRepository.findById(request.attemptId())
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

        Video video = videoRepository.save(Video.requested(attempt, contentType, request.sizeBytes()));
        // 키는 서버가 만든 값만으로 (사용자가 보낸 파일 이름은 쓰지 않음 — 경로가 끼어드는 것 방지)
        video.assignStorageKey("videos/" + attempt.getId() + "/" + video.getId() + "/original" + extension);

        PresignedUpload upload = objectStorage.createUploadUrl(video.getStorageKey(), contentType, request.sizeBytes());
        return new VideoUploadResponse(video.getId(), upload.url(), upload.headers(),
                LocalDateTime.ofInstant(upload.expiresAt(), SEOUL));
    }

    // 업로드 완료 확인 — 브라우저가 "다 올렸어요"라고 해도 믿지 않고 저장소에 직접 물어본다
    @Transactional
    public VideoCompleteResponse completeUpload(Long videoId) {
        Video video = getVideoEntity(videoId);
        if (video.isUploaded()) { // 완료를 두 번 불러도 같은 결과 (멱등)
            return VideoCompleteResponse.from(video);
        }

        // 저장소에 없으면 아직 안 올라간 것
        long size = objectStorage.findSize(video.getStorageKey())
                .orElseThrow(() -> new BusinessException(ErrorCode.VIDEO_UPLOAD_INCOMPLETE));
        // S3는 서명한 크기와 다르면 거절하지만 로컬 가짜 저장소는 막지 않고, 한도는 우리 규칙이라 서버가 마지막으로 확인
        // 실패해도 회차는 UPLOADING 그대로 → 프론트가 다시 PUT 하거나 새 주소를 받아 재시도
        if (size != video.getDeclaredSizeBytes() || size > MAX_SIZE_BYTES) {
            throw new BusinessException(ErrorCode.VIDEO_UPLOAD_INCOMPLETE);
        }

        video.markUploaded(size);
        return VideoCompleteResponse.from(video);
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
        return videoRepository.findById(videoId)
                .filter(found -> proposalAccess.canAccess(found.getAttempt().getProposal().getId())) // 남의 제안 영상은 없는 것처럼
                .orElseThrow(() -> new BusinessException(ErrorCode.VIDEO_NOT_FOUND));
    }
}
