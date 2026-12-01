package com.captainq.coach.document;

// 장표 그림을 만들 발표 자료 한 파일 (DocumentService.findSlidePreviewSource). 트랜잭션 밖에서 파일을 읽어 바꾸는 데 필요한 값만
public record SlidePreviewSource(
        SlidePreview preview,
        String fileName,   // 확장자로 pptx·pdf를 구분
        String storageKey, // DocumentStorage에서 파일을 읽을 위치
        Integer pageCount  // 올릴 때 센 장 수 (숨긴 슬라이드 제외). 바꾼 결과의 쪽 수와 같아야 함
) {}
