package com.captainq.coach.document;

import java.nio.file.Path;

/**
 * 저장해 둔 문서 파일 한 개 (서버 안에서만 씀, API 응답이 아님).
 * 엔진 발표 건에 발표 자료·RFP·제안서를 보낼 때, 스크립트 줄을 만들 때 씀 (안건 6 ②): 엔진은 확장자로 pptx·pdf를 구분해서 파일 이름도 같이 넘김
 * 내용은 메모리가 아니라 임시 파일(path)에 있음 — 문서가 300MB까지라서. 다 쓰면 close로 지움 → try-with-resources로 씀
 */
public record DocumentFile(
        String fileName, // 사용자가 올린 원래 파일 이름 (예 "발표자료.pptx")
        int version,     // 몇 번째로 올린 파일인지. 엔진에 보낸 버전과 같으면 다시 안 보내려고
        DocumentTempFile content
) implements AutoCloseable {

    public DocumentFile(String fileName, int version, Path path) {
        this(fileName, version, new DocumentTempFile(path));
    }

    public Path path() {
        return content.path();
    }

    @Override
    public void close() {
        content.close();
    }
}
