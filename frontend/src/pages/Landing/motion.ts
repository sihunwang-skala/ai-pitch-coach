// pages/Landing/motion.ts — 랜딩에 쓰는 실제 서비스 녹화 영상 (팀 시안 v4에서 가져옴, 목 데이터 모드 화면)
// 1920×1200(16:10) mp4 + 같은 이름의 webp 포스터(영상이 뜨기 전 · 움직임 줄이기 설정일 때 보이는 첫 장면)
// 화면이 바뀌면 같은 이름으로 다시 녹화해서 assets/landing/motion에 바꿔 넣음
import compareVideo from '@/assets/landing/motion/compare.mp4';
import comparePoster from '@/assets/landing/motion/compare.webp';
import documentsVideo from '@/assets/landing/motion/documents.mp4';
import documentsPoster from '@/assets/landing/motion/documents.webp';
import liveVideo from '@/assets/landing/motion/live.mp4';
import livePoster from '@/assets/landing/motion/live.webp';
import qaVideo from '@/assets/landing/motion/qa.mp4';
import qaPoster from '@/assets/landing/motion/qa.webp';
import reportVideo from '@/assets/landing/motion/report.mp4';
import reportPoster from '@/assets/landing/motion/report.webp';
import scriptVideo from '@/assets/landing/motion/script.mp4';
import scriptPoster from '@/assets/landing/motion/script.webp';
import tourVideo from '@/assets/landing/motion/tour.mp4';
import tourPoster from '@/assets/landing/motion/tour.webp';

export interface Clip {
  video: string;
  poster: string;
}

export const CLIPS = {
  tour: { video: tourVideo, poster: tourPoster },
  documents: { video: documentsVideo, poster: documentsPoster },
  script: { video: scriptVideo, poster: scriptPoster },
  live: { video: liveVideo, poster: livePoster },
  qa: { video: qaVideo, poster: qaPoster },
  report: { video: reportVideo, poster: reportPoster },
  compare: { video: compareVideo, poster: comparePoster },
} satisfies Record<string, Clip>;

// 처음 화면 영상(tour)이 몇 초에 어느 화면으로 넘어가는지 — 회차 비교(18.8초~)는 리포트 안의 탭이라 '리포트'에 묶음
export const TOUR_ROUTE: { label: string; at: number }[] = [
  { label: '홈', at: 0 },
  { label: '자료 올리기', at: 3.4 },
  { label: '발표 스크립트', at: 6.7 },
  { label: '발표 리허설', at: 10.1 },
  { label: '질의응답 연습', at: 13.6 },
  { label: '리포트', at: 16.8 },
];

// 자동 재생 — 브라우저가 막으면 포스터만 보여 줌
export function playQuietly(video: HTMLVideoElement) {
  video.play()?.catch(() => {});
}

export function prefersReducedMotion() {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
}

// 랜딩은 화면 전체가 아니라 본문 칸(main)이 스크롤됨
export function scrollRootOf(element: Element | null): HTMLElement | null {
  return element?.closest('main') ?? null;
}
