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
     * 파일을 저장하고 Document.storageKey에 넣을 키를 돌려준다. 예 "proposals/1/SLIDES/v2.pdf"
     * 키는 저장 폴더(baseDir) 기준 상대 위치라서, 폴더를 옮기거나 S3로 바꿔도 DB 값은 그대로 쓴다.
     * 같은 키로 다시 저장하면 덮어쓴다 (저장만 되고 DB 기록이 실패했던 파일이 남아 있어도 문제없음)
     */
    public String save(Long proposalId, DocumentType type, int version, MultipartFile file) {
        // 키에 들어가는 값은 전부 서버가 만든 것. 사용자가 보낸 파일 이름은 확장자만, 그것도 검사해서 씀
        String storageKey = "proposals/" + proposalId + "/" + type + "/v" + version
                + extensionOf(file.getOriginalFilename());
        try {
            Path target = baseDir.resolve(storageKey);
            Files.createDirectories(target.getParent());
            file.transferTo(target);

            log.info("문서 저장 proposalId={} type={} version={}", proposalId, type, version);
            return storageKey;
        } catch (IOException e) {
            log.error("문서 저장 실패 proposalId={} type={} version={}", proposalId, type, version, e);
            throw new BusinessException(ErrorCode.DOCUMENT_UPLOAD_FAILED);
        }
    }

    /**
     * 저장해 둔 파일을 통째로 읽는다 (문서는 50MB까지라 메모리에 올려도 됨).
     * 없는 파일이거나 키가 저장 폴더 밖을 가리키면 DOCUMENT_NOT_FOUND, 읽다가 실패하면 DOCUMENT_READ_FAILED
     */
    public byte[] read(String storageKey) {
        // TODO(승민): 명세 = DocumentStorageTest의 "읽기" 테스트 3개
        //  1) 키를 저장 폴더 기준 경로로 바꾸고 정리: baseDir.resolve(storageKey).normalize()  (delete와 같음)
        //  2) 그 경로가 저장 폴더 밖이면(startsWith(baseDir)가 아니면) 읽지 않고 DOCUMENT_NOT_FOUND
        //     왜: 키에 "../"가 섞이면 서버의 다른 파일(설정·비밀값)을 읽어 엔진으로 내보낼 수 있음. 키는 DB에서 오지만 한 번 더 막음
        //     로그에는 키를 찍지 않음 (delete의 log.warn 문구 참고)
        //  3) 파일이 없으면(Files.exists가 false) DOCUMENT_NOT_FOUND
        //  4) Files.readAllBytes로 읽어 돌려주기. IOException이 나면 log.error 남기고 DOCUMENT_READ_FAILED
        //     힌트: save의 try-catch와 같은 모양
        Path path = baseDir.resolve(storageKey).normalize();
        if(!path.startsWith(baseDir) || !Files.exists(path)) {
            throw new BusinessException(ErrorCode.DOCUMENT_NOT_FOUND);
        }
        try {
            return Files.readAllBytes(path);
        } catch (IOException e) {
            log.error("문서 파일을 읽지 못함", e);
            throw new BusinessException(ErrorCode.DOCUMENT_READ_FAILED);
        }
    }

    // 저장된 파일 지우기. 지우지 못해도 예외를 던지지 않는다 — 쓰레기 파일 하나 때문에 업로드가 실패로 보이면 안 됨
    public void delete(String storageKey) {
        Path target = baseDir.resolve(storageKey).normalize();
        if (!target.startsWith(baseDir)) { // 키가 저장 폴더 밖을 가리키면 건드리지 않음
            log.warn("저장 폴더 밖을 가리키는 키라 지우지 않음");
            return;
        }
        try {
            Files.deleteIfExists(target);
        } catch (IOException e) {
            log.warn("문서 파일을 지우지 못함", e);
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
