package com.captainq.coach.keymessage.dto;

import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.keymessage.KeyMessageSource;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;

import java.util.List;

/**
 * 메시지 목록 전체를 이 목록으로 바꿈 (PUT). 보낸 순서가 화면 순서, 빈 목록이면 모두 지움.
 * 자동 추출 후보에서 고른 것도 이 요청으로 저장 (source=AUTO, why·slide=후보의 근거와 슬라이드 번호)
 */
public record KeyMessagesUpdateRequest(
        @NotNull(message = "메시지 목록이 없어요")
        @Size(max = KeyMessage.MAX_COUNT, message = "메시지는 10개까지 정할 수 있어요")
        List<@NotNull(message = "빈 메시지가 섞여 있어요") @Valid Item> messages
) {
    public record Item(
            @NotBlank(message = "메시지를 입력해 주세요")
            @Size(max = KeyMessage.MAX_TEXT_LENGTH, message = "메시지는 300자까지 쓸 수 있어요")
            String text,

            @NotNull(message = "메시지 출처가 없어요")
            KeyMessageSource source,

            @Size(max = KeyMessage.MAX_WHY_LENGTH, message = "근거는 500자까지 쓸 수 있어요")
            String why,     // 직접 적었으면 null

            @Positive(message = "슬라이드 번호는 1부터예요")
            Integer slide   // 후보의 슬라이드 번호. 직접 적었거나 모르면 null
    ) {}
}
