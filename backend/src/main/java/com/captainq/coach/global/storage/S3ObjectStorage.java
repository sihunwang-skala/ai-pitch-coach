package com.captainq.coach.global.storage;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import jakarta.annotation.PreDestroy;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;
import software.amazon.awssdk.core.checksums.RequestChecksumCalculation;
import software.amazon.awssdk.core.ResponseInputStream;
import software.amazon.awssdk.core.checksums.ResponseChecksumValidation;
import software.amazon.awssdk.core.exception.SdkException;
import software.amazon.awssdk.core.sync.RequestBody;
import software.amazon.awssdk.regions.Region;
import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.model.CopyObjectRequest;
import software.amazon.awssdk.services.s3.model.Delete;
import software.amazon.awssdk.services.s3.model.DeleteObjectRequest;
import software.amazon.awssdk.services.s3.model.DeleteObjectsRequest;
import software.amazon.awssdk.services.s3.model.DeleteObjectsResponse;
import software.amazon.awssdk.services.s3.model.GetObjectRequest;
import software.amazon.awssdk.services.s3.model.GetObjectResponse;
import software.amazon.awssdk.services.s3.model.HeadObjectRequest;
import software.amazon.awssdk.services.s3.model.ListObjectsV2Request;
import software.amazon.awssdk.services.s3.model.ListObjectsV2Response;
import software.amazon.awssdk.services.s3.model.ObjectIdentifier;
import software.amazon.awssdk.services.s3.model.NoSuchKeyException;
import software.amazon.awssdk.services.s3.model.PutObjectRequest;
import software.amazon.awssdk.services.s3.model.S3Exception;
import software.amazon.awssdk.services.s3.model.S3Object;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;
import software.amazon.awssdk.services.s3.presigner.model.GetObjectPresignRequest;
import software.amazon.awssdk.services.s3.presigner.model.PresignedPutObjectRequest;
import software.amazon.awssdk.services.s3.presigner.model.PutObjectPresignRequest;

import java.io.IOException;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * 배포용 저장소 — 진짜 S3. storage.s3.enabled=true일 때만 만들어진다.
 * 자격 증명은 코드에 없다: AWS SDK 기본 방식이 배포 Pod에 붙은 IAM 역할(s3-access)을 알아서 찾는다 (인프라 요청).
 * 그래서 로컬에서는 이 클래스가 동작하지 않고, 실제 확인은 배포 백엔드에서 한다.
 */
@Slf4j
@Component
@ConditionalOnProperty(prefix = "storage.s3", name = "enabled", havingValue = "true")
public class S3ObjectStorage implements ObjectStorage {

    private final StorageProperties properties;
    private final String bucket;
    private final S3Client s3Client;
    private final S3Presigner presigner;

    @Autowired
    public S3ObjectStorage(StorageProperties properties) {
        // SDK 2.30부터 올리기에 체크섬을 기본으로 붙여서, 서명에 체크섬이 들어가면 브라우저 PUT이 거절될 수 있음 → 필요할 때만
        this(properties,
                S3Client.builder()
                        .region(Region.of(properties.s3().region()))
                        .requestChecksumCalculation(RequestChecksumCalculation.WHEN_REQUIRED)
                        .responseChecksumValidation(ResponseChecksumValidation.WHEN_REQUIRED)
                        .build(),
                S3Presigner.builder().region(Region.of(properties.s3().region())).build());
    }

    // 시험에서 가짜 S3 클라이언트를 넣으려고 (진짜 S3에 요청하지 않음)
    S3ObjectStorage(StorageProperties properties, S3Client s3Client, S3Presigner presigner) {
        this.properties = properties;
        this.bucket = properties.s3().bucket();
        this.s3Client = s3Client;
        this.presigner = presigner;
    }

    @Override
    public PresignedUpload createUploadUrl(String key, String contentType, long sizeBytes) {
        return createUploadUrl(key, contentType, sizeBytes, properties.uploadUrlTtl());
    }

    @Override
    public PresignedUpload createUploadUrl(String key, String contentType, long sizeBytes, Duration ttl) {
        // 크기와 형식을 서명에 넣어서, 말한 것과 다른 파일은 S3가 거절하게 함
        PutObjectRequest putRequest = PutObjectRequest.builder()
                .bucket(bucket).key(key).contentType(contentType).contentLength(sizeBytes).build();
        try {
            PresignedPutObjectRequest presigned = presigner.presignPutObject(PutObjectPresignRequest.builder()
                    .signatureDuration(ttl)
                    .putObjectRequest(putRequest)
                    .build());
            return new PresignedUpload(presigned.url().toString(), headersForBrowser(presigned.signedHeaders()),
                    presigned.expiration());
        } catch (SdkException e) {
            log.error("업로드 주소 발급 실패: key={}", key, e); // 키만 찍음, 주소는 찍지 않음
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    // 서명에 들어간 헤더 중 브라우저가 직접 넣어야 하는 것만 (host·content-length는 브라우저가 알아서 넣고, 직접 넣으면 막힘)
    private Map<String, String> headersForBrowser(Map<String, List<String>> signedHeaders) {
        Map<String, String> headers = new HashMap<>();
        signedHeaders.forEach((name, values) -> {
            if (!name.equalsIgnoreCase("host") && !name.equalsIgnoreCase("content-length") && !values.isEmpty()) {
                headers.put(name, values.getFirst());
            }
        });
        return headers;
    }

    @Override
    public String createDownloadUrl(String key) {
        return createDownloadUrl(key, properties.downloadUrlTtl());
    }

    @Override
    public String createDownloadUrl(String key, Duration ttl) {
        try {
            return presigner.presignGetObject(GetObjectPresignRequest.builder()
                            .signatureDuration(ttl)
                            .getObjectRequest(GetObjectRequest.builder().bucket(bucket).key(key).build())
                            .build())
                    .url().toString();
        } catch (SdkException e) {
            log.error("받기 주소 발급 실패: key={}", key, e);
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    @Override
    public Optional<Long> findSize(String key) {
        try {
            return Optional.of(s3Client.headObject(HeadObjectRequest.builder().bucket(bucket).key(key).build())
                    .contentLength());
        } catch (NoSuchKeyException e) {
            return Optional.empty();
        } catch (S3Exception e) {
            if (e.statusCode() == 404) { // HeadObject는 본문이 없어서 NoSuchKey 대신 404로 오기도 함
                return Optional.empty();
            }
            log.error("파일 확인 실패: key={}", key, e);
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        } catch (SdkException e) {
            log.error("파일 확인 실패: key={}", key, e);
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    @Override
    public boolean copy(String sourceKey, String targetKey) {
        try {
            s3Client.copyObject(CopyObjectRequest.builder()
                    .sourceBucket(bucket).sourceKey(sourceKey)
                    .destinationBucket(bucket).destinationKey(targetKey)
                    .build());
            return true;
        } catch (NoSuchKeyException e) {
            return false;
        } catch (S3Exception e) {
            if (e.statusCode() == 404) {
                return false;
            }
            log.error("파일 복사 실패: sourceKey={} targetKey={}", sourceKey, targetKey, e);
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        } catch (SdkException e) {
            log.error("파일 복사 실패: sourceKey={} targetKey={}", sourceKey, targetKey, e);
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    @Override
    public void put(String key, byte[] content, String contentType) {
        try {
            s3Client.putObject(PutObjectRequest.builder().bucket(bucket).key(key).contentType(contentType).build(),
                    RequestBody.fromBytes(content));
        } catch (SdkException e) {
            log.error("파일 저장 실패: key={}", key, e);
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    // 파일에서 바로 읽어 보냄 (RequestBody.fromFile) — 300MB 문서를 메모리에 올리지 않게. If-None-Match:* 로 이미 있으면 412
    @Override
    public boolean putIfAbsent(String key, Path source, String contentType) {
        PutObjectRequest request = PutObjectRequest.builder().bucket(bucket).key(key)
                .contentType(contentType).ifNoneMatch("*").build();
        try {
            s3Client.putObject(request, RequestBody.fromFile(source));
            return true;
        } catch (S3Exception e) {
            if (e.statusCode() == 412) {
                return false;
            }
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        } catch (SdkException e) {
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    @Override
    public byte[] get(String key) {
        try {
            return s3Client.getObjectAsBytes(GetObjectRequest.builder().bucket(bucket).key(key).build()).asByteArray();
        } catch (NoSuchKeyException e) {
            throw new BusinessException(ErrorCode.STORAGE_OBJECT_NOT_FOUND);
        } catch (SdkException e) {
            log.error("파일 읽기 실패: key={}", key, e);
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    // 받은 내용을 조금씩 파일에 씀 — getObjectAsBytes처럼 통째로 메모리에 올리지 않음
    @Override
    public void download(String key, Path target, long maxBytes) {
        try (ResponseInputStream<GetObjectResponse> body =
                     s3Client.getObject(GetObjectRequest.builder().bucket(bucket).key(key).build())) {
            Long length = body.response().contentLength();
            if (length != null && length > maxBytes) {
                body.abort();
                throw new IOException("Document exceeds download limit");
            }
            ObjectStorage.copyLimited(body, target, maxBytes);
        } catch (NoSuchKeyException e) {
            throw new BusinessException(ErrorCode.STORAGE_OBJECT_NOT_FOUND);
        } catch (SdkException | IOException e) {
            log.error("파일 받기 실패: key={}", key, e);
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    @Override
    public void delete(String key) {
        try {
            deleteOrThrow(key);
        } catch (StorageDeleteException e) {
            log.warn("파일을 지우지 못함: key={} reason={}", key, e.getReason());
        }
    }

    @Override
    public void deleteOrThrow(String key) {
        try {
            s3Client.deleteObject(DeleteObjectRequest.builder().bucket(bucket).key(key).build()); // 없는 키도 성공
        } catch (SdkException e) {
            throw StorageDeleteException.of("DeleteObject", e);
        }
    }

    // 목록을 1,000개씩 받아 한 번에 지움 (DeleteObjects 한도도 1,000개). 목록을 받는 동안 지워도 다음 쪽은 이어 받는 표(continuationToken)로 받음
    // 일부를 못 지워도(S3 응답의 errors) 나머지 쪽은 끝까지 지우고 마지막에 실패를 알림
    @Override
    public void deleteAll(String prefix) {
        if (!ObjectStorage.isFolderPrefix(prefix)) {
            throw new StorageDeleteException("BAD_PREFIX");
        }
        int deleted = 0;
        int failed = 0;
        String failedCode = null;
        String token = null;
        do {
            ListObjectsV2Response page;
            try {
                page = s3Client.listObjectsV2(ListObjectsV2Request.builder()
                        .bucket(bucket).prefix(prefix).continuationToken(token).build());
            } catch (SdkException e) {
                throw StorageDeleteException.of("ListObjectsV2", e);
            }
            List<ObjectIdentifier> keys = new ArrayList<>();
            page.contents().forEach(object -> keys.add(ObjectIdentifier.builder().key(object.key()).build()));
            if (!keys.isEmpty()) {
                DeleteObjectsResponse response;
                try {
                    response = s3Client.deleteObjects(DeleteObjectsRequest.builder().bucket(bucket)
                            .delete(Delete.builder().objects(keys).quiet(true).build()).build());
                } catch (SdkException e) {
                    throw StorageDeleteException.of("DeleteObjects", e);
                }
                deleted += keys.size() - response.errors().size();
                if (!response.errors().isEmpty()) {
                    failed += response.errors().size();
                    failedCode = response.errors().getFirst().code();
                }
            }
            token = Boolean.TRUE.equals(page.isTruncated()) ? page.nextContinuationToken() : null;
        } while (token != null);
        if (failed > 0) {
            log.warn("폴더 안 파일 일부를 지우지 못함: prefix={} deleted={} failed={} code={}", prefix, deleted, failed, failedCode);
            throw new StorageDeleteException("DeleteObjects:partial:" + failedCode);
        }
        log.info("폴더 안 파일 지움: prefix={} count={}", prefix, deleted);
    }

    // 구분자 "/"로 목록을 받으면 하위 폴더가 commonPrefixes로 옴 (파일 내용·크기는 안 받음)
    @Override
    public List<String> listFolders(String prefix) {
        requireFolderPrefix(prefix);
        List<String> folders = new ArrayList<>();
        String token = null;
        do {
            ListObjectsV2Response page = list(ListObjectsV2Request.builder()
                    .bucket(bucket).prefix(prefix).delimiter("/").continuationToken(token).build(), prefix);
            page.commonPrefixes().forEach(common -> {
                String name = common.prefix().substring(prefix.length());
                folders.add(name.substring(0, name.length() - 1)); // 끝의 "/" 뺌
            });
            token = Boolean.TRUE.equals(page.isTruncated()) ? page.nextContinuationToken() : null;
        } while (token != null);
        return folders;
    }

    @Override
    public Optional<Instant> latestModified(String prefix) {
        requireFolderPrefix(prefix);
        Instant latest = null;
        String token = null;
        do {
            ListObjectsV2Response page = list(ListObjectsV2Request.builder()
                    .bucket(bucket).prefix(prefix).continuationToken(token).build(), prefix);
            for (S3Object object : page.contents()) {
                if (latest == null || object.lastModified().isAfter(latest)) {
                    latest = object.lastModified();
                }
            }
            token = Boolean.TRUE.equals(page.isTruncated()) ? page.nextContinuationToken() : null;
        } while (token != null);
        return Optional.ofNullable(latest);
    }

    private ListObjectsV2Response list(ListObjectsV2Request request, String prefix) {
        try {
            return s3Client.listObjectsV2(request);
        } catch (SdkException e) {
            log.error("파일 목록 받기 실패: prefix={}", prefix, e);
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    private static void requireFolderPrefix(String prefix) {
        if (!ObjectStorage.isFolderPrefix(prefix)) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
    }

    @PreDestroy
    void close() {
        presigner.close();
        s3Client.close();
    }
}
