package com.captainq.coach.script;

import com.captainq.coach.document.DocumentService;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.script.dto.ScriptView;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

/**
 * 스크립트 화면 불러오기 (ScriptController가 부름). 스크립트 줄이 아직 없으면 올려 둔 발표 자료를 읽어 먼저 만듦.
 * 파일을 여는 일은 여기서 트랜잭션 밖에서 하고 DB 일만 ScriptService(트랜잭션)에 맡김 — document/DocumentUploader와 같은 구조
 * ※ 발표 자료를 다시 올려도 이미 만든 스크립트는 그대로 둠 (장 수가 바뀌면 안 맞음 → 다음 작업에서 정함)
 */
@Component
@RequiredArgsConstructor
public class ScriptLoader {

    private final ScriptService scriptService;
    private final DocumentService documentService;
    private final SlideTextReader slideTextReader;

    public ScriptView getScript(Long proposalId) {
        if (!scriptService.hasSlides(proposalId)) {
            documentService.findLatestFile(proposalId, DocumentType.SLIDES)
                    .ifPresent(file -> scriptService.createSlides(proposalId,
                            slideTextReader.read(file.fileName(), file.content())));
        }
        return scriptService.getScript(proposalId);
    }
}
