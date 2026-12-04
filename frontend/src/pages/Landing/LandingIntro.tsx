// pages/Landing/LandingIntro.tsx — 랜딩 인트로 '흩어진 준비가 한 번에' (약 3.5초)
// 1) 짙은 청록 바탕 여기저기에 따로 하던 준비(자료 정리 · 대본 쓰기 · 리허설 · 예상 질문 · 꼬리질문)가 떠오름
// 2) 다섯 개가 가운데로 빨려 들어가 유리 Q(로고 그림)가 됨, 아래에 '한 번에, 원큐에.'
// 3) Q 구멍 안으로 날아 들어가면 구멍이 화면 전체로 열리며 랜딩이 드러남
// 움직임은 전부 CSS(LandingIntro.module.css). 여기서는 드러낼 때 · 끝날 때만 알려 줌
// 건너뛰기 버튼 · Esc로 바로 끝낼 수 있음. 움직임 줄이기 설정이면 바로 끝냄
import { type CSSProperties, useEffect, useRef } from 'react';
import glassQ from '@/assets/glass-q.png';
import { prefersReducedMotion } from './motion';
import styles from './LandingIntro.module.css';

const REVEAL_AT = 2800; // 구멍이 충분히 열렸을 때 랜딩을 제자리로
const DONE_AT = 3500;

// 따로따로 하던 준비 — x · y는 화면 가운데에서 떨어진 거리(vmin), r은 기울기
const PIECES = [
  { label: '자료 정리', x: -36, y: -20, r: -6 },
  { label: '대본 쓰기', x: 30, y: -27, r: 5 },
  { label: '리허설', x: -32, y: 17, r: 4 },
  { label: '예상 질문', x: 35, y: 10, r: -5 },
  { label: '꼬리질문', x: 3, y: 28, r: 3 },
];

interface Props {
  onReveal: () => void;
  onDone: () => void;
}

export function LandingIntro({ onReveal, onDone }: Props) {
  // 부모가 다시 그려져 함수가 바뀌어도 타이머는 처음 것 하나만
  const callbacks = useRef({ onReveal, onDone });
  useEffect(() => {
    callbacks.current = { onReveal, onDone };
  });
  const skipRef = useRef<() => void>(() => {});

  useEffect(() => {
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      callbacks.current.onReveal();
      callbacks.current.onDone();
    };
    skipRef.current = finish;
    if (prefersReducedMotion()) {
      finish();
      return;
    }
    const revealTimer = window.setTimeout(() => callbacks.current.onReveal(), REVEAL_AT);
    const doneTimer = window.setTimeout(finish, DONE_AT);
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') finish();
    };
    window.addEventListener('keydown', onKey);
    return () => {
      finished = true;
      window.clearTimeout(revealTimer);
      window.clearTimeout(doneTimer);
      window.removeEventListener('keydown', onKey);
    };
  }, []);

  return (
    <div className={styles.intro}>
      <div className={styles.backdrop} aria-hidden="true" />
      <div className={styles.scene} aria-hidden="true">
        {PIECES.map((piece, index) => (
          <span
            key={piece.label}
            className={`${styles.piece} ${piece.label === '꼬리질문' ? styles.pieceKey : ''}`}
            style={
              {
                '--x': `${piece.x}vmin`,
                '--y': `${piece.y}vmin`,
                '--r': `${piece.r}deg`,
                '--i': index,
              } as CSSProperties
            }
          >
            {piece.label}
          </span>
        ))}
        <img className={styles.q} src={glassQ} alt="" />
        <p className={styles.words}>
          <span>한 번에,</span> <span className={styles.brand}>원큐에.</span>
        </p>
      </div>
      <button type="button" className={styles.skip} onClick={() => skipRef.current()}>
        건너뛰기
      </button>
    </div>
  );
}
