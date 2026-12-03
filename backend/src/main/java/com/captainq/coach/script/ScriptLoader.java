package com.captainq.coach.script;

import com.captainq.coach.document.DocumentWorker;
import com.captainq.coach.document.DocumentRef;
import com.captainq.coach.document.DocumentService;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.document.SlidePreviewQueue;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.script.dto.ScriptView;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * 스크립트 화면 불러오기 (ScriptController가 부름). 스크립트 줄이 지금 올려 둔 발표 자료와 안 맞으면 먼저 맞춤:
 *  - 줄이 아직 없음 → 자료를 읽어 만듦
 *  - 자료를 다시 올림(지웠다 올린 것 포함) → 있던 줄을 지우고 새 자료로 다시 만듦 (쓴 글도 사라짐 — 화면이 미리 알려 줌)
 *  - 자료를 지움 → 줄도 지움
 * 파일을 여는 일은 여기서 트랜잭션 밖에서 하고 DB 일만 ScriptService(트랜잭션)에 맡김 — document/DocumentUploader와 같은 구조
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class ScriptLoader {

    private final ScriptService scriptService;
    private final DocumentService documentService;
    private final SlideTextReader slideTextReader;
    private final SlidePreviewQueue slidePreviewQueue;

    public ScriptView getScript(Long proposalId) {
        DocumentRef source = documentService.findLatestRef(proposalId, DocumentType.SLIDES).orElse(null);
        if (!scriptService.isUpToDate(proposalId, source)) {
            List<SlideContent> contents = source == null ? List.of() : readSlides(proposalId);
            scriptService.replaceSlides(proposalId, source, contents);
        }
        // 장표 그림이 아직 없으면 만들기를 줄 세움 (이 기능 전에 올린 자료, 만들다 서버가 꺼진 경우). 기다리지 않음
        slidePreviewQueue.request(proposalId);
        return scriptService.getScript(proposalId);
    }

    /**
     * 올려 둔 발표 자료를 읽음. 파일을 못 열거나(DOCUMENT_BROKEN) 저장소에 파일이 없으면(DOCUMENT_NOT_FOUND) 빈 리스트 —
     * 그대로 던지면 스크립트 화면이 열 때마다 400이라, 빈 스크립트로 보여 주고 자료 올리기에서 다시 올리게 함 (#155 리뷰)
     */
    private List<SlideContent> readSlides(Long proposalId) {
        try {
            return DocumentWorker.admitted(() -> documentService.findLatestFile(proposalId, DocumentType.SLIDES)
                    .map(file -> {
                        try (file) { // 임시 파일은 다 읽으면 지움
                            return slideTextReader.read(file.fileName(), file.path());
                        }
                    })
                    .orElse(List.of()));
        } catch (BusinessException e) {
            if (e.getErrorCode() != ErrorCode.DOCUMENT_BROKEN && e.getErrorCode() != ErrorCode.DOCUMENT_NOT_FOUND) {
                throw e;
            }
            log.warn("발표 자료를 읽지 못해 빈 스크립트로 보여 줌: proposalId={}, code={}", proposalId, e.getErrorCode());
            return List.of();
        }
    }
}
