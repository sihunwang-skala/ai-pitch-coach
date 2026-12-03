package com.captainq.coach.keymessage;

import com.captainq.coach.keymessage.dto.KeyMessageResponse;
import com.captainq.coach.keymessage.dto.KeyMessageSuggestionResponse;
import com.captainq.coach.keymessage.dto.KeyMessagesUpdateRequest;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@Tag(name = "꼭 전달할 메시지")
@RestController
@RequestMapping("/api/proposals/{proposalId}/key-messages")
@RequiredArgsConstructor
public class KeyMessageController {

    private final KeyMessageService keyMessageService;
    private final KeyMessageSuggester keyMessageSuggester;
    private final EngineMessageIds engineMessageIds;

    @Operation(summary = "꼭 전달할 메시지 목록 (화면 순서)")
    @GetMapping
    public List<KeyMessageResponse> getMessages(@PathVariable Long proposalId) {
        return keyMessageService.getMessages(proposalId);
    }

    // 하나를 더하거나 고치거나 지울 때도 바뀐 목록 전체를 보냄. 빈 목록이면 모두 지움
    @Operation(summary = "꼭 전달할 메시지 목록 전체 바꾸기 (최대 10개, 한 개 300자)")
    @PutMapping
    public List<KeyMessageResponse> updateMessages(@PathVariable Long proposalId,
                                                   @Valid @RequestBody KeyMessagesUpdateRequest request) {
        List<KeyMessageResponse> saved = keyMessageService.updateMessages(proposalId, request);
        engineMessageIds.push(proposalId); // 저장(트랜잭션)이 끝난 뒤 엔진에 보냄 → 새 메시지도 바로 엔진 ID가 생김 (#330 사전 코칭)
        return saved;
    }

    // 엔진 AI가 발표 자료·스크립트에서 3~5개를 뽑음. 오래 걸릴 수 있음(최대 2분). 발표 자료가 없으면 409 KEY_MESSAGE_NEEDS_SLIDES
    @Operation(summary = "꼭 전달할 메시지 자동 추출 후보 (저장 안 함 — 고른 뒤 PUT으로 저장)")
    @PostMapping("/auto")
    public List<KeyMessageSuggestionResponse> suggest(@PathVariable Long proposalId) {
        return keyMessageSuggester.suggest(proposalId);
    }
}
