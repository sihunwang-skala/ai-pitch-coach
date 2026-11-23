// pages/Report/components/VideoReview.tsx — 발표 영상 다시 보기 + 문제 구간 (피그마 v4 section.card.video-review)
// 문제 구간(목록·영상 아래 표시)을 누르면 영상이 그 시각부터 재생됨
import { useRef, useState, type RefObject } from 'react';
import { videoDownloadUrl } from '@/api/videos';
import shared from '@/pages/Rehearsal/shared.module.css';
import type { ReportAlert, ReportAlertType } from '@/types/api';
import { formatClock } from '@/utils/duration';
import styles from '../ReportPage.module.css';

type Tone = 'warn' | 'good' | 'neutral';

// 영상 주소가 만료돼(서명 주소 1시간) 재생이 실패하면 다시 보기 주소를 다시 불러 새 주소를 받는 최대 횟수
// (영상이 정말 없을 때 계속 다시 부르지 않게 제한)
const MAX_RELOADS = 3;

// 구간 종류 → 칩 (피그마의 "빠짐·범위 밖"은 핵심 키워드·지표 범위가 생기면 바꿈)
const TYPE_CHIP: Record<ReportAlertType, { tone: Tone; text: string }> = {
  improve: { tone: 'warn', text: '고칠 점' },
  good: { tone: 'good', text: '잘한 점' },
  hold: { tone: 'neutral', text: '판단 보류' },
};

const MARK_CLASS: Record<Tone, string> = {
  warn: styles.markWarn,
  good: styles.markGood,
  neutral: styles.markNeutral,
};

function chipOf(problem: ReportAlert) {
  return TYPE_CHIP[problem.type ?? 'hold'];
}

// 목록 제목 — 몇 장인지 알면 앞에 붙임 (예: '7장 · 말이 빨라요')
function problemTitle(problem: ReportAlert): string {
  const text = problem.text ?? '구간 피드백';
  return problem.slide === null ? text : `${problem.slide}장 · ${text}`;
}

interface VideoReviewProps {
  videoRef: RefObject<HTMLVideoElement | null>;
  videoId: number | null; // null이면 엔진에서 가져온 회차라 영상이 없음
  attemptNo: number;
  durationSec: number | null;
  problems: ReportAlert[];
  onSeek: (sec: number) => void;
}

export function VideoReview({
  videoRef,
  videoId,
  attemptNo,
  durationSec,
  problems,
  onSeek,
}: VideoReviewProps) {
  const [currentSec, setCurrentSec] = useState(0); // 지금 재생 위치 (진행 막대·목록 강조용)
  const [reloads, setReloads] = useState(0); // 주소를 다시 받은 횟수
  const resumeAtRef = useRef<number | null>(null); // 다시 받은 뒤 돌아갈 위치
  const totalSec = durationSec ?? 0;
  const hasVideo = videoId !== null;

  // 시각 → 막대 위 위치(%)
  function percent(sec: number): number {
    return totalSec > 0 ? Math.min(100, Math.max(0, (sec / totalSec) * 100)) : 0;
  }

  // 지금 재생 위치가 이 구간 안인지
  function isPlaying(problem: ReportAlert): boolean {
    const { startSec, endSec } = problem;
    return startSec !== null && endSec !== null && currentSec >= startSec && currentSec < endSec;
  }

  return (
    <section className={styles.card}>
      <header className={styles.cardHead}>
        <h2 className={styles.cardTitle}>발표 영상 다시 보기</h2>
        {hasVideo && (
          <span className={styles.cardHint}>문제 구간을 누르면 그 장면부터 재생돼요</span>
        )}
      </header>

      <div className={styles.videoBody}>
        <div className={styles.playerCol}>
          {hasVideo ? (
            <video
              ref={videoRef}
              className={styles.player}
              // 서버의 다시 보기 주소는 부를 때마다 새 1시간짜리 주소로 넘겨줌(302) → 뒤에 reload를 붙여 브라우저가 다시 부르게 함
              src={
                reloads === 0
                  ? videoDownloadUrl(videoId)
                  : `${videoDownloadUrl(videoId)}?reload=${reloads}`
              }
              controls
              preload="metadata"
              aria-label={`${attemptNo}회차 발표 영상`}
              onTimeUpdate={(event) => setCurrentSec(event.currentTarget.currentTime)}
              // 리포트를 오래 띄워 두면 주소가 만료돼 이동·재생이 실패함 → 새 주소를 받고 보던 위치로 돌아감
              onError={(event) => {
                if (reloads >= MAX_RELOADS) return;
                resumeAtRef.current = event.currentTarget.currentTime || currentSec;
                setReloads((count) => count + 1);
              }}
              onLoadedMetadata={(event) => {
                const resumeAt = resumeAtRef.current;
                if (resumeAt === null) return;
                event.currentTarget.currentTime = resumeAt;
                resumeAtRef.current = null;
              }}
            />
          ) : (
            <div className={styles.noVideo}>
              엔진 화면에서 가져온 회차라 여기서 다시 볼 영상이 없어요.
            </div>
          )}

          {hasVideo && totalSec > 0 && (
            <div className={styles.timeline}>
              <div className={styles.track}>
                <div className={styles.progress} style={{ width: `${percent(currentSec)}%` }} />
                {problems.map((problem, index) => {
                  const { startSec, endSec } = problem;
                  if (startSec === null) return null;
                  const widthPercent = endSec === null ? 0 : percent(endSec) - percent(startSec);
                  return (
                    <button
                      key={`${startSec}-${index}`}
                      type="button"
                      className={`${styles.mark} ${MARK_CLASS[chipOf(problem).tone]}`}
                      style={{
                        left: `${percent(startSec)}%`,
                        width: `max(var(--space-1-5), ${widthPercent}%)`,
                      }}
                      aria-label={`${formatClock(Math.floor(startSec))} ${problemTitle(problem)}`}
                      onClick={() => onSeek(startSec)}
                    />
                  );
                })}
              </div>
              <div className={styles.timeLabels}>
                <span>00:00</span>
                <span>{formatClock(Math.round(totalSec))}</span>
              </div>
            </div>
          )}
        </div>

        <div className={styles.problems}>
          <strong className={styles.problemsHead}>문제 구간 {problems.length}곳</strong>
          {problems.length === 0 ? (
            <p className={styles.empty}>짚을 구간이 없어요.</p>
          ) : (
            <ol className={styles.problemList}>
              {problems.map((problem, index) => {
                const { startSec } = problem;
                const chip = chipOf(problem);
                return (
                  <li key={`${startSec}-${index}`}>
                    <button
                      type="button"
                      className={styles.problem}
                      aria-current={isPlaying(problem) || undefined}
                      disabled={!hasVideo || startSec === null}
                      onClick={() => startSec !== null && onSeek(startSec)}
                    >
                      <span className={styles.problemTime}>
                        {startSec === null ? '–' : formatClock(Math.floor(startSec))}
                      </span>
                      <span className={styles.problemBody}>
                        <strong className={styles.problemTitle}>{problemTitle(problem)}</strong>
                        {problem.tip !== null && (
                          <span className={styles.problemTip}>{problem.tip}</span>
                        )}
                      </span>
                      <span className={`${shared.chip} ${shared[chip.tone]}`}>{chip.text}</span>
                    </button>
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      </div>
    </section>
  );
}
