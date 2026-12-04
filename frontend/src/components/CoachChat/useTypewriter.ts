// components/CoachChat/useTypewriter.ts — 코치 답 글을 한 글자씩 써 보이기 (12/4 QA 7번)
// 움직임을 줄인 환경(prefers-reduced-motion)이면 바로 다 보여 줌
import { useEffect, useRef, useState } from 'react';
import { TYPE_TICK_MS, typeStep } from './coachRules';

function prefersReducedMotion(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
}

// 보여 줄 글자 수. enabled가 아니면 처음부터 다. 다 쓰면 onDone을 한 번 부름
export function useTypewriter(text: string, enabled: boolean, onDone: () => void): number {
  const [reduce] = useState(prefersReducedMotion);
  const animate = enabled && !reduce;
  const [shown, setShown] = useState(animate ? 0 : text.length);
  const doneRef = useRef(onDone);
  useEffect(() => {
    doneRef.current = onDone;
  });

  useEffect(() => {
    if (!enabled) return;
    if (!animate || shown >= text.length) {
      doneRef.current();
      return;
    }
    const timer = setTimeout(
      () => setShown((count) => Math.min(text.length, count + typeStep(text.length))),
      TYPE_TICK_MS,
    );
    return () => clearTimeout(timer);
  }, [enabled, animate, shown, text.length]);

  return animate ? shown : text.length;
}
