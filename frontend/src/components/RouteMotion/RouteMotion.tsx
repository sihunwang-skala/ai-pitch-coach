// components/RouteMotion/RouteMotion.tsx — 화면을 옮길 때 본문이 살짝 떠오르며 나타남 (12/4 인서 님)
// 주소(pathname)가 바뀔 때마다 감싼 칸에 짧은 움직임을 줌. 다시 그리지(remount) 않아서 화면 상태는 그대로
// 같은 화면 안에서 회차·조건만 바꾸는 것(쿼리)은 움직이지 않음. '동작 줄이기'를 켰으면 움직이지 않음
// 오른쪽 아래 AI 코치(고정 위치)는 이 칸 밖에 둬야 함 — 움직이는 동안 고정 위치가 이 칸을 기준으로 바뀌어서
import { useLayoutEffect, useRef, type ReactNode } from 'react';
import { useLocation } from 'react-router';
import styles from './RouteMotion.module.css';

const KEYFRAMES: Keyframe[] = [
  { opacity: 0, transform: 'translateY(8px)' },
  { opacity: 1, transform: 'none' },
];

export function RouteMotion({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const { pathname } = useLocation();

  useLayoutEffect(() => {
    const element = ref.current;
    if (element === null || typeof element.animate !== 'function') return;
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
    const animation = element.animate(KEYFRAMES, {
      duration: 240,
      easing: 'cubic-bezier(0.2, 0.8, 0.2, 1)',
    });
    return () => animation.cancel();
  }, [pathname]);

  return (
    <div ref={ref} className={styles.motion}>
      {children}
    </div>
  );
}
