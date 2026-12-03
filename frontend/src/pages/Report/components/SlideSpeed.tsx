// pages/Report/components/SlideSpeed.tsx — 장별 시간 · 말 빠르기 (피그마 v5 영상 다시 보기 아래 div.slide-speed)
// 칸 하나 = 한 장. 칸 너비 = 그 장에 쓴 시간, 칸 안 막대 높이 = 5초마다 말 빠르기(주황 = 기준보다 빠름)
// 고칠 점이 있는 장은 칸 전체가 주황. 칸을 누르면 그 장을 골라 위 문제 구간을 그 장 것만 보여 줌 (12/4 인서 님),
// 고른 칸을 다시 누르면 전체로. 고를 때 영상이 있으면 그 장 시작부터 재생 (VideoReview가 처리)
import type { ReportSlideSpan, ReportSlideTimeline } from '@/types/api';
import { formatClock, formatDuration } from '@/utils/duration';
import styles from './SlideSpeed.module.css';

interface SlideSpeedProps {
  timeline: ReportSlideTimeline;
  selectedOrder: number | null; // 고른 장 칸 (ReportSlideSpan.order). 안 골랐으면 null
  onSelect: (slide: ReportSlideSpan) => void;
}

const MAX_BAR_SPM = 450; // 막대 높이 100% = 분당 450음절 (엔진이 말이 빠르다고 보는 최대치 fast_abs_max)

// 칸 아래 장 번호. 영상에서 장을 찾았는데 몇 쪽인지 모르면 "?"
function pageLabel(slide: ReportSlideSpan): string {
  return slide.page === null ? '?' : String(slide.page);
}

// 칸에 마우스를 올리면 보이는 설명, 화면 읽기 도구가 읽는 이름
function describe(slide: ReportSlideSpan): string {
  if (slide.skipped) return `${pageLabel(slide)}장 · 말하지 않고 넘어감`;
  return [
    slide.page === null ? '몇 장인지 모르는 구간' : `${slide.page}장`,
    slide.title,
    slide.durationSec === null ? null : formatDuration(Math.round(slide.durationSec)),
    slide.spm === null ? null : `평균 분당 ${slide.spm}음절`,
    slide.improveCount > 0 ? `고칠 점 ${slide.improveCount}개` : null,
  ]
    .filter((part) => part !== null)
    .join(' · ');
}

export function SlideSpeed({ timeline, selectedOrder, onSelect }: SlideSpeedProps) {
  return (
    <div className={styles.wrap}>
      <ol className={styles.slides}>
        {timeline.slides.map((slide) => {
          const selected = slide.order === selectedOrder;
          const tone = slide.skipped ? styles.skipped : slide.improveCount > 0 ? styles.warn : '';
          return (
            <li
              key={slide.order} // 같은 장으로 돌아가면 page가 겹침
              className={styles.slot}
              // 칸 너비를 쓴 시간에 비례하게 (flex-grow). 건너뛴 장은 최소 너비만
              style={{ flexGrow: slide.skipped ? 0 : (slide.durationSec ?? 0) }}
            >
              <button
                type="button"
                className={`${styles.slide} ${tone} ${selected ? styles.selected : ''}`}
                title={describe(slide)}
                aria-label={describe(slide)}
                aria-pressed={selected}
                onClick={() => onSelect(slide)}
              >
                <span className={styles.speed} aria-hidden="true">
                  {slide.speedBars.map((spm, index) => (
                    <span
                      key={index}
                      className={`${styles.bar} ${spm !== null && spm > timeline.fastSpm ? styles.fast : ''}`}
                      style={{
                        height: spm === null ? 0 : `${Math.min(100, (spm / MAX_BAR_SPM) * 100)}%`,
                      }}
                    />
                  ))}
                </span>
                <span className={styles.label}>{pageLabel(slide)}</span>
              </button>
            </li>
          );
        })}
      </ol>
      {timeline.durationSec !== null && (
        <div className={styles.axis}>
          <span>0:00</span>
          <span>{formatClock(Math.round(timeline.durationSec))}</span>
        </div>
      )}
      <p className={styles.legend}>
        <span className={styles.legendBar} aria-hidden="true" />
        <span className={`${styles.legendBar} ${styles.fast}`} aria-hidden="true" />칸 너비 = 그
        장에 쓴 시간 · 막대 높이 = 말 빠르기 · 주황은 분당 {timeline.fastSpm}음절보다 빠른 구간
        {timeline.estimated && ' · 장 구분은 대본으로 추정했어요'}
      </p>
    </div>
  );
}
