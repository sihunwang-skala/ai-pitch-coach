package com.captainq.coach.global.storage;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Optional;

/**
 * 파일 저장소 — 영상, timeline, 문서 원본(DocumentStorage), 장표 그림이 같이 씀.
 * 배포에서는 S3(S3ObjectStorage), 로컬에서는 폴더(LocalObjectStorage)가 이 인터페이스를 구현한다.
 * 어느 쪽인지는 application.yaml의 storage.s3.enabled로 정해지고, 쓰는 쪽 코드는 바뀌지 않는다.
 *
 * 규칙 (인프라 요청)
 *  - DB에는 객체 키(예 "videos/3/12/original.mp4")만 저장한다. 서명된 주소는 저장하지 않는다
 *  - 서명된 주소는 그 자체가 출입증이라 로그에 남기지 않는다
 */
public interface ObjectStorage {

    // 브라우저가 이 키로 직접 올릴 수 있는 주소 발급 (presigned PUT)
    PresignedUpload createUploadUrl(String key, String contentType, long sizeBytes);

    PresignedUpload createUploadUrl(String key, String contentType, long sizeBytes, Duration ttl);

    // 이 키의 파일을 받을 수 있는 임시 주소 발급 (presigned GET) — 다시 보기, 엔진 분석에 씀
    String createDownloadUrl(String key);

    // createDownloadUrl과 같지만 유효 시간을 정함 — 부분 연습 녹음을 엔진에 넘길 때 300초만 (W-B5 C6)
    String createDownloadUrl(String key, Duration ttl);

    // 실제로 올라간 파일 크기. 파일이 없으면 empty — 업로드 완료 확인에 씀
    Optional<Long> findSize(String key);

    /**
     * 저장소 안에서 파일을 복사 (서버로 내려받지 않음). 원본이 없으면 false, 저장소 장애면 STORAGE_UNAVAILABLE.
     * 부분 연습 녹음을 분석 접수 때 고정하려고 씀 — 처음 준 PUT 주소가 아직 유효해서 원본 키가 덮어써져도
     * 엔진이 받은 녹음과 다시 듣는 녹음이 같게 (W-B5, #350 지원 님 리뷰)
     */
    boolean copy(String sourceKey, String targetKey);

    // 서버가 직접 저장 (timeline JSON처럼 작은 파일)
    void put(String key, byte[] content, String contentType);

    /**
     * 서버가 직접 저장하되 이미 있으면 덮어쓰지 않음 (처음 한 번만, 저장했으면 true). 문서 원본(최대 300MB)용이라
     * 내용을 메모리에 올리지 않고 내 컴퓨터의 파일(source)에서 바로 읽어 보냄
     */
    boolean putIfAbsent(String key, Path source, String contentType);

    // 서버가 직접 읽기 (재분석 때 timeline 다시 읽기). 없으면 404 STORAGE_OBJECT_NOT_FOUND, 저장소 장애면 502
    byte[] get(String key);

    /**
     * 원본을 target 파일로 스트리밍한다. maxBytes를 넘어가는 데이터는 쓰지 않으며 호출자가 불완전한 임시 파일을 정리한다.
     * 객체가 없으면 STORAGE_OBJECT_NOT_FOUND, 읽기 실패 또는 크기 초과면 STORAGE_UNAVAILABLE.
     */
    void download(String key, Path target, long maxBytes);

    static void copyLimited(InputStream source, Path target, long maxBytes) throws IOException {
        try (var output = Files.newOutputStream(target)) {
            byte[] buffer = new byte[64 * 1024];
            long written = 0;
            for (int count; (count = source.read(buffer)) != -1;) {
                if (count > maxBytes - written) {
                    throw new java.io.EOFException("Object exceeds byte limit");
                }
                output.write(buffer, 0, count);
                written += count;
            }
        }
    }

    // 지우기 (회차 취소, 문서 교체). 지우지 못해도 예외를 던지지 않고 경고 로그만 — 쓰레기 파일 하나 때문에 요청이 실패하면 안 됨
    void delete(String key);

    // 지우기 — delete와 같지만 못 지우면 StorageDeleteException (제안 삭제의 정리 작업이 실패를 알고 다시 시도하려고). 없는 파일은 성공
    void deleteOrThrow(String key);

    /**
     * 이 폴더(접두어) 아래 파일을 모두 지움 — 제안 삭제 때 DB에 키가 안 남은 파일(옛 버전 장표 그림, 끝내지 않은 업로드 등)까지 치우려고.
     * 접두어는 "/"로 끝나야 함 ("proposals/1"이면 proposals/10/…까지 지워짐). 아니면 아무것도 안 지우고 StorageDeleteException.
     * 목록을 못 받거나(S3는 ListBucket 권한 필요) 일부라도 못 지우면 StorageDeleteException — 부르는 쪽이 기록해 두고 다시 시도
     */
    void deleteAll(String prefix);

    /**
     * 이 폴더 바로 아래 하위 폴더 이름들 (예 "videos/" → ["12", "13", "engine-archive"]). 파일만 있고 폴더가 아닌 것은 빠짐.
     * 지운 회차의 영상 폴더를 찾아 치우는 주기 작업(OrphanVideoSweeper)이 씀. 접두어 규칙은 deleteAll과 같음.
     * 목록을 못 받으면 BusinessException(STORAGE_UNAVAILABLE)
     */
    List<String> listFolders(String prefix);

    // 이 폴더 아래 파일 중 가장 늦게 쓰인 시각. 파일이 하나도 없으면 empty. 목록을 못 받으면 BusinessException(STORAGE_UNAVAILABLE)
    Optional<Instant> latestModified(String prefix);

    // deleteAll에 넘겨도 되는 접두어인지: 비어 있지 않고 "/"로 끝나며 "/"로 시작하지 않고 ".."이 없음
    static boolean isFolderPrefix(String prefix) {
        return prefix != null && prefix.length() > 1 && prefix.endsWith("/") && !prefix.startsWith("/")
                && !prefix.contains("..");
    }
}
