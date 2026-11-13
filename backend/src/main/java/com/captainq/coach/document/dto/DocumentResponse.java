package com.captainq.coach.document.dto;

import com.captainq.coach.document.Document;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.document.ExtractStatus;

// 올린 문서 한 건. 칸 이름은 프론트 types/api.ts의 DocumentResponse와 같아야 함
public record DocumentResponse(
        Long id,
        DocumentType type,
        String fileName,
        int version,
        Integer pageCount, // 추출 전이면 null
        ExtractStatus extractStatus
) {
    public static DocumentResponse from(Document document) {
        return new DocumentResponse(
                document.getId(),
                document.getType(),
                document.getFileName(),
                document.getVersion(),
                document.getPageCount(),
                document.getExtractStatus());
    }
}
