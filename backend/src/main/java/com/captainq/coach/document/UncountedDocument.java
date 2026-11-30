package com.captainq.coach.document;

// 쪽 수를 세기 전에 올린 문서 한 줄 (DocumentService.findUncounted). 트랜잭션 밖에서 파일을 읽어 세는 데 필요한 값만
public record UncountedDocument(
        Long id,
        int version,       // 세는 사이에 새 파일로 바뀌었는지 저장할 때 확인
        String fileName,   // 확장자로 PDF·pptx·docx를 구분
        String storageKey  // 저장소에서 파일을 읽을 위치
) {}
