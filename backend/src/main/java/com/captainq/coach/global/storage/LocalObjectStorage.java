package com.captainq.coach.global.storage;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

import java.io.IOException;
import java.io.InputStream;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.NoSuchFileException;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.time.Duration;
import java.time.Instant;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.util.Base64;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.stream.Stream;

/**
 * 로컬 개발용 가짜 저장소 — S3 대신 내 컴퓨터 폴더(storage.local-dir)에 저장한다 (인프라: "로컬은 모킹").
 * 업로드·받기 주소는 우리 서버의 LocalStorageController를 가리켜서, 로컬에서도 "주소 받기 → PUT → 완료 → 다시 보기"가 끝까지 돈다.
 * 단, 엔진은 S3 주소만 받아서 로컬에서 분석까지는 안 된다 (분석은 배포에서 확인).
 */
@Slf4j
@Component
@ConditionalOnProperty(prefix = "storage.s3", name = "enabled", havingValue = "false", matchIfMissing = true)
public class LocalObjectStorage implements ObjectStorage {

    static final String LOCAL_URL = "/api/videos/local-storage?key=";

    private final StorageProperties properties;
    private final Path baseDir;
    private final byte[] signingKey = new byte[32];
    private final java.util.concurrent.Semaphore uploadSlots = new java.util.concurrent.Semaphore(2);

    public LocalObjectStorage(StorageProperties properties) {
        this.properties = properties;
        new SecureRandom().nextBytes(signingKey);
        this.baseDir = Path.of(properties.localDir()).toAbsolutePath().normalize();
    }

    @Override
    public PresignedUpload createUploadUrl(String key, String contentType, long sizeBytes) {
        return createUploadUrl(key, contentType, sizeBytes, properties.uploadUrlTtl());
    }

    @Override
    public PresignedUpload createUploadUrl(String key, String contentType, long sizeBytes, Duration ttl) {
        Instant expires = Instant.now().plus(ttl);
        return new PresignedUpload(localUrl("PUT", key, expires, sizeBytes), Map.of("Content-Type", contentType), expires);
    }

    @Override
    public String createDownloadUrl(String key) {
        return createDownloadUrl(key, properties.downloadUrlTtl());
    }

    @Override
    public String createDownloadUrl(String key, Duration ttl) {
        return localUrl("GET", key, Instant.now().plus(ttl), 0);
    }

    @Override
    public Optional<Long> findSize(String key) {
        Path file = resolve(key);
        try {
            return Optional.of(Files.size(file));
        } catch (NoSuchFileException e) {
            return Optional.empty();
        } catch (IOException e) {
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    @Override
    public boolean copy(String sourceKey, String targetKey) {
        Path source = resolve(sourceKey);
        Path target = resolve(targetKey);
        try {
            Files.createDirectories(target.getParent());
            Files.copy(source, target, StandardCopyOption.REPLACE_EXISTING);
            return true;
        } catch (NoSuchFileException e) {
            return false;
        } catch (IOException e) {
            log.error("로컬 복사 실패: sourceKey={} targetKey={}", sourceKey, targetKey, e);
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    @Override
    public void put(String key, byte[] content, String contentType) {
        Path file = resolve(key);
        try {
            Files.createDirectories(file.getParent());
            Files.write(file, content);
        } catch (IOException e) {
            log.error("로컬 저장 실패: key={}", key, e);
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    @Override
    public boolean putIfAbsent(String key, Path source, String contentType) {
        Path target = resolve(key);
        try {
            Files.createDirectories(target.getParent());
            Path temp = Files.createTempFile(target.getParent(), ".upload-", ".tmp");
            try {
                Files.copy(source, temp, StandardCopyOption.REPLACE_EXISTING);
                // Publish the complete bytes atomically without replacing an existing file.
                Files.createLink(target, temp);
                return true;
            } catch (FileAlreadyExistsException e) {
                return false;
            } finally {
                Files.deleteIfExists(temp);
            }
        } catch (IOException e) {
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    @Override
    public byte[] get(String key) {
        try {
            return Files.readAllBytes(resolve(key));
        } catch (NoSuchFileException e) {
            throw new BusinessException(ErrorCode.STORAGE_OBJECT_NOT_FOUND);
        } catch (IOException e) {
            log.error("로컬 읽기 실패: key={}", key, e);
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    @Override
    public void download(String key, Path target, long maxBytes) {
        try (var source = Files.newInputStream(resolve(key))) {
            ObjectStorage.copyLimited(source, target, maxBytes);
        } catch (NoSuchFileException e) {
            throw new BusinessException(ErrorCode.STORAGE_OBJECT_NOT_FOUND);
        } catch (IOException e) {
            log.error("로컬 읽기 실패: key={}", key, e);
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    @Override
    public void delete(String key) {
        try {
            Files.deleteIfExists(resolve(key));
        } catch (IOException e) {
            log.warn("로컬 파일을 지우지 못함: key={}", key, e);
        }
    }

    @Override
    public void deleteOrThrow(String key) {
        try {
            Files.deleteIfExists(resolve(key));
        } catch (IOException e) {
            throw new StorageDeleteException("LocalDelete:" + e.getClass().getSimpleName());
        }
    }

    // 폴더째 지움 (안의 파일 → 하위 폴더 → 그 폴더 순서). 없으면 할 일 없음
    @Override
    public void deleteAll(String prefix) {
        if (!ObjectStorage.isFolderPrefix(prefix)) {
            throw new StorageDeleteException("BAD_PREFIX");
        }
        Path folder;
        try {
            folder = resolve(prefix);
        } catch (BusinessException e) { // 저장 폴더 밖을 가리킴
            throw new StorageDeleteException("BAD_PREFIX");
        }
        if (folder.equals(baseDir) || !Files.isDirectory(folder)) {
            return;
        }
        try (Stream<Path> paths = Files.walk(folder)) {
            for (Path path : paths.sorted(Comparator.reverseOrder()).toList()) { // 깊은 것부터 지워야 폴더가 비어 있음
                Files.deleteIfExists(path);
            }
        } catch (IOException e) {
            throw new StorageDeleteException("LocalDeleteAll:" + e.getClass().getSimpleName());
        }
    }

    @Override
    public List<String> listFolders(String prefix) {
        Path folder = existingFolder(prefix);
        if (folder == null) {
            return List.of();
        }
        try (Stream<Path> children = Files.list(folder)) {
            return children.filter(Files::isDirectory).map(path -> path.getFileName().toString()).sorted().toList();
        } catch (IOException e) {
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    @Override
    public Optional<Instant> latestModified(String prefix) {
        Path folder = existingFolder(prefix);
        if (folder == null) {
            return Optional.empty();
        }
        try (Stream<Path> paths = Files.walk(folder)) {
            Instant latest = null;
            for (Path path : paths.filter(Files::isRegularFile).toList()) {
                Instant modified = Files.getLastModifiedTime(path).toInstant();
                if (latest == null || modified.isAfter(latest)) {
                    latest = modified;
                }
            }
            return Optional.ofNullable(latest);
        } catch (IOException e) {
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    // 접두어가 가리키는 폴더. 없으면 null, 접두어가 잘못됐으면 INVALID_INPUT
    private Path existingFolder(String prefix) {
        if (!ObjectStorage.isFolderPrefix(prefix)) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        Path folder = resolve(prefix);
        return Files.isDirectory(folder) ? folder : null;
    }

    // LocalStorageController가 브라우저의 PUT 본문을 그대로 저장할 때 씀
    void write(String key, InputStream body, long size) throws IOException {
        if (!uploadSlots.tryAcquire()) throw new BusinessException(ErrorCode.MULTIPART_UPLOAD_BUSY);
        try {
            Path file = resolve(key);
            Files.createDirectories(file.getParent());
            Path temp = Files.createTempFile(file.getParent(), ".upload-", ".tmp");
            try {
                try {
                    ObjectStorage.copyLimited(body, temp, size);
                } catch (java.io.EOFException exceeded) {
                    throw new BusinessException(ErrorCode.UPLOAD_SIZE_MISMATCH);
                }
                if (Files.size(temp) != size) throw new BusinessException(ErrorCode.INVALID_INPUT);
                Files.move(temp, file, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            } finally {
                Files.deleteIfExists(temp);
            }
        } finally {
            uploadSlots.release();
        }
    }

    // 키 → 실제 파일 위치. "../"로 저장 폴더 밖을 가리키는 키는 거절
    Path resolve(String key) {
        Path file = baseDir.resolve(key).normalize();
        if (!file.startsWith(baseDir)) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        return file;
    }

    private String localUrl(String method, String key, Instant expires, long size) {
        long until = expires.getEpochSecond();
        return LOCAL_URL + URLEncoder.encode(key, StandardCharsets.UTF_8)
                + "&expires=" + until + "&size=" + size + "&signature=" + signature(method, key, until, size);
    }

    boolean accepts(String method, String key, long expires, long size, String supplied) {
        return size >= 0 && expires > Instant.now().getEpochSecond() && MessageDigest.isEqual(
                signature(method, key, expires, size).getBytes(StandardCharsets.US_ASCII),
                supplied.getBytes(StandardCharsets.US_ASCII));
    }

    private String signature(String method, String key, long expires, long size) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(signingKey, "HmacSHA256"));
            String payload = method + "\n" + expires + "\n" + size + "\n" + key;
            return Base64.getUrlEncoder().withoutPadding().encodeToString(mac.doFinal(payload.getBytes(StandardCharsets.UTF_8)));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }
}
