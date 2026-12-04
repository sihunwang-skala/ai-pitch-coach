// pages/Landing/HeroTour.tsx — 처음 화면 아래 실제 서비스 녹화(홈 → 자료 올리기 → … → 리포트 · 회차 비교를 차례로 눌러 봄)
// 영상 아래 알약 줄이 지금 영상이 어느 화면인지 따라감. 영상은 인트로가 끝나고, 화면에 보일 때만 재생
// 스크롤하면 뒤로 누워 있던 창이 똑바로 섬(CSS 스크롤 연출, 지원하는 브라우저만)
import { useEffect, useRef, useState } from 'react';
import { CLIPS, TOUR_ROUTE, playQuietly, prefersReducedMotion } from './motion';
import styles from './HeroTour.module.css';

function routeIndexAt(seconds: number) {
  let index = 0;
  TOUR_ROUTE.forEach((stop, stopIndex) => {
    if (seconds >= stop.at) index = stopIndex;
  });
  return index;
}

interface Props {
  playing: boolean; // 인트로가 끝났고, 영상 멈추기 버튼을 안 눌렀는지
}

export function HeroTour({ playing }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [current, setCurrent] = useState(0);

  useEffect(() => {
    const video = videoRef.current;
    if (!video || !playing || prefersReducedMotion()) return;
    const observer = new IntersectionObserver(
      ([entry]) => (entry.isIntersecting ? playQuietly(video) : video.pause()),
      { threshold: 0.1 },
    );
    observer.observe(video);
    return () => {
      observer.disconnect();
      video.pause();
    };
  }, [playing]);

  return (
    <div className={styles.tour}>
      <div className={styles.stage}>
        <div className={styles.frame}>
          <div className={styles.bar} aria-hidden="true">
            <i />
            <i />
            <i />
          </div>
          <video
            ref={videoRef}
            className={styles.video}
            src={CLIPS.tour.video}
            poster={CLIPS.tour.poster}
            muted
            loop
            playsInline
            preload="auto"
            aria-label="홈에서 리포트 · 회차 비교까지 메뉴를 차례로 눌러 보는 실제 화면"
            onTimeUpdate={(event) => setCurrent(routeIndexAt(event.currentTarget.currentTime))}
          />
        </div>
      </div>
      <ol className={styles.route} aria-label="영상 속 화면 순서">
        {TOUR_ROUTE.map((stop, index) => (
          <li key={stop.label} className={styles.stop}>
            {/* 화살표는 알약 밖에 — 지금 화면 알약에 같이 안 들어가게 */}
            {index > 0 && (
              <span className={styles.arrow} aria-hidden="true">
                →
              </span>
            )}
            <span
              className={`${styles.pill} ${
                index === current ? styles.pillOn : index < current ? styles.pillDone : ''
              }`}
              aria-current={index === current ? 'step' : undefined}
            >
              {stop.label}
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}
