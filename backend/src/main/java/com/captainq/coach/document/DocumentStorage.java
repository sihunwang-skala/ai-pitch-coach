package com.captainq.coach.document;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;

// 올린 파일을 서버 폴더에 저장하는 일만 담당. 저장 위치는 application.yaml의 document.storage-dir
@Slf4j
@Component
public class DocumentStorage {

    private final Path baseDir;

    public DocumentStorage(@Value("${document.storage-dir}") String storageDir) {
        // 절대 경로로 바꿔 둠 — transferTo에 상대 경로를 주면 톰캣 임시 폴더 기준으로 저장됨
        this.baseDir = Path.of(storageDir).toAbsolutePath().normalize();
    }

    /**
     * 파일을 baseDir/{proposalId}/ 아래에 저장하고, Document.storedPath에 넣을 경로를 돌려준다.
     * 돌려주는 값은 baseDir 기준 상대 경로 (예 "7/RFP-3f2a....pdf") — 서버가 바뀌어도 DB 값이 그대로 쓰임.
     * 다시 열 때는 baseDir.resolve(storedPath).
     */
    public String save(Long proposalId, DocumentType type, MultipartFile file) {
        try {
            Path dir = baseDir.resolve(String.valueOf(proposalId));
            Files.createDirectories(dir);

            // 저장 이름은 직접 만든다. 원래 이름은 겹칠 수 있고 "../"가 섞여 올 수 있어서 경로에 쓰지 않음
            Path target = dir.resolve(type + "-" + UUID.randomUUID() + extensionOf(file.getOriginalFilename()));
            file.transferTo(target);

            log.info("문서 저장 proposalId={} type={}", proposalId, type);
            return baseDir.relativize(target).toString();
        } catch (IOException e) {
            log.error("문서 저장 실패 proposalId={} type={}", proposalId, type, e);
            throw new BusinessException(ErrorCode.DOCUMENT_UPLOAD_FAILED);
        }
    }

    // ".pdf"처럼 점 + 영문·숫자로만 된 확장자만 인정. 없거나 이상하면 빈 글자 (확장자 자리로 경로가 끼어드는 것 방지)
    private String extensionOf(String originalFilename) {
        if (originalFilename == null) {
            return "";
        }
        int dot = originalFilename.lastIndexOf('.');
        if (dot < 0) {
            return "";
        }
        String extension = originalFilename.substring(dot).toLowerCase();
        return extension.matches("\\.[a-z0-9]{1,10}") ? extension : "";
    }
}
