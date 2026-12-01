package com.captainq.coach.document;

/**
 * 저장해 둔 문서 파일 한 개의 내용 (서버 안에서만 씀, API 응답이 아님).
 * 엔진 발표 건에 발표 자료를 보낼 때 씀 (안건 6 ②): 엔진은 확장자로 pptx·pdf를 구분해서 파일 이름도 같이 넘김
 */
public record DocumentFile(
        String fileName, // 사용자가 올린 원래 파일 이름 (예 "발표자료.pptx")
        int version,     // 몇 번째로 올린 파일인지. 엔진에 보낸 버전과 같으면 다시 안 보내려고
        byte[] content
) {}
