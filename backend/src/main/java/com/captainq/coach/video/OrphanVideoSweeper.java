package com.captainq.coach.video;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.storage.StorageDeleteException;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Optional;
import java.util.Set;

/**
 * 지운 회차의 영상 폴더(videos/{회차}/)를 대조해서 치우는 주기 작업 (#290 지원 님·승민 님 리뷰).
 *
 * 영상은 브라우저가 업로드 주소(presigned PUT)로 S3에 바로 올림. S3는 주소 만료를 PUT을 "시작할 때만" 봐서,
 * 제안·회차를 지운 뒤에도 그 전에 시작한 전송이 끝나면 파일이 생길 수 있고, 언제 끝날지 서버는 알 수 없음.
 * 그래서 시각을 맞춰 한 번 더 지우는 대신, 하루 한 번 videos/ 아래 회차 폴더를 훑어서
 * DB에 회차가 없고 마지막 파일이 grace보다 오래된 폴더를 지움. 늦게 도착한 파일도 다음 날 회수됨.
 *
 * 회차가 살아 있으면 건드리지 않으니 올리는 중인 정상 영상과 부딪히지 않음. 회차 취소로 남은 폴더도 같이 치워짐.
 * 숫자가 아닌 폴더(videos/engine-archive/ 등)는 회차 폴더가 아니라서 건드리지 않음.
 * 백엔드가 여러 개면 같이 돌 수 있지만 지우기는 결과가 같아 괜찮음
 */
@Slf4j
@Component
public class OrphanVideoSweeper {

    static final String VIDEO_ROOT = "videos/";
    private static final int ID_BATCH = 1000; // DB에서 회차가 있는지 한 번에 묻는 개수

    private final ObjectStorage objectStorage;
    private final AttemptRepository attemptRepository;
    private final Duration grace;
    private final Clock clock;

    @Autowired
    public OrphanVideoSweeper(ObjectStorage objectStorage, AttemptRepository attemptRepository,
                              @Value("${video-sweep.grace}") Duration grace) {
        this(objectStorage, attemptRepository, grace, Clock.systemUTC());
    }

    // 시험에서 시각을 정하려고
    OrphanVideoSweeper(ObjectStorage objectStorage, AttemptRepository attemptRepository, Duration grace, Clock clock) {
        this.objectStorage = objectStorage;
        this.attemptRepository = attemptRepository;
        this.grace = grace;
        this.clock = clock;
    }

    @Scheduled(cron = "${video-sweep.cron}", zone = "Asia/Seoul")
    public void sweepScheduled() {
        try {
            sweep();
        } catch (RuntimeException e) { // 목록 받기·DB 실패 — 다음 날 다시 함
            log.warn("지운 회차 영상 폴더 정리를 못 함: error={}", e.getClass().getSimpleName());
        }
    }

    // 지운 폴더 수를 돌려줌
    int sweep() {
        List<Long> folderIds = new ArrayList<>();
        for (String name : objectStorage.listFolders(VIDEO_ROOT)) {
            attemptIdOf(name).ifPresent(folderIds::add);
        }
        Set<Long> living = livingAttemptIds(folderIds);
        Instant cutoff = clock.instant().minus(grace);
        int deleted = 0;
        for (Long attemptId : folderIds) {
            if (living.contains(attemptId)) {
                continue;
            }
            String folder = VIDEO_ROOT + attemptId + "/";
            try {
                Optional<Instant> latest = objectStorage.latestModified(folder);
                // 마지막 파일이 grace 안에 쓰였으면 다음 번에 (방금 지운 회차·막 도착한 파일). 파일이 없으면 지울 것도 없음
                if (latest.isEmpty() || latest.get().isAfter(cutoff)) {
                    continue;
                }
                objectStorage.deleteAll(folder);
                deleted++;
            } catch (StorageDeleteException e) {
                log.warn("지운 회차 영상 폴더를 못 지움, 다음에 다시: attemptId={} reason={}", attemptId, e.getReason());
            } catch (RuntimeException e) {
                log.warn("지운 회차 영상 폴더를 확인하지 못함, 다음에 다시: attemptId={} error={}",
                        attemptId, e.getClass().getSimpleName());
            }
        }
        if (deleted > 0) {
            log.info("지운 회차의 영상 폴더 정리: count={}", deleted);
        }
        return deleted;
    }

    private Set<Long> livingAttemptIds(List<Long> ids) {
        Set<Long> living = new HashSet<>();
        for (int from = 0; from < ids.size(); from += ID_BATCH) {
            List<Long> batch = ids.subList(from, Math.min(from + ID_BATCH, ids.size()));
            attemptRepository.findAllById(batch).stream().map(Attempt::getId).forEach(living::add);
        }
        return living;
    }

    // 회차 폴더 이름은 회차 id(양수)뿐. 그 밖(engine-archive 등)은 empty
    static Optional<Long> attemptIdOf(String name) {
        if (name.isEmpty() || name.length() > 18 || !name.chars().allMatch(Character::isDigit)) {
            return Optional.empty();
        }
        long id = Long.parseLong(name);
        return id > 0 ? Optional.of(id) : Optional.empty();
    }
}
