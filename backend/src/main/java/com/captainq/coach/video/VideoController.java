package com.captainq.coach.video;

import com.captainq.coach.video.dto.VideoCompleteResponse;
import com.captainq.coach.video.dto.VideoUploadRequest;
import com.captainq.coach.video.dto.VideoUploadResponse;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.net.URI;

// 배포 인그레스가 /api/videos/** 를 Spring으로 보냄 (인프라)
@Tag(name = "영상")
@RestController
@RequestMapping("/api/videos")
@RequiredArgsConstructor
public class VideoController {

    private final VideoService videoService;

    @Operation(summary = "업로드 주소 받기 (브라우저가 이 주소로 S3에 직접 PUT)")
    @PostMapping("/uploads")
    public ResponseEntity<VideoUploadResponse> requestUpload(@Valid @RequestBody VideoUploadRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(videoService.requestUpload(request));
    }

    @Operation(summary = "업로드 완료 (서버가 저장소에서 실제 크기 확인)")
    @PostMapping("/{videoId}/complete")
    public VideoCompleteResponse completeUpload(@PathVariable Long videoId) {
        return videoService.completeUpload(videoId);
    }

    // <video src>에 이 주소를 그대로 넣으면 브라우저가 임시 주소로 따라감. 임시 주소는 만료되니 302 응답을 캐시하지 않게
    @Operation(summary = "다시 보기 (임시 주소로 302)")
    @GetMapping("/{videoId}/download")
    public ResponseEntity<Void> download(@PathVariable Long videoId) {
        return ResponseEntity.status(HttpStatus.FOUND)
                .location(URI.create(videoService.getDownloadUrl(videoId)))
                .cacheControl(CacheControl.noStore())
                .build();
    }
}
