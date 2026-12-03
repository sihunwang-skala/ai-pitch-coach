package com.captainq.coach.video;

import com.captainq.coach.attempt.Attempt;
import com.captainq.coach.attempt.AttemptRepository;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.storage.StorageDeleteException;
import jakarta.annotation.PostConstruct;
import jakarta.annotation.PreDestroy;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.scheduling.concurrent.ThreadPoolTaskScheduler;
import org.springframework.scheduling.support.CronTrigger;
import org.springframework.stereotype.Component;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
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
 *
 * 되돌릴 수 없는 삭제라 안전장치 셋 (#290 승민 님·지원 님 재리뷰):
 *  1. 기본 꺼짐 — 배포 환경 변수 VIDEO_SWEEP_ENABLED=true일 때만 빈이 생김. 로컬에서 S3를 켠 채 띄워도(버킷 기본값이 팀 버킷) 안 돎
 *  2. 한 번에 지우는 양 상한 — DB에 회차가 하나도 없거나, 지울 후보가 max-delete개를 넘거나, 모든 폴더가 후보이거나,
 *     폴더가 충분히 많은데 후보가 max-ratio를 넘으면 하나도 안 지우고 log.error만 (빈 DB·다른 DB를 가리킨 경우 모든 폴더가 "회차 없음"이 됨)
 *  3. 전용 스케줄러(스레드 하나) — S3 목록·삭제가 늦어도 기본 스케줄러의 분석 상태 확인·제안 정리 재시도가 밀리지 않게
 */
@Slf4j
@Component
@ConditionalOnProperty(prefix = "video-sweep", name = "enabled", havingValue = "true")
public class OrphanVideoSweeper {

    static final String VIDEO_ROOT = "videos/";
    private static final int ID_BATCH = 1000; // DB에서 회차가 있는지 한 번에 묻는 개수
    // 폴더가 이보다 적으면 비율 상한은 안 봄 (회차가 몇 개뿐인 팀에서 한 개만 지워도 50%가 넘어서)
    static final int RATIO_MIN_FOLDERS = 10;

    private final ObjectStorage objectStorage;
    private final AttemptRepository attemptRepository;
    private final Duration grace;
    private final int maxDelete;
    private final double maxRatio;
    private final Clock clock;
    private final String cron;
    private ThreadPoolTaskScheduler scheduler; // 켜질 때 만들고 꺼질 때 멈춤. 빈으로 두면 기본 스케줄러를 대신하게 돼서 안에서만

    @Autowired
    public OrphanVideoSweeper(ObjectStorage objectStorage, AttemptRepository attemptRepository,
                              @Value("${video-sweep.grace}") Duration grace,
                              @Value("${video-sweep.max-delete}") int maxDelete,
                              @Value("${video-sweep.max-ratio}") double maxRatio,
                              @Value("${video-sweep.cron}") String cron) {
        this(objectStorage, attemptRepository, grace, maxDelete, maxRatio, Clock.systemUTC(), cron);
    }

    // 시험에서 시각을 정하려고
    OrphanVideoSweeper(ObjectStorage objectStorage, AttemptRepository attemptRepository, Duration grace,
                       int maxDelete, double maxRatio, Clock clock, String cron) {
        this.objectStorage = objectStorage;
        this.attemptRepository = attemptRepository;
        this.grace = grace;
        this.maxDelete = maxDelete;
        this.maxRatio = maxRatio;
        this.clock = clock;
        this.cron = cron;
    }

    @PostConstruct
    void start() {
        scheduler = new ThreadPoolTaskScheduler();
        scheduler.setPoolSize(1);
        scheduler.setThreadNamePrefix("video-sweep-");
        scheduler.initialize();
        scheduler.schedule(this::sweepScheduled, new CronTrigger(cron, ZoneId.of("Asia/Seoul")));
        log.info("지운 회차 영상 폴더 정리를 켬: cron={} grace={} maxDelete={} maxRatio={}", cron, grace, maxDelete, maxRatio);
    }

    @PreDestroy
    void stop() {
        if (scheduler != null) {
            scheduler.shutdown();
        }
    }

    public void sweepScheduled() {
        try {
            sweep();
        } catch (RuntimeException e) { // 목록 받기·DB 실패 — 다음 날 다시 함
            log.warn("지운 회차 영상 폴더 정리를 못 함: error={}", e.getClass().getSimpleName());
        }
    }

    // 지운 폴더 수를 돌려줌. 안전장치에 걸리면 하나도 안 지우고 0
    int sweep() {
        // DB가 비었으면(빈 DB·다른 DB를 가리킴) 모든 폴더가 "회차 없음"이 됨 → 목록도 받지 않고 끝
        if (attemptRepository.count() == 0) {
            log.error("지운 회차 영상 폴더 정리를 멈춤: DB에 회차가 하나도 없어요 (빈 DB·다른 DB를 가리키는지 확인)");
            return 0;
        }
        List<Long> folderIds = new ArrayList<>();
        for (String name : objectStorage.listFolders(VIDEO_ROOT)) {
            attemptIdOf(name).ifPresent(folderIds::add);
        }
        Set<Long> living = livingAttemptIds(folderIds);
        List<Long> orphans = folderIds.stream().filter(id -> !living.contains(id)).toList();
        // max-delete=0: 지우지 않고 후보 수만 봄 (처음 켜는 날 대상 수를 먼저 확인, #290 승민 님). 알람처럼 보이지 않게 info로
        if (maxDelete == 0) {
            log.info("지운 회차의 영상 폴더 정리 — 보기만 함(max-delete=0): folders={} candidates={}",
                    folderIds.size(), orphans.size());
            return 0;
        }
        if (exceedsLimit(orphans.size(), folderIds.size())) {
            log.error("지운 회차 영상 폴더 정리를 멈춤: 후보가 너무 많아요 candidates={} folders={} maxDelete={} maxRatio={}",
                    orphans.size(), folderIds.size(), maxDelete, maxRatio);
            return 0;
        }
        Instant cutoff = clock.instant().minus(grace);
        int deleted = 0;
        int deferred = 0; // 회차는 없는데 마지막 파일이 grace 안이라 다음 번으로 미룬 수
        for (Long attemptId : orphans) {
            String folder = VIDEO_ROOT + attemptId + "/";
            try {
                Optional<Instant> latest = objectStorage.latestModified(folder);
                // 마지막 파일이 grace 안에 쓰였으면 다음 번에 (방금 지운 회차·막 도착한 파일). 파일이 없으면 지울 것도 없음
                if (latest.isEmpty()) {
                    continue;
                }
                if (latest.get().isAfter(cutoff)) {
                    deferred++;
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
        // 배포 다음 날 동작했는지 보려고 늘 남김 (#290 승민 님)
        log.info("지운 회차의 영상 폴더 정리: folders={} candidates={} deleted={} deferred={}",
                folderIds.size(), orphans.size(), deleted, deferred);
        return deleted;
    }

    // 멈출지: 후보가 절대 개수 상한을 넘음 · 폴더가 하나라도 있는데 전부 후보(DB와 전체 불일치) · 폴더가 충분히 많은데 비율 상한을 넘음
    // 전체 불일치는 폴더 수와 상관없이 멈춤 — 잘못 연결한 DB와 폴더 9개가 다 어긋나도 지우지 않게 (#290 지원 님 재리뷰).
    // 그래서 회차 폴더가 하나뿐인데 그 회차가 지워진 경우는 다른 회차가 생길 때까지 남음 (드물고, 다음 날 다시 봄)
    boolean exceedsLimit(int candidates, int folders) {
        if (candidates > maxDelete) {
            return true;
        }
        if (folders > 0 && candidates == folders) {
            return true;
        }
        return folders >= RATIO_MIN_FOLDERS && candidates > maxRatio * folders;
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
