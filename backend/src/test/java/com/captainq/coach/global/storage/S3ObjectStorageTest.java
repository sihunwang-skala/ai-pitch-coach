package com.captainq.coach.global.storage;

import org.junit.jupiter.api.Test;
import software.amazon.awssdk.awscore.exception.AwsErrorDetails;
import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.model.CopyObjectRequest;
import software.amazon.awssdk.services.s3.model.NoSuchKeyException;
import org.mockito.ArgumentCaptor;
import software.amazon.awssdk.services.s3.model.DeleteObjectRequest;
import software.amazon.awssdk.services.s3.model.DeleteObjectsRequest;
import software.amazon.awssdk.services.s3.model.DeleteObjectsResponse;
import software.amazon.awssdk.services.s3.model.ListObjectsV2Request;
import software.amazon.awssdk.services.s3.model.ListObjectsV2Response;
import software.amazon.awssdk.services.s3.model.CommonPrefix;
import software.amazon.awssdk.services.s3.model.S3Error;
import software.amazon.awssdk.services.s3.model.S3Exception;
import software.amazon.awssdk.services.s3.model.S3Object;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;

import java.time.Duration;
import java.time.Instant;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * S3 지우기가 실패를 알려 주는지 (가짜 S3 클라이언트, 진짜 S3에는 요청하지 않음).
 * 제안 삭제의 정리 작업이 이 예외를 보고 작업을 남겨 다시 시도함 (#256 지원 님 리뷰)
 */
class S3ObjectStorageTest {

    private final S3Client s3Client = mock(S3Client.class);
    private final S3ObjectStorage storage = new S3ObjectStorage(new StorageProperties(
            new StorageProperties.S3(true, "bucket", "ap-northeast-2"), "unused",
            Duration.ofMinutes(15), Duration.ofHours(1)), s3Client, mock(S3Presigner.class));

    @Test
    void 목록_보기_권한이_없으면_실패를_알림() { // ListBucket 권한 없음
        when(s3Client.listObjectsV2(any(ListObjectsV2Request.class))).thenThrow(s3Error("AccessDenied"));

        assertThatThrownBy(() -> storage.deleteAll("proposals/7/"))
                .isInstanceOf(StorageDeleteException.class)
                .hasMessage("ListObjectsV2:AccessDenied");
        verify(s3Client, never()).deleteObjects(any(DeleteObjectsRequest.class));
    }

    @Test
    void 일부만_지워져도_실패를_알림() { // DeleteObjects는 200으로 와도 응답의 errors에 못 지운 키가 있음
        when(s3Client.listObjectsV2(any(ListObjectsV2Request.class))).thenReturn(ListObjectsV2Response.builder()
                .contents(S3Object.builder().key("proposals/7/RFP/v1.pdf").build(),
                        S3Object.builder().key("proposals/7/RFP/v2.pdf").build())
                .isTruncated(false).build());
        when(s3Client.deleteObjects(any(DeleteObjectsRequest.class))).thenReturn(DeleteObjectsResponse.builder()
                .errors(S3Error.builder().key("proposals/7/RFP/v2.pdf").code("AccessDenied").build()).build());

        assertThatThrownBy(() -> storage.deleteAll("proposals/7/"))
                .isInstanceOf(StorageDeleteException.class)
                .hasMessage("DeleteObjects:partial:AccessDenied");
    }

    @Test
    void 다_지우면_조용히_끝남() {
        when(s3Client.listObjectsV2(any(ListObjectsV2Request.class))).thenReturn(ListObjectsV2Response.builder()
                .contents(S3Object.builder().key("slides/7/5-v1/1.jpg").build()).isTruncated(false).build());
        when(s3Client.deleteObjects(any(DeleteObjectsRequest.class))).thenReturn(DeleteObjectsResponse.builder().build());

        assertThatCode(() -> storage.deleteAll("slides/7/")).doesNotThrowAnyException();
    }

    @Test
    void 같은_버킷_안에서_복사하고_원본이_없으면_false_그_밖_오류는_저장소_장애() { // 부분 연습 녹음 고정 (#350 지원 님)
        assertThat(storage.copy("practices/5/12.webm", "practices/5/12-a.webm")).isTrue();
        ArgumentCaptor<CopyObjectRequest> sent = ArgumentCaptor.forClass(CopyObjectRequest.class);
        verify(s3Client).copyObject(sent.capture());
        assertThat(sent.getValue().sourceBucket()).isEqualTo("bucket");
        assertThat(sent.getValue().sourceKey()).isEqualTo("practices/5/12.webm");
        assertThat(sent.getValue().destinationBucket()).isEqualTo("bucket");
        assertThat(sent.getValue().destinationKey()).isEqualTo("practices/5/12-a.webm");

        when(s3Client.copyObject(any(CopyObjectRequest.class))).thenThrow(NoSuchKeyException.builder().build());
        assertThat(storage.copy("practices/5/99.webm", "practices/5/99-a.webm")).isFalse();

        when(s3Client.copyObject(any(CopyObjectRequest.class))).thenThrow(s3Error("AccessDenied"));
        assertThatThrownBy(() -> storage.copy("practices/5/12.webm", "practices/5/12-b.webm"))
                .isInstanceOfSatisfying(BusinessException.class,
                        e -> assertThat(e.getErrorCode()).isEqualTo(ErrorCode.STORAGE_UNAVAILABLE));
    }

    @Test
    void 파일_하나_지우기도_실패를_알리고_예전_delete는_던지지_않음() {
        when(s3Client.deleteObject(any(DeleteObjectRequest.class))).thenThrow(s3Error("SlowDown"));

        assertThatThrownBy(() -> storage.deleteOrThrow("videos/3/12/original.mp4"))
                .isInstanceOf(StorageDeleteException.class)
                .hasMessage("DeleteObject:SlowDown");
        assertThatCode(() -> storage.delete("videos/3/12/original.mp4")).doesNotThrowAnyException();
    }

    @Test
    void 하위_폴더_이름을_쪽을_넘겨_가며_모음() { // 구분자 "/"로 받은 commonPrefixes (#290 지운 회차 영상 폴더 정리)
        when(s3Client.listObjectsV2(any(ListObjectsV2Request.class))).thenReturn(
                ListObjectsV2Response.builder().commonPrefixes(CommonPrefix.builder().prefix("videos/12/").build())
                        .isTruncated(true).nextContinuationToken("next").build(),
                ListObjectsV2Response.builder().commonPrefixes(CommonPrefix.builder().prefix("videos/engine-archive/").build())
                        .isTruncated(false).build());

        assertThat(storage.listFolders("videos/")).containsExactly("12", "engine-archive");
    }

    @Test
    void 폴더_안_가장_늦게_쓰인_시각() {
        Instant early = Instant.parse("2026-12-01T00:00:00Z");
        Instant late = Instant.parse("2026-12-02T00:00:00Z");
        when(s3Client.listObjectsV2(any(ListObjectsV2Request.class))).thenReturn(ListObjectsV2Response.builder()
                .contents(S3Object.builder().key("videos/12/5/original.mp4").lastModified(late).build(),
                        S3Object.builder().key("videos/12/5/timeline.json").lastModified(early).build())
                .isTruncated(false).build());

        assertThat(storage.latestModified("videos/12/")).contains(late);
    }

    @Test
    void 목록을_못_받으면_저장소_장애() {
        when(s3Client.listObjectsV2(any(ListObjectsV2Request.class))).thenThrow(s3Error("AccessDenied"));

        assertThatThrownBy(() -> storage.listFolders("videos/"))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.STORAGE_UNAVAILABLE);
    }

    private static S3Exception s3Error(String code) {
        return (S3Exception) S3Exception.builder().statusCode(403)
                .awsErrorDetails(AwsErrorDetails.builder().errorCode(code).build()).build();
    }
}
