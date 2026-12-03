package com.captainq.coach.live;

import com.captainq.coach.live.dto.QaTicketResponse;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

// 질의응답(음성 문답) 화면이 Q&A 음성 서버에 붙을 접속권. 제안 아래에 둠: 배포 인그레스가 /api/proposals/** 를 Spring으로 보냄
@Tag(name = "질의응답 음성")
@RestController
@RequestMapping("/api/proposals/{proposalId}/qa/ticket")
@RequiredArgsConstructor
public class QaTicketController {

    private final QaTicketService qaTicketService;

    @Operation(summary = "음성 문답 일회용 접속권 (마지막으로 분석이 끝난 회차의 발표, 120초 안에 한 번)")
    @PostMapping
    public QaTicketResponse issue(@PathVariable Long proposalId,
                                  @org.springframework.web.bind.annotation.RequestHeader(name = ExternalAiConsent.HEADER, defaultValue = "false") boolean consent) {
        ExternalAiConsent.require(consent);
        return qaTicketService.issue(proposalId);
    }
}
