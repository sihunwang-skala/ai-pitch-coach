package com.captainq.coach.document;

import lombok.extern.slf4j.Slf4j;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

/**
 * 저장소에서 받아 둔 문서 원본의 임시 파일 (DocumentStorage.readToTempFile). 다 쓰면 close로 지움 → try-with-resources로 씀.
 * 문서는 300MB까지라 byte[]로 메모리에 올리지 않고 디스크에 받아 둔 뒤 파일 그대로 열거나 보냄 (배포 백엔드 메모리 1536Mi)
 */
@Slf4j
public record DocumentTempFile(Path path) implements AutoCloseable {

    @Override
    public void close() {
        deleteQuietly(path);
    }

    // 못 지워도 던지지 않음 — 임시 파일 하나 때문에 요청이 실패하면 안 됨 (컨테이너가 다시 뜨면 사라짐)
    static void deleteQuietly(Path path) {
        try {
            Files.deleteIfExists(path);
        } catch (IOException e) {
            log.warn("문서 임시 파일을 지우지 못함");
        }
    }
}
