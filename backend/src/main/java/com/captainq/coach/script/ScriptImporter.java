package com.captainq.coach.script;

import com.captainq.coach.document.DocumentRef;
import com.captainq.coach.document.DocumentService;
import com.captainq.coach.document.DocumentTempFile;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.document.DocumentWorker;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.script.dto.ScriptImportResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.nio.file.Files;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 발표 대본 올리기 (POST /api/proposals/{proposalId}/script/import, 자료 올리기의 '발표 대본 (선택)', 12/3).
 * 대본 파일은 저장하지 않고 글만 읽어 스크립트 장마다 넣음 → 발표 스크립트 화면에 바로 보임. 파일 이름과 올린 때만 제안에 남김 (V13).
 * 1. 스크립트 줄을 지금 올려 둔 발표 자료에 맞춤 (ScriptLoader — 줄이 없으면 만듦). 발표 자료가 없으면 409
 * 2. 파일에서 글을 읽고(ScriptFileReader) 장마다 나눔(ScriptSplitter)
 * 3. 장마다 5000자를 넘으면 문장 끝에서 자르고 넣음 (ScriptService.importTexts)
 * 파일을 여는 일은 트랜잭션 밖에서 (ScriptLoader와 같은 구조)
 */
@Component
@RequiredArgsConstructor
public class ScriptImporter {

    private static final int MAX_FILE_NAME_LENGTH = 255; // proposal.script_file_name 칸 길이 (V13)

    private final DocumentService documentService;
    private final ScriptLoader scriptLoader;
    private final ScriptService scriptService;
    private final ScriptFileReader scriptFileReader;

    public ScriptImportResponse importScript(Long proposalId, MultipartFile file) {
        DocumentRef source = documentService.findLatestRef(proposalId, DocumentType.SLIDES)
                .orElseThrow(() -> new BusinessException(ErrorCode.SCRIPT_IMPORT_NO_SLIDES));
        int slideCount = scriptLoader.getScript(proposalId).slides().size();
        if (slideCount == 0) {
            if (documentService.findLatestRef(proposalId, DocumentType.SLIDES).filter(source::equals).isEmpty()) {
                throw new BusinessException(ErrorCode.SCRIPT_SOURCE_CHANGED);
            }
            throw new BusinessException(ErrorCode.SCRIPT_SLIDES_NOT_READY);
        }
        String text = DocumentWorker.admitted(() -> readFile(file));
        if (text.isBlank()) {
            throw new BusinessException(ErrorCode.SCRIPT_IMPORT_EMPTY);
        }
        ScriptSplitter.Result split = ScriptSplitter.split(text, slideCount);
        Map<Integer, String> texts = new LinkedHashMap<>();
        int truncated = 0;
        for (Map.Entry<Integer, String> entry : split.texts().entrySet()) {
            String body = entry.getValue();
            if (body.length() > ScriptSlide.MAX_TEXT_LENGTH) {
                body = ScriptRewriteService.cutAtSentenceEnd(body, ScriptSlide.MAX_TEXT_LENGTH);
                truncated += 1;
            }
            texts.put(entry.getKey(), body);
        }
        int filled = scriptService.importTexts(proposalId, source, recordName(file.getOriginalFilename()), texts);
        return new ScriptImportResponse(slideCount, filled, split.splitBy().name(), split.ignored(), truncated);
    }

    // 제안에 남길 대본 파일 이름 — 칸 길이(255)를 넘으면 앞에서 자름. 형식 검사(ScriptFileReader)를 지난 뒤라 이름이 있음
    static String recordName(String originalFilename) {
        String name = originalFilename == null ? "" : originalFilename.strip();
        return name.length() <= MAX_FILE_NAME_LENGTH ? name : name.substring(0, MAX_FILE_NAME_LENGTH);
    }

    private String readFile(MultipartFile file) {
        if (file.getSize() > DocumentWorker.MAX_SCRIPT_BYTES) throw new BusinessException(ErrorCode.MULTIPART_TOO_LARGE);
        try (DocumentTempFile input = new DocumentTempFile(Files.createTempFile("script-import-", ".tmp"))) {
            file.transferTo(input.path());
            return scriptFileReader.read(file.getOriginalFilename(), input.path());
        } catch (IOException e) {
            throw new BusinessException(ErrorCode.DOCUMENT_BROKEN);
        }
    }
}
