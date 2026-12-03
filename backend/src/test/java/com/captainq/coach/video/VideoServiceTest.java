package com.captainq.coach.video;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.storage.PresignedUpload;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalAccess;
import com.captainq.coach.video.dto.VideoCompleteResponse;
import com.captainq.coach.video.dto.VideoUploadRequest;
import com.captainq.coach.video.dto.VideoUploadResponse;
import org.junit.jupiter.api.Test;
import org.springframework.test.util.ReflectionTestUtils;

import java.time.Instant;
import java.time.LocalDateTime;
import java.util.Map;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class VideoServiceTest {

    private final VideoRepository videoRepository = mock(VideoRepository.class);
    private final AttemptRepository attemptRepository = mock(AttemptRepository.class);
    private final ObjectStorage objectStorage = mock(ObjectStorage.class);
    private final ProposalAccess proposalAccess = allowAll();
    private final VideoService service = new VideoService(videoRepository, attemptRepository, objectStorage, proposalAccess);

    // 주인 확인은 ProposalOwnershipIntegrationTest에서. 여기서는 모두 내 제안으로 봄
    private static ProposalAccess allowAll() {
        ProposalAccess access = mock(ProposalAccess.class);
        when(access.canAccess(any())).thenReturn(true);
        return access;
    }

    private final Attempt attempt = Attempt.uploaded(mock(Proposal.class), 1);

    // ── 업로드 주소 받기 ──

    @Test
    void 업로드_주소를_받으면_서버가_만든_키와_한국_시간_만료를_줌() {
        ReflectionTestUtils.setField(attempt, "id", 3L);
        when(attemptRepository.findById(3L)).thenReturn(Optional.of(attempt));
        when(videoRepository.save(any(Video.class))).thenAnswer(call -> {
            Video saved = call.getArgument(0);
            ReflectionTestUtils.setField(saved, "id", 12L);
            return saved;
        });
        when(objectStorage.createUploadUrl("videos/3/12/original.webm", "video/webm", 500L))
                .thenReturn(new PresignedUpload("https://s3/put", Map.of("Content-Type", "video/webm"),
                        Instant.parse("2026-11-18T05:15:00Z")));

        VideoUploadResponse response = service.requestUpload(
                new VideoUploadRequest(3L, "../../발표.webm", "video/webm", 500L)); // 파일 이름은 키에 안 씀

        assertThat(response.videoId()).isEqualTo(12L);
        assertThat(response.expiresAt()).isEqualTo(LocalDateTime.of(2026, 11, 18, 14, 15)); // UTC 05:15 → 한국 14:15
    }

    @Test
    void 브라우저_녹화의_코덱_글자는_떼고_형식만_씀() {
        ReflectionTestUtils.setField(attempt, "id", 3L);
        when(attemptRepository.findById(3L)).thenReturn(Optional.of(attempt));
        when(videoRepository.save(any(Video.class))).thenAnswer(call -> {
            Video saved = call.getArgument(0);
            ReflectionTestUtils.setField(saved, "id", 12L);
            return saved;
        });
        when(objectStorage.createUploadUrl("videos/3/12/original.webm", "video/webm", 500L))
                .thenReturn(new PresignedUpload("https://s3/put", Map.of("Content-Type", "video/webm"),
                        Instant.parse("2026-11-18T05:15:00Z")));

        VideoUploadResponse response = service.requestUpload(
                new VideoUploadRequest(3L, "녹화.webm", "video/webm;codecs=vp9,opus", 500L));

        assertThat(response.headers()).containsEntry("Content-Type", "video/webm");
        assertThat(VideoService.baseContentType(" Video/MP4 ; codecs=avc1")).isEqualTo("video/mp4");
    }

    @Test
    void 영상이_아닌_형식과_3GB_넘는_영상은_주소를_주지_않음() {
        when(attemptRepository.findById(3L)).thenReturn(Optional.of(attempt));

        assertError(() -> service.requestUpload(new VideoUploadRequest(3L, "a.avi", "video/x-msvideo", 10L)),
                ErrorCode.VIDEO_INVALID_FORMAT);
        assertError(() -> service.requestUpload(
                new VideoUploadRequest(3L, "a.mp4", "video/mp4", VideoService.MAX_SIZE_BYTES + 1)),
                ErrorCode.VIDEO_TOO_LARGE);
        verify(videoRepository, never()).save(any());
    }

    // ── 업로드 완료 확인 (TODO를 채우면 통과) ──

    @Test
    void 저장소에_말한_크기대로_있으면_올리기_끝() {
        Video video = pendingVideo(500L);
        when(objectStorage.findSize("videos/3/12/original.mp4")).thenReturn(Optional.of(500L));

        VideoCompleteResponse response = service.completeUpload(12L);

        assertThat(response.status()).isEqualTo(VideoStatus.UPLOADED);
        assertThat(response.sizeBytes()).isEqualTo(500L);
        assertThat(video.isUploaded()).isTrue();
    }

    @Test
    void 저장소에_파일이_없으면_409이고_다시_올릴_수_있게_그대로_둠() {
        Video video = pendingVideo(500L);
        when(objectStorage.findSize("videos/3/12/original.mp4")).thenReturn(Optional.empty());

        assertError(() -> service.completeUpload(12L), ErrorCode.VIDEO_UPLOAD_INCOMPLETE);
        assertThat(video.getStatus()).isEqualTo(VideoStatus.PENDING);
    }

    @Test
    void 실제_크기가_말한_크기와_다르면_409() {
        pendingVideo(500L);
        when(objectStorage.findSize("videos/3/12/original.mp4")).thenReturn(Optional.of(321L));

        assertError(() -> service.completeUpload(12L), ErrorCode.VIDEO_UPLOAD_INCOMPLETE);
    }

    @Test
    void 이미_확인한_영상은_저장소에_다시_묻지_않고_같은_결과() {
        Video video = pendingVideo(500L);
        video.markUploaded(500L);

        VideoCompleteResponse response = service.completeUpload(12L);

        assertThat(response.status()).isEqualTo(VideoStatus.UPLOADED);
        verify(objectStorage, never()).findSize(any());
    }

    // ── 다시 보기 ──

    @Test
    void 올리기가_안_끝난_영상은_다시_보기_주소를_주지_않음() {
        pendingVideo(500L);

        assertError(() -> service.getDownloadUrl(12L), ErrorCode.VIDEO_NOT_UPLOADED);
    }

    private Video pendingVideo(long declaredSizeBytes) {
        Video video = Video.requested(attempt, "video/mp4", declaredSizeBytes);
        ReflectionTestUtils.setField(video, "id", 12L);
        video.assignStorageKey("videos/3/12/original.mp4");
        when(videoRepository.findById(12L)).thenReturn(Optional.of(video));
        return video;
    }

    private void assertError(Runnable call, ErrorCode expected) {
        assertThatThrownBy(call::run)
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode")
                .isEqualTo(expected);
    }
}
