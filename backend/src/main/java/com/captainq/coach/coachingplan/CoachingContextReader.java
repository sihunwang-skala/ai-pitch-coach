package com.captainq.coach.coachingplan;

import com.captainq.coach.document.DocumentService;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.keymessage.KeyMessageRepository;
import com.captainq.coach.script.ScriptSlide;
import com.captainq.coach.script.ScriptSlideRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.List;
import java.util.Objects;
import java.util.Optional;

/**
 * 메시지 하나의 지금 판본 재료를 DB에서 읽음 (C9: revision은 메시지·대본·장표·근거 판본을 함께 식별).
 * 엔진을 부르지 않아서 회차를 만드는 트랜잭션 안에서도 씀 (스냅샷할 때 고른 판본이 아직 그대로인지 다시 계산)
 */
@Component
@RequiredArgsConstructor
public class CoachingContextReader {

    private final ScriptSlideRepository scriptSlideRepository;
    private final KeyMessageRepository keyMessageRepository;
    private final DocumentService documentService;

    /**
     * messageText가 지금 메시지 목록에 없으면(지운 메시지) 비어 있음.
     * 장 = 대본에 그 글이 있는 첫 장(띄어쓰기 무시, 스크립트 화면 키워드와 같은 규칙). 없으면 자동 추출 때 엔진이 준 장이 지금 스크립트에 있을 때만.
     * 둘 다 아니면 null — 연결되지 않은 장 번호를 추측하지 않음 (C9)
     */
    public Optional<CoachingContext> read(Long proposalId, String messageId, String messageText) {
        Optional<KeyMessage> message = keyMessageRepository.findAllByProposalIdOrderByOrderNoAsc(proposalId).stream()
                .filter(each -> each.getText().equals(messageText))
                .findFirst();
        if (message.isEmpty()) {
            return Optional.empty();
        }
        List<ScriptSlide> slides = scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(proposalId);
        ScriptSlide slide = slides.stream()
                .filter(each -> compact(each.getText()).contains(compact(messageText)))
                .findFirst()
                .orElseGet(() -> slides.stream()
                        .filter(each -> Objects.equals(each.getSlideNo(), message.get().getSlide()))
                        .findFirst()
                        .orElse(null));
        Integer slideNo = slide == null ? null : slide.getSlideNo();
        String scriptText = slide == null ? null : slide.getText();
        String sourceText = slide == null ? null : slide.getSourceText();
        String revision = sha256(String.join("\u0000", messageId, messageText, String.valueOf(slideNo),
                String.valueOf(scriptText), String.valueOf(sourceText),
                version(proposalId, DocumentType.SLIDES), version(proposalId, DocumentType.RFP),
                version(proposalId, DocumentType.PROPOSAL_DOC)));
        return Optional.of(new CoachingContext(messageText, slideNo, scriptText, sourceText, revision));
    }

    private String version(Long proposalId, DocumentType type) {
        return type + "=" + documentService.findLatestVersion(proposalId, type).map(String::valueOf).orElse("-");
    }

    static String compact(String text) {
        return text == null ? "" : text.replaceAll("\\s+", "");
    }

    private static String sha256(String value) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(digest);
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException("SHA-256 없음", e); // 자바 표준이라 일어나지 않음
        }
    }
}
