package com.captainq.coach.document;

import java.util.List;
import java.util.stream.IntStream;

/**
 * 발표 자료 한 파일의 장표 그림 (서버 안에서만 씀).
 * 그림은 ObjectStorage의 slides/{proposalId}/{documentId}-v{version}/{page}.jpg — 문서 줄 번호와 버전이 들어 있어서
 * 다시 올리거나 지웠다 올린 자료의 그림과 섞이지 않음 (스크립트 줄의 DocumentRef와 같은 기준)
 */
public record SlidePreview(
        Long proposalId,
        Long documentId,
        int version,
        Integer pages // 만들어 둔 그림 수. 아직 없거나 만들지 못했으면 null
) {

    public static final String CONTENT_TYPE = "image/jpeg";

    public DocumentRef ref() {
        return new DocumentRef(documentId, version);
    }

    // 그 제안의 장표 그림 폴더 (모든 자료·버전). 제안을 지울 때 폴더째 지움
    public static String folderOf(Long proposalId) {
        return "slides/" + proposalId + "/";
    }

    // 그 장(1부터)의 저장소 키
    public String key(int pageNo) {
        return folderOf(proposalId) + documentId + "-v" + version + "/" + pageNo + ".jpg";
    }

    // 만들어 둔 그림의 키 전부 (지울 때). 그림이 없으면 빈 리스트
    public List<String> keys() {
        return pages == null ? List.of() : IntStream.rangeClosed(1, pages).mapToObj(this::key).toList();
    }

    // 그 장의 그림이 만들어져 있는지
    public boolean has(int pageNo) {
        return pages != null && pageNo >= 1 && pageNo <= pages;
    }
}
