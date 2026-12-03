package com.captainq.coach.global.storage;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import io.swagger.v3.oas.annotations.Hidden;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Map;
import java.util.regex.Pattern;

/**
 * 엔진 데모 화면의 영상·Q&A 답 녹음을 S3에 보관할 때 엔진이 부르는 내부 주소 (#198). 엔진은 S3 열쇠가 없어서
 * 백엔드가 그 파일 하나만 올리고·받는 presigned 주소를 만들어 줌. 화면은 안 부름 (인그레스가 /internal을 밖에 안 엶).
 * 로그인 필터 밖이라 토큰 하나로만 막음 → 토큰 확인 → 이름을 정해진 두 칸(videos/engine-archive/…, …/qa/…)으로 좁힘 → 크기 한도.
 * 받은 주소는 로그에 남기지 않음 (보안 가이드: presigned URL)
 */
@Slf4j
@Hidden
@RestController
@RequestMapping("/internal/engine-archive/{id}/{name}")
@RequiredArgsConstructor
class EngineArchiveController {

    private static final Pattern ID = Pattern.compile("[0-9]{8}-[0-9]{6}-[a-f0-9]{4}");
    private static final Pattern MEDIA = Pattern.compile("media\\.(mp4|mov|webm|mkv|m4v|wav|mp3|m4a)");
    private static final Pattern ANSWER = Pattern.compile("answer_[a-f0-9]{32}\\.webm");
    static final long MAX_MEDIA_BYTES = 2L << 30;   // 데모 영상 2GB
    static final long MAX_ANSWER_BYTES = 60L << 20; // Q&A 답 녹음 하나 60MB

    private final ObjectStorage storage;
    private final EngineArchiveProperties properties;

    @GetMapping
    ResponseEntity<Map<String, String>> read(@RequestHeader(value = EngineArchiveProperties.TOKEN_HEADER, required = false) String token,
                                             @PathVariable String id, @PathVariable String name) {
        return ResponseEntity.ok().cacheControl(CacheControl.noStore())
                .body(Map.of("url", storage.createDownloadUrl(key(token, id, name))));
    }

    @PostMapping
    ResponseEntity<PresignedUpload> write(@RequestHeader(value = EngineArchiveProperties.TOKEN_HEADER, required = false) String token,
                                          @PathVariable String id, @PathVariable String name, @RequestParam long size) {
        String key = key(token, id, name);
        long limit = ANSWER.matcher(name).matches() ? MAX_ANSWER_BYTES : MAX_MEDIA_BYTES;
        if (size <= 0 || size > limit) {
            throw new BusinessException(ErrorCode.ENGINE_ARCHIVE_TOO_LARGE);
        }
        // 크기를 서명에 넣어서 S3가 다른 크기의 파일을 거절함
        return ResponseEntity.ok().cacheControl(CacheControl.noStore())
                .body(storage.createUploadUrl(key, "application/octet-stream", size));
    }

    // 지웠는데 남아 있으면 502 → 엔진이 보관 기간 정리를 다음에 다시 함
    @DeleteMapping
    void delete(@RequestHeader(value = EngineArchiveProperties.TOKEN_HEADER, required = false) String token,
                @PathVariable String id, @PathVariable String name) {
        String key = key(token, id, name);
        try {
            storage.deleteOrThrow(key);
        } catch (StorageDeleteException e) {
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
        if (storage.findSize(key).isPresent()) {
            throw new BusinessException(ErrorCode.STORAGE_UNAVAILABLE);
        }
    }

    // 토큰이 맞고 이름이 정해진 모양일 때만 저장소 키. 토큰이 비어 있으면(설정 안 함) 다 막음
    private String key(String supplied, String id, String name) {
        String expected = properties.token();
        boolean configured = expected != null && !expected.isBlank();
        if (!configured || supplied == null || !MessageDigest.isEqual(
                expected.getBytes(StandardCharsets.UTF_8), supplied.getBytes(StandardCharsets.UTF_8))) {
            // 엔진은 403도 잠깐 실패로만 봐서, 엔진·백엔드의 ENGINE_ARCHIVE_TOKEN이 어긋나면 여기 로그로만 알 수 있음 (토큰 값은 안 찍음)
            log.warn("엔진 보관함 토큰이 맞지 않아 막음: backendTokenSet={} tokenSent={}", configured, supplied != null);
            throw new BusinessException(ErrorCode.ENGINE_ARCHIVE_FORBIDDEN);
        }
        if (!ID.matcher(id).matches()) {
            throw new BusinessException(ErrorCode.NOT_FOUND);
        }
        if (MEDIA.matcher(name).matches()) {
            return "videos/engine-archive/" + id + "/" + name;
        }
        if (ANSWER.matcher(name).matches()) {
            return "videos/engine-archive/qa/" + id + "/" + name;
        }
        throw new BusinessException(ErrorCode.NOT_FOUND);
    }
}
