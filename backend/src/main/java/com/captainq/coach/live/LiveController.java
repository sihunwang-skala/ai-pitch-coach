package com.captainq.coach.live;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.live.dto.LiveChunkResponse;
import com.captainq.coach.live.dto.LiveEndRequest;
import com.captainq.coach.live.dto.LiveSessionResponse;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.io.IOException;

// 녹화 중 실시간 받아쓰기 → Q&A (12/1 시훈 님). 제안 아래에 둠: 배포 인그레스가 /api/proposals/** 를 Spring으로 보냄
@Tag(name = "실시간 받아쓰기")
@RestController
@RequestMapping("/api/proposals/{proposalId}/live")
@RequiredArgsConstructor
public class LiveController {

    private final LiveQaRelay liveQaRelay;

    public record OpenRequest(@jakarta.validation.constraints.NotNull java.util.UUID requestId, boolean externalAiConsent) {}

    @Operation(summary = "녹화 시작 — 받아쓰기 세션 열기 (liveId를 분석 올릴 때 timeline.live_caption.live_id에)")
    @PostMapping
    public ResponseEntity<LiveSessionResponse> open(@PathVariable Long proposalId, @Valid @RequestBody OpenRequest request) {
        ExternalAiConsent.require(request.externalAiConsent());
        return ResponseEntity.status(HttpStatus.CREATED).body(liveQaRelay.open(proposalId, request.requestId()));
    }

    // 본문 = 16kHz 모노 PCM16 그대로 (0.2~34초). 조각은 하나씩 차례로 보내야 겹친 곳을 바르게 이어 붙임
    // 응답 = 이 조각에서 받아 적은 단어 (화면 실시간 지표의 채움말에 씀)
    @Operation(summary = "녹화 중 음성 조각 하나 (offset = 녹화 시작부터 초) — 받아 적은 단어를 돌려줌")
    @PostMapping(value = "/{liveId}/chunks", consumes = MediaType.APPLICATION_OCTET_STREAM_VALUE)
    public ResponseEntity<LiveChunkResponse> chunk(@PathVariable Long proposalId, @PathVariable String liveId,
                                                   @RequestParam double offset, HttpServletRequest request) throws IOException {
        if (request.getContentLengthLong() > LiveQaRelay.MAX_BYTES) {
            throw new BusinessException(ErrorCode.LIVE_AUDIO_TOO_LARGE);
        }
        byte[] pcm = request.getInputStream().readNBytes(LiveQaRelay.MAX_BYTES + 1);
        if (pcm.length > LiveQaRelay.MAX_BYTES) {
            throw new BusinessException(ErrorCode.LIVE_AUDIO_TOO_LARGE);
        }
        return ResponseEntity.ok(liveQaRelay.receiveChunk(proposalId, liveId, offset, pcm));
    }

    @Operation(summary = "녹화 끝 — 마지막 조각까지 보낸 뒤 (최종 전사를 Q&A로 바로)")
    @PostMapping("/{liveId}/end")
    public ResponseEntity<Void> end(@PathVariable Long proposalId, @PathVariable String liveId,
                                    @Valid @RequestBody(required = false) LiveEndRequest request) {
        liveQaRelay.end(proposalId, liveId, request == null ? 0 : request.skippedOrZero());
        return ResponseEntity.noContent().build();
    }
}
