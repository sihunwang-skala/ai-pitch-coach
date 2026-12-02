package com.captainq.coach.global.storage;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Map;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/internal/engine-archive/{id}/{name}")
class EngineArchiveController {
    private final ObjectStorage storage;
    private final String token;

    EngineArchiveController(ObjectStorage storage, @Value("${ENGINE_ARCHIVE_TOKEN:}") String token) {
        this.storage = storage;
        this.token = token;
    }

    private String key(String supplied, String id, String name) {
        if (token.isBlank() || supplied == null || !MessageDigest.isEqual(
                token.getBytes(StandardCharsets.UTF_8), supplied.getBytes(StandardCharsets.UTF_8))) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        }
        if (!id.matches("[0-9]{8}-[0-9]{6}-[a-f0-9]{4}")) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        }
        if (name.matches("media\\.(mp4|mov|webm|mkv|m4v|wav|mp3|m4a)")) {
            return "videos/engine-archive/" + id + "/" + name;
        }
        if (name.matches("answer_[a-f0-9]{32}\\.webm")) {
            return "videos/engine-archive/qa/" + id + "/" + name;
        }
        throw new ResponseStatusException(HttpStatus.NOT_FOUND);
    }

    @GetMapping
    ResponseEntity<?> read(@RequestHeader(value="X-Archive-Token", required=false) String token,
                           @PathVariable String id, @PathVariable String name) {
        return ResponseEntity.ok().cacheControl(CacheControl.noStore())
                .body(Map.of("url", storage.createDownloadUrl(key(token, id, name))));
    }

    @PostMapping
    ResponseEntity<?> write(@RequestHeader(value="X-Archive-Token", required=false) String token,
                            @PathVariable String id, @PathVariable String name, @RequestParam long size) {
        String key = key(token, id, name);
        long limit = name.startsWith("answer_") ? 60L << 20 : 2L << 30;
        if (size <= 0 || size > limit) throw new ResponseStatusException(HttpStatus.PAYLOAD_TOO_LARGE);
        return ResponseEntity.ok().cacheControl(CacheControl.noStore())
                .body(storage.createUploadUrl(key, "application/octet-stream", size));
    }

    @DeleteMapping
    void delete(@RequestHeader(value="X-Archive-Token", required=false) String token,
                @PathVariable String id, @PathVariable String name) {
        String key = key(token, id, name);
        storage.delete(key);
        if (storage.findSize(key).isPresent()) throw new ResponseStatusException(HttpStatus.BAD_GATEWAY);
    }
}
