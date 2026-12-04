// pages/Landing/ZoomClip.tsx — 녹화 영상의 한 부분만 확대해서 정해진 구간을 되풀이 (팀 시안 v4 '기능' 카드)
// x · y · width · height: 영상 전체를 1로 본 잘라 낼 자리, from · to: 되풀이할 구간(초)
// 칸에 보일 때만 불러와 재생. 움직임 줄이기 설정이면 구간 첫 장면에 멈춰 있고, 영상 멈추기 버튼을 누르면 그 자리에 멈춤
import { type CSSProperties, useEffect, useRef } from 'react';
import { type Clip, playQuietly, prefersReducedMotion } from './motion';
import styles from './ZoomClip.module.css';

interface Props {
  clip: Clip;
  x: number;
  y: number;
  width: number;
  height: number;
  from: number;
  to: number;
  label: string;
  paused: boolean; // 영상 멈추기 버튼을 눌렀는지
}

export function ZoomClip({ clip, x, y, width, height, from, to, label, paused }: Props) {
  const boxRef = useRef<HTMLDivElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    const box = boxRef.current;
    const video = videoRef.current;
    if (!box || !video) return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting || paused) return video.pause();
        if (!video.src) video.src = clip.video;
        if (!prefersReducedMotion()) playQuietly(video);
      },
      { threshold: 0.25 },
    );
    observer.observe(box);
    return () => observer.disconnect();
  }, [clip.video, paused]);

  // 영상은 16:10 — 잘라 낸 칸 비율도 거기에 맞춤
  const boxStyle = { aspectRatio: `${width * 16} / ${height * 10}` } as CSSProperties;
  const videoStyle = {
    width: `${100 / width}%`,
    height: `${100 / height}%`,
    left: `${(-x / width) * 100}%`,
    top: `${(-y / height) * 100}%`,
  } as CSSProperties;

  return (
    <div ref={boxRef} className={styles.zoom} style={boxStyle}>
      <video
        ref={videoRef}
        className={styles.video}
        style={videoStyle}
        poster={clip.poster}
        muted
        playsInline
        preload="none"
        aria-label={label}
        onLoadedMetadata={(event) => {
          event.currentTarget.currentTime = from;
        }}
        onTimeUpdate={(event) => {
          const video = event.currentTarget;
          if (video.currentTime >= to || video.currentTime < from - 0.5) video.currentTime = from;
        }}
      />
    </div>
  );
}
