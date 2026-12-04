package com.captainq.coach.global.storage;

import io.swagger.v3.oas.annotations.Hidden;
import jakarta.servlet.http.HttpServletRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.MediaType;
import org.springframework.http.MediaTypeFactory;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

/**
 * 로컬 개발 전용 — S3 대신 브라우저의 PUT(업로드)과 GET(다시 보기)을 받는다.
 * LocalObjectStorage가 발급한 주소가 여기를 가리킨다. 배포(storage.s3.enabled=true)에서는 아예 만들어지지 않는다.
 */
@Hidden // Swagger에 안 보이게 (실제 API가 아님)
@RestController
@RequestMapping("/api/videos/local-storage")
@ConditionalOnProperty(prefix = "storage.s3", name = "enabled", havingValue = "false", matchIfMissing = true)
@RequiredArgsConstructor
public class LocalStorageController {

    private final LocalObjectStorage localObjectStorage;

    // S3 PUT 흉내: 본문 = 파일 그대로
    @PutMapping
    public ResponseEntity<Void> upload(@RequestParam String key, @RequestParam long expires,
                                       @RequestParam long size, @RequestParam String signature, HttpServletRequest request) throws IOException {
        if (!localObjectStorage.accepts("PUT", key, expires, size, signature)) return ResponseEntity.status(403).build();
        Path path = Path.of(key).normalize();
        Path name = path.getFileName();
        if (path.isAbsolute() || (path.startsWith("videos") && name != null && name.toString().startsWith("confirmed."))) {
            return ResponseEntity.status(403).build();
        }
        if (request.getContentLengthLong() >= 0 && request.getContentLengthLong() != size) return ResponseEntity.badRequest().build();
        localObjectStorage.write(key, request.getInputStream(), size);
        return ResponseEntity.ok().build();
    }

    // S3 GET 흉내: 영상은 Resource로 돌려주면 Spring이 구간 요청(Range)도 처리해서 <video>에서 앞뒤로 넘기기가 됨
    @GetMapping
    public ResponseEntity<Resource> download(@RequestParam String key, @RequestParam long expires,
                                             @RequestParam long size, @RequestParam String signature) {
        if (!localObjectStorage.accepts("GET", key, expires, size, signature)) return ResponseEntity.status(403).build();
        Path file = localObjectStorage.resolve(key);
        if (!Files.exists(file)) {
            return ResponseEntity.notFound().build();
        }
        Resource resource = new FileSystemResource(file);
        MediaType mediaType = MediaTypeFactory.getMediaType(resource).orElse(MediaType.APPLICATION_OCTET_STREAM);
        var response = ResponseEntity.ok().header("X-Content-Type-Options", "nosniff")
                .header("Content-Security-Policy", "sandbox; default-src 'none'");
        if (!java.util.Set.of("video/mp4", "video/webm", "audio/webm", "image/jpeg", "image/png").contains(mediaType.toString())) {
            response.header("Content-Disposition", "attachment");
            mediaType = MediaType.APPLICATION_OCTET_STREAM;
        }
        return response.contentType(mediaType).body(resource);
    }
}
