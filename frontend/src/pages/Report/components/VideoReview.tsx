// pages/Report/components/VideoReview.tsx — 발표 영상 다시 보기 + 문제 구간 (피그마 v4 section.card.video-review)
// 제목 옆에 발표 시간 칩: 제한 시간을 넘기면 빨강 (인서 님 #102 리뷰 1번)
// 아래에 장별 시간 · 말 빠르기 (SlideSpeed)
// 문제 구간 목록을 누르면 영상이 그 시각부터 재생됨 (영상 아래 구간 막대는 12/3에 뺌 — 영상 재생 막대와 겹쳐 헷갈림)
// 아래 장 막대에서 장을 고르면 목록은 그 장 안의 구간만 (12/4 인서 님). 같은 칸을 다시 누르거나 '전체 보기'로 전체
import { useEffect, useRef, useState, type RefObject } from 'react';
import { videoDownloadUrl } from '@/api/videos';
import shared from '@/pages/Rehearsal/shared.module.css';
import type {
  ReportAlert,
  ReportAlertType,
  ReportHeader,
  ReportSlideSpan,
  ReportSlideTimeline,
  VideoSource,
} from '@/types/api';
import { formatClock } from '@/utils/duration';
import { pickTimeChip, problemsInSlide } from '../reportRules';
import { SlideSpeed } from './SlideSpeed';
import styles from '../ReportPage.module.css';

type Tone = 'warn' | 'good' | 'neutral';

// 영상 주소가 만료돼(서명 주소 1시간) 재생이 실패하면 다시 보기 주소를 다시 불러 새 주소를 받음. 연달아 실패해도 되는 최대 횟수
// 다시 받은 뒤 재생이 되면 0부터 다시 셈 → 리포트를 몇 시간 띄워 둬도 만료될 때마다 다시 받음
// 연달아 이만큼 실패하면 영상이 정말 없는 것(예: VIDEO_NOT_UPLOADED)으로 보고 그만 부르고 안내 문구를 보여 줌
const MAX_RELOADS = 3;

// 주소를 다시 받은 뒤 돌아갈 곳: 보던 위치(초)와, 그때 재생 중이었는지
interface Resume {
  atSec: number;
  play: boolean;
}

// 구간 종류 → 칩 (피그마의 "빠짐·범위 밖"은 핵심 키워드·지표 범위가 생기면 바꿈)
const TYPE_CHIP: Record<ReportAlertType, { tone: Tone; text: string }> = {
  improve: { tone: 'warn', text: '고칠 점' },
  good: { tone: 'good', text: '잘한 점' },
  hold: { tone: 'neutral', text: '판단 보류' },
};

// 영상 종류 칩 (피그마 v3: 제목 옆 '실시간 녹화')
const SOURCE_TEXT: Record<VideoSource, string> = {
  RECORDING: '실시간 녹화',
  UPLOAD: '올린 영상',
  ENGINE: '엔진에서 가져옴',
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
  videoRef: RefObject<HTMLVideoElement | null> | null; // 내보내기에서는 영상이 없어 null
  videoId: number | null; // null이면 엔진에서 가져온 회차라 영상이 없음
  failed: boolean; // 연달아 실패해서 영상 대신 안내 문구를 보여 주는 중 (리포트의 다른 "그 장면 보기"도 끄려고 위에서 들고 있음)
  onFailedChange: (failed: boolean) => void;
  header: ReportHeader; // 회차 번호 · 발표 시간 · 제한 시간
  problems: ReportAlert[];
  slideTimeline: ReportSlideTimeline | null; // 장별 시간 · 말 빠르기. 장 구분 없이 분석했으면 null → 안 보임
  onSeek: (sec: number) => void;
  videoSource: VideoSource | null; // 제목 옆 칩. 모르면 칩 없이
  showPlayer: boolean; // false = 내보내기(PDF·그림) — 영상 칸 없이 문제 구간만
}

export function VideoReview({
  videoRef,
  videoId,
  failed,
  onFailedChange,
  header,
  problems,
  slideTimeline,
  onSeek,
  videoSource,
  showPlayer,
}: VideoReviewProps) {
  const [currentSec, setCurrentSec] = useState(0); // 지금 재생 위치 (목록 강조용)
  // 영상을 재생했거나 위치를 옮긴 뒤에만 목록에서 '지금 구간'을 강조함.
  // 처음엔 0초라 0초에 시작하는 구간이 눌린 것처럼 보였음 (수정사항 #7)
  const [hasMoved, setHasMoved] = useState(false);
  const listRef = useRef<HTMLOListElement>(null);
  const [srcVersion, setSrcVersion] = useState(0); // 주소를 다시 받은 횟수 (주소 뒤 reload 값, 늘기만 함)
  const [failures, setFailures] = useState(0); // 연달아 실패한 횟수 (재생이 되면 0으로)
  const resumeRef = useRef<Resume | null>(null); // 다시 받은 뒤 돌아갈 곳
  const [selectedOrder, setSelectedOrder] = useState<number | null>(null); // 장 막대에서 고른 장 칸
  const selectedSlide =
    slideTimeline?.slides.find((slide) => slide.order === selectedOrder) ?? null;
  const shown = selectedSlide === null ? problems : problemsInSlide(problems, selectedSlide);
  const timeChip = pickTimeChip(header);
  const hasVideo = videoId !== null;
  const canSeek = hasVideo && !failed; // 영상이 있고 지금 보여 주는 중일 때만 구간을 눌러 옮길 수 있음

  // 안내 문구의 "다시 불러오기": 처음부터 다시 셈. 기억해 둔 위치(resumeRef)는 그대로 둬서 보던 곳으로 돌아감
  function retry() {
    setFailures(0);
    setSrcVersion((version) => version + 1);
    onFailedChange(false);
  }

  // 장을 고른 동안 문제 구간 칸의 높이를 고르기 전 높이로 묶어 둠. 목록이 줄어 카드가 짧아지면
  // 바로 아래 장 칸이 누른 손 밑에서 위로 올라가 화면이 찝히듯 움직였음 (12/4 QA 12번)
  const problemsRef = useRef<HTMLDivElement>(null);
  const [lockedHeight, setLockedHeight] = useState<number | null>(null);

  function clearSlide() {
    setSelectedOrder(null);
    setLockedHeight(null);
  }

  // 장 칸을 누름: 고른 칸이면 풀고, 아니면 그 장을 고르고 영상이 있으면 그 장 시작부터 재생
  function selectSlide(slide: ReportSlideSpan) {
    if (slide.order === selectedOrder) {
      clearSlide();
      return;
    }
    // 처음 고를 때의 높이만 기억 (다른 장으로 바꿔 골라도 전체 목록 높이를 유지)
    if (selectedOrder === null) setLockedHeight(problemsRef.current?.offsetHeight ?? null);
    setSelectedOrder(slide.order);
    if (canSeek && slide.startSec !== null) onSeek(slide.startSec);
  }

  // 지금 재생 위치가 이 구간 안인지 (재생·이동 전에는 어느 구간도 아님)
  function isPlaying(problem: ReportAlert): boolean {
    const { startSec, endSec } = problem;
    return (
      hasMoved &&
      startSec !== null &&
      endSec !== null &&
      currentSec >= startSec &&
      currentSec < endSec
    );
  }

  // 재생하다 지금 구간이 바뀌면, 문제 구간 목록(자체 스크롤) 안에서 그 줄이 보이게 — 화면 전체는 움직이지 않음
  const playingIndex = shown.findIndex(isPlaying);
  useEffect(() => {
    const list = listRef.current;
    if (list === null || playingIndex < 0) return;
    const item = list.children[playingIndex];
    if (!(item instanceof HTMLElement)) return;
    // 목록 안에서의 위치 — offsetTop은 기준 요소(position)가 바뀌면 어긋나서 화면 위치 차이로 셈 (#259 인서 님)
    const top =
      item.getBoundingClientRect().top - list.getBoundingClientRect().top + list.scrollTop;
    if (top < list.scrollTop || top + item.offsetHeight > list.scrollTop + list.clientHeight) {
      list.scrollTo({ top, behavior: 'smooth' });
    }
  }, [playingIndex]);

  return (
    <section className={styles.card}>
      <header className={styles.cardHead}>
        <h2 className={styles.cardTitle}>
          {showPlayer ? '발표 영상 다시 보기' : '문제 구간과 장별 시간'}
        </h2>
        {videoSource !== null && (
          <span className={`${shared.chip} ${shared.info}`}>{SOURCE_TEXT[videoSource]}</span>
        )}
        {timeChip !== null && (
          <span className={`${shared.chip} ${shared[timeChip.tone]}`}>{timeChip.text}</span>
        )}
        {canSeek && (
          <span className={styles.cardHint}>문제 구간을 누르면 그 장면부터 재생돼요</span>
        )}
      </header>

      <div className={styles.videoBody}>
        {showPlayer && (
          <div className={styles.playerCol}>
            {hasVideo && failed && (
              <div className={`${styles.noVideo} ${styles.videoFailed}`} role="alert">
                <p>영상을 불러오지 못했어요.</p>
                <button type="button" className={shared.outline} onClick={retry}>
                  다시 불러오기
                </button>
              </div>
            )}
            {canSeek && (
              <video
                ref={videoRef ?? undefined}
                className={styles.player}
                // 서버의 다시 보기 주소는 부를 때마다 새 1시간짜리 주소로 넘겨줌(302) → 뒤에 reload를 붙여 브라우저가 다시 부르게 함
                // (srcVersion을 0으로 되돌리지 않는 이유: 주소가 예전 것과 같아지면 브라우저가 다시 부르지 않음)
                src={
                  srcVersion === 0
                    ? videoDownloadUrl(videoId)
                    : `${videoDownloadUrl(videoId)}?reload=${srcVersion}`
                }
                controls
                preload="metadata"
                aria-label={`${header.attemptNo}회차 발표 영상`}
                onTimeUpdate={(event) => setCurrentSec(event.currentTarget.currentTime)}
                onPlay={() => setHasMoved(true)}
                onSeeked={() => setHasMoved(true)}
                // 리포트를 오래 띄워 두면 주소가 만료돼 이동·재생이 실패함 → 새 주소를 받고 보던 위치로 돌아감
                onError={(event) => {
                  if (failures >= MAX_RELOADS) {
                    onFailedChange(true);
                    return;
                  }
                  const video = event.currentTarget;
                  // 이미 다시 받는 중에 또 실패하면 처음 기억한 곳을 그대로 둠 (새 영상은 0초라 덮어쓰면 처음으로 돌아감)
                  resumeRef.current ??= {
                    atSec: video.currentTime || currentSec,
                    play: !video.paused, // 에러가 나도 paused는 그대로라 재생 중이었는지 알 수 있음
                  };
                  setFailures((count) => count + 1);
                  setSrcVersion((version) => version + 1);
                }}
                onLoadedMetadata={(event) => {
                  const resume = resumeRef.current;
                  if (resume === null) return;
                  const video = event.currentTarget;
                  video.currentTime = resume.atSec;
                  // 재생 중이었으면 이어서 재생. 브라우저가 막아도 위치는 옮겨져 있음
                  if (resume.play) void video.play().catch(() => undefined);
                  resumeRef.current = null;
                }}
                // 재생할 수 있게 됨 = 새 주소가 잘 됨 → 실패 횟수를 0부터 다시 셈
                onCanPlay={() => {
                  if (failures !== 0) setFailures(0);
                }}
              />
            )}
            {!hasVideo && (
              <div className={styles.noVideo}>
                엔진 화면에서 가져온 회차라 여기서 다시 볼 영상이 없어요.
              </div>
            )}
          </div>
        )}

        <div
          ref={problemsRef}
          className={styles.problems}
          style={
            selectedSlide !== null && lockedHeight !== null
              ? { minHeight: lockedHeight }
              : undefined
          }
        >
          <div className={styles.problemsHeadRow}>
            <strong className={styles.problemsHead}>
              {selectedSlide === null
                ? `문제 구간 ${problems.length}곳`
                : `${selectedSlide.page ?? '?'}장 문제 구간 ${shown.length}곳`}
            </strong>
            {selectedSlide !== null && (
              <button type="button" className={styles.showAll} onClick={clearSlide}>
                전체 보기
              </button>
            )}
          </div>
          {shown.length === 0 ? (
            <p className={styles.empty}>짚을 구간이 없어요.</p>
          ) : (
            // 영상 옆에서는 목록이 영상 높이를 넘으면 목록 안에서 스크롤 (구간이 수십 곳이어도 화면이 길어지지 않게, 수정사항 #26).
            // 내보내기(영상 없음)에서는 다 펼침
            <ol
              ref={listRef}
              className={`${styles.problemList} ${showPlayer ? styles.problemListScroll : ''}`}
              tabIndex={showPlayer ? 0 : undefined}
              aria-label={
                selectedSlide === null
                  ? `문제 구간 ${problems.length}곳`
                  : `${selectedSlide.page ?? '?'}장 문제 구간 ${shown.length}곳`
              }
            >
              {shown.map((problem, index) => {
                const { startSec } = problem;
                const chip = chipOf(problem);
                return (
                  <li key={`${startSec}-${index}`}>
                    <button
                      type="button"
                      className={styles.problem}
                      aria-current={isPlaying(problem) || undefined}
                      disabled={!canSeek || startSec === null}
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

      {slideTimeline !== null && (
        <SlideSpeed timeline={slideTimeline} selectedOrder={selectedOrder} onSelect={selectSlide} />
      )}
    </section>
  );
}
