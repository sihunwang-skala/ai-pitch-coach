package com.captainq.coach.document;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.time.Duration;

// application.yaml의 slide-preview.* — 발표 자료를 장마다 그림으로 바꾸는 설정
@ConfigurationProperties(prefix = "slide-preview")
public record SlidePreviewProperties(
        String soffice,   // LibreOffice 실행 파일 (pptx → PDF). 없으면 pptx는 그림을 만들지 않음
        Duration timeout, // LibreOffice 한 번에 주는 시간. 넘으면 끝내고 그림 없이 둠
        int width,        // 그림 가로(px)
        float quality,    // JPEG 품질 (0~1)
        int maxPages      // 이보다 장이 많으면 그림을 만들지 않음 (저장소·메모리 보호)
) {}
