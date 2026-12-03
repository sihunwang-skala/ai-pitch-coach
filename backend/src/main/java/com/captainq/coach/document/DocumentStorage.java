package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.storage.PresignedUpload;
import com.captainq.coach.global.storage.StorageDeleteException;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.regex.Pattern;

/**
 * 올린 문서(RFP·제안서·발표 자료) 원본을 저장하고 꺼내는 일만 담당.
 * 저장소는 영상·장표 그림과 같은 ObjectStorage — 배포는 S3, 로컬은 폴더(storage.local-dir).
 * 올리기는 영상과 같은 방식: 업로드 주소 발급(newUploadKey · createUploadUrl) → 브라우저가 S3에 직접 PUT → 완료 확인 (12/1 인서 님)
 * 백엔드를 거치지 않아서 배포 인그레스의 요청 크기 한도에 걸리지 않음.
 * 완료 때 확인한 내용은 브라우저가 쓸 수 없는 최종 키(verifiedKeyOf)에 서버가 저장하고, 업로드용 키는 지움 —
 * 업로드 주소가 살아 있는 동안 같은 주소로 다른 내용을 올려도 기록된 문서는 그대로 (#175 지원 님 P2).
 * 완료되지 않은 업로드(주소만 받고 그만둠, PUT 뒤 완료 실패)의 업로드용 키는 proposals/staging/ 아래에 두어 최종 문서와 별도로 정리할 수 있음
 *
 * 예전에는 서버 폴더(document.storage-dir)에 바로 썼는데, 배포 컨테이너는 일반 사용자로 돌아서 그 폴더(/app/uploads)에
 * 쓸 권한이 없어 문서 올리기가 늘 500(DOCUMENT_UPLOAD_FAILED)이었음.
 * 그 폴더는 이제 읽기·지우기만 — 로컬에서 예전에 올린 파일을 저장소에 없을 때 찾아 줌 (다시 올리면 저장소로 감)
 */
@Slf4j
@Component
public class DocumentStorage {

    // 저장소에 붙일 파일 종류 (확장자 → Content-Type). 모르는 확장자는 octet-stream
    private static final Map<String, String> CONTENT_TYPES = Map.of(
            ".pdf", "application/pdf",
            ".docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation");
    private static final String DEFAULT_CONTENT_TYPE = "application/octet-stream";

    // 올릴 수 있는 크기 — 종류마다 다름 (12/3 인서 님). 문구는 ErrorCode.TEXT_DOCUMENT_TOO_LARGE · SLIDES_TOO_LARGE,
    // 화면은 documentRows.ts의 MAX_DOCUMENT_MB와 같음. 바꾸면 셋을 같이 바꾸기.
    // RFP·제안서 80MiB: 엔진 글 뽑기(/api/extract, server.py extract_text)가 80 * 1024 * 1024 바이트를 넘으면 거절해서 그 값과 똑같이 둠.
    //   엔진 한도를 올리면 여기도 같이 올리기 (안 맞으면 엔진이 400 → 백엔드는 빈 글로 넣어서 숫자 대조·질문에 글이 빠짐)
    // 발표 자료 300MiB: 엔진은 임시 파일로 받아 크기 한도가 없음
    // 이만큼 크면 메모리에 통째로 올리지 않음: 읽을 때는 readToTempFile로 임시 파일에 받아 파일 그대로 씀
    public static final long MAX_TEXT_DOCUMENT_BYTES = 80L * 1024 * 1024;
    public static final long MAX_SLIDES_BYTES = 300L * 1024 * 1024;

    // 그 종류의 올릴 수 있는 크기
    public static long maxSizeBytes(DocumentType type) {
        return type == DocumentType.SLIDES ? MAX_SLIDES_BYTES : MAX_TEXT_DOCUMENT_BYTES;
    }

    // 너무 크면 그 종류에 맞는 문구로 던짐 (업로드 주소 받을 때 · 완료 확인 때 같이 씀)
    public static void requireSize(DocumentType type, long sizeBytes) {
        if (sizeBytes > maxSizeBytes(type)) {
            throw new BusinessException(type == DocumentType.SLIDES
                    ? ErrorCode.SLIDES_TOO_LARGE : ErrorCode.TEXT_DOCUMENT_TOO_LARGE);
        }
    }

    private static final String STAGING_PREFIX = "proposals/staging/";
    private static final String UUID_PATTERN = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";

    private final ObjectStorage objectStorage;
    private final Path legacyDir; // 예전 서버 폴더 (읽기·지우기만)

    public DocumentStorage(ObjectStorage objectStorage, @Value("${document.storage-dir}") String legacyDir) {
        this.objectStorage = objectStorage;
        this.legacyDir = Path.of(legacyDir).toAbsolutePath().normalize();
    }

    /**
     * 브라우저가 직접 올릴 새 키. 예 "proposals/staging/1/RFP/0f8c…-….pdf"
     * 버전 번호는 완료할 때 DB에서 정해져서, 키는 겹치지 않게 무작위로 정함 (두 탭이 같이 올려도 서로 덮어쓰지 않음)
     */
    public String newUploadKey(Long proposalId, DocumentType type, String fileName) {
        return keyPrefix(proposalId, type) + UUID.randomUUID() + extensionOf(fileName);
    }

    /**
     * 완료 요청에 온 키가 이 제안·종류·파일 이름으로 우리가 발급한 모양인지.
     * 아니면 남의 제안 파일이나 다른 경로를 문서로 등록할 수 있어서 거절함
     */
    public boolean isUploadKey(Long proposalId, DocumentType type, String fileName, String key) {
        String pattern = Pattern.quote(keyPrefix(proposalId, type)) + UUID_PATTERN
                + Pattern.quote(extensionOf(fileName));
        return key.matches(pattern);
    }

    /**
     * 업로드용 키 → 최종 키. 예 "proposals/staging/1/RFP/{uuid}.pdf" → "proposals/1/RFP/{uuid}/original.pdf"
     * 업로드 주소는 업로드용 키 하나에만 서명돼서 브라우저는 최종 키에 쓸 수 없음. 같은 업로드면 늘 같은 최종 키라
     * 완료를 다시 불러도 같은 문서로 알아봄
     */
    public String verifiedKeyOf(String uploadKey) {
        String extension = extensionOf(uploadKey);
        return "proposals/" + uploadKey.substring(STAGING_PREFIX.length(), uploadKey.length() - extension.length()) + "/original" + extension;
    }

    /**
     * 확인한 내용을 최종 키에 저장. 이미 있으면 덮어쓰지 않음(처음 한 번만) — 완료가 두 번 와도 처음 확인한 내용이 남음.
     * 못 쓰면 DOCUMENT_UPLOAD_FAILED
     */
    public boolean putVerified(String key, Path content) {
        try {
            return objectStorage.putIfAbsent(key, content, contentTypeOf(key));
        } catch (BusinessException e) { // STORAGE_UNAVAILABLE
            log.error("확인한 문서 저장 실패 key={}", key, e);
            throw new BusinessException(ErrorCode.DOCUMENT_UPLOAD_FAILED);
        }
    }

    // 업로드 주소 (presigned PUT). 파일 종류는 확장자로 정해서 서명 — 브라우저는 받은 헤더를 그대로 넣어 올림
    public PresignedUpload createUploadUrl(String key, long sizeBytes) {
        return objectStorage.createUploadUrl(key, contentTypeOf(key), sizeBytes);
    }

    // 저장소에 실제로 올라간 크기. 없으면 empty (아직 안 올라감)
    public Optional<Long> findSize(String key) {
        return objectStorage.findSize(key);
    }

    private static String keyPrefix(Long proposalId, DocumentType type) {
        return STAGING_PREFIX + proposalId + "/" + type + "/";
    }

    private String contentTypeOf(String key) {
        return CONTENT_TYPES.getOrDefault(extensionOf(key), DEFAULT_CONTENT_TYPE);
    }

    /**
     * 파일을 저장하고 Document.storageKey에 넣을 키를 돌려준다. 예 "proposals/1/SLIDES/v2.pdf"
     * (예전 방식: 백엔드가 파일을 받아 저장. 화면은 이제 업로드 주소로 바로 올리고, 이건 multipart API만 씀.
     * multipart는 application.yaml 한도로 50MB까지만 들어와서 getBytes로 메모리에 올려도 됨)
     * 같은 키로 다시 저장하면 덮어쓴다 (저장만 되고 DB 기록이 실패했던 파일이 남아 있어도 문제없음)
     */
    public String save(Long proposalId, DocumentType type, int version, MultipartFile file) {
        // 키에 들어가는 값은 전부 서버가 만든 것. 사용자가 보낸 파일 이름은 확장자만, 그것도 검사해서 씀
        String extension = extensionOf(file.getOriginalFilename());
        String storageKey = "proposals/" + proposalId + "/" + type + "/v" + version + extension;
        try {
            objectStorage.put(storageKey, file.getBytes(),
                    CONTENT_TYPES.getOrDefault(extension, DEFAULT_CONTENT_TYPE));
            log.info("문서 저장 proposalId={} type={} version={}", proposalId, type, version);
            return storageKey;
        } catch (IOException | BusinessException e) { // 올린 파일을 못 읽었거나 저장소에 못 씀 (STORAGE_UNAVAILABLE)
            log.error("문서 저장 실패 proposalId={} type={} version={}", proposalId, type, version, e);
            throw new BusinessException(ErrorCode.DOCUMENT_UPLOAD_FAILED);
        }
    }

    /**
     * 저장해 둔 파일을 임시 파일에 받아 돌려준다. 다 쓰면 close로 지움 (try-with-resources).
     * 문서는 300MB까지라 byte[]로 메모리에 올리지 않음 — 저장소에서 조금씩 받아 디스크에 씀.
     * 임시 파일 끝에는 원래 확장자를 붙임 (LibreOffice 등이 확장자로 형식을 알아보게).
     * 저장소에 없으면 예전 폴더에서 찾고, 거기도 없으면 DOCUMENT_NOT_FOUND. 저장소 장애·임시 파일을 못 만듦은 DOCUMENT_READ_FAILED
     */
    public DocumentTempFile readToTempFile(String storageKey) {
        Path temp = createTempFile(extensionOf(storageKey));
        try {
            copyTo(storageKey, temp);
            return new DocumentTempFile(temp);
        } catch (RuntimeException e) {
            DocumentTempFile.deleteQuietly(temp);
            throw e;
        }
    }

    private void copyTo(String storageKey, Path temp) {
        try {
            objectStorage.download(storageKey, temp);
        } catch (BusinessException e) {
            // 없음(STORAGE_OBJECT_NOT_FOUND)·폴더 밖을 가리키는 키(INVALID_INPUT, 로컬 저장소) → 예전 폴더에서 찾음
            if (e.getErrorCode() == ErrorCode.STORAGE_OBJECT_NOT_FOUND || e.getErrorCode() == ErrorCode.INVALID_INPUT) {
                copyLegacy(storageKey, temp);
                return;
            }
            log.error("문서 파일을 읽지 못함 key={}", storageKey, e);
            throw new BusinessException(ErrorCode.DOCUMENT_READ_FAILED);
        }
    }

    // 서버의 임시 폴더(java.io.tmpdir)에 빈 파일을 만듦. 파일 이름에 사용자 값은 넣지 않음 (확장자도 extensionOf로 검사한 것만)
    private static Path createTempFile(String extension) {
        try {
            return Files.createTempFile("document-", extension.isEmpty() ? ".tmp" : extension);
        } catch (IOException e) {
            log.error("문서 임시 파일을 만들지 못함", e);
            throw new BusinessException(ErrorCode.DOCUMENT_READ_FAILED);
        }
    }

    // 저장된 파일 지우기. 지우지 못해도 예외를 던지지 않는다 — 쓰레기 파일 하나 때문에 업로드가 실패로 보이면 안 됨
    public void delete(String storageKey) {
        try {
            objectStorage.delete(storageKey); // 못 지워도 던지지 않음 (ObjectStorage 규칙)
        } catch (BusinessException e) { // 로컬 저장소가 폴더 밖을 가리키는 키를 거절함
            log.warn("저장소 밖을 가리키는 키라 지우지 않음");
        }
        deleteLegacy(storageKey); // 예전 폴더에 남은 같은 파일도 (로컬에서 예전에 올린 것)
    }

    /**
     * delete와 같지만 못 지우면 StorageDeleteException (제안 삭제의 정리 작업이 다시 시도하려고).
     * 저장소 밖을 가리키는 키는 다시 해도 같아서 지운 것으로 봄
     */
    public void deleteOrThrow(String storageKey) {
        try {
            objectStorage.deleteOrThrow(storageKey);
        } catch (BusinessException e) { // 로컬 저장소가 폴더 밖을 가리키는 키를 거절함
            log.warn("저장소 밖을 가리키는 키라 지우지 않음");
        }
        try {
            deleteLegacyOrThrow(storageKey);
        } catch (IOException e) {
            throw new StorageDeleteException("LegacyDelete:" + e.getClass().getSimpleName());
        }
    }

    // 예전 폴더의 파일 읽기. 키가 폴더 밖을 가리키거나 파일이 없으면 404 ("../"로 서버의 다른 파일을 엔진으로 내보내지 않게)
    private void copyLegacy(String storageKey, Path target) {
        Path path = legacyDir.resolve(storageKey).normalize();
        if (!path.startsWith(legacyDir) || !Files.isRegularFile(path)) {
            throw new BusinessException(ErrorCode.DOCUMENT_NOT_FOUND);
        }
        try {
            Files.copy(path, target, StandardCopyOption.REPLACE_EXISTING);
        } catch (IOException e) {
            log.error("예전 폴더의 문서 파일을 읽지 못함", e);
            throw new BusinessException(ErrorCode.DOCUMENT_READ_FAILED);
        }
    }

    private void deleteLegacy(String storageKey) {
        try {
            deleteLegacyOrThrow(storageKey);
        } catch (IOException e) {
            log.warn("예전 폴더의 문서 파일을 지우지 못함", e);
        }
    }

    private void deleteLegacyOrThrow(String storageKey) throws IOException {
        Path target = legacyDir.resolve(storageKey).normalize();
        if (!target.startsWith(legacyDir)) { // 키가 예전 폴더 밖을 가리키면 건드리지 않음
            return;
        }
        Files.deleteIfExists(target);
    }

    // ".pdf"처럼 점 + 영문·숫자로만 된 확장자만 인정. 없거나 이상하면 빈 글자 (확장자 자리로 경로가 끼어드는 것 방지)
    private String extensionOf(String originalFilename) {
        if (originalFilename == null) {
            return "";
        }
        int dot = originalFilename.lastIndexOf('.');
        if (dot < 0) {
            return "";
        }
        String extension = originalFilename.substring(dot).toLowerCase();
        return extension.matches("\\.[a-z0-9]{1,10}") ? extension : "";
    }
}
