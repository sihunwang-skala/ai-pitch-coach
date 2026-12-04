// pages/Landing/LandingIntro.tsx — 랜딩 인트로 (팀 시안 v4 그대로): 짙은 청록 바탕에 유리 Q가 그려지고
// '발표 준비, 한 번에. 원큐'가 차례로 뜬 뒤, Q 구멍 안으로 빨려 들어가며 랜딩이 드러남 (약 3.6초)
// 움직임은 requestAnimationFrame으로 SVG 속성을 바꿈. 움직임 줄이기 설정이면 바로 끝냄
// onReveal: 구멍이 충분히 커져 랜딩을 드러낼 때 / onDone: 인트로가 다 사라졌을 때
import { useEffect, useRef } from 'react';
import { prefersReducedMotion } from './motion';
import styles from './LandingIntro.module.css';

const RING_LENGTH = 389.6; // 2π × 반지름 62
const DURATION = 3600;
const STREAK_COUNT = 70;

const clamp = (value: number) => Math.max(0, Math.min(1, value));
const easeOut = (t: number) => 1 - Math.pow(1 - t, 3);
const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const easeBack = (t: number) => 1 + 2.7 * Math.pow(t - 1, 3) + 1.7 * Math.pow(t - 1, 2);

const INTRO_WORDS = ['발표 준비,', '한 번에.', '원큐'];

interface Props {
  onReveal: () => void;
  onDone: () => void;
}

export function LandingIntro({ onReveal, onDone }: Props) {
  const rootRef = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const textRef = useRef<HTMLDivElement>(null);
  // 부모가 다시 그려져 함수가 바뀌어도 애니메이션은 처음 것 하나만 돌게
  const callbacks = useRef({ onReveal, onDone });
  useEffect(() => {
    callbacks.current = { onReveal, onDone };
  });

  useEffect(() => {
    const root = rootRef.current;
    const svg = svgRef.current;
    const text = textRef.current;
    if (!root || !svg || !text) return;
    const find = <T extends Element>(name: string) =>
      svg.querySelector(`[data-part="${name}"]`) as T;
    const backdrop = find<SVGRectElement>('backdrop');
    const maskRect = find<SVGRectElement>('mask');
    const hole = find<SVGCircleElement>('hole');
    const group = find<SVGGElement>('q');
    const ring = find<SVGCircleElement>('ring');
    const tail = find<SVGPolygonElement>('tail');
    const streakBox = find<SVGGElement>('streaks');
    const shines = ['outer', 'inner', 'glint'].map((name) => find<SVGElement>(name));
    const words = [...text.children] as HTMLElement[];

    let revealed = false;
    let fadeTimer = 0;
    const reveal = () => {
      if (revealed) return;
      revealed = true;
      callbacks.current.onReveal();
    };
    const finish = () => {
      reveal();
      root.classList.add(styles.leaving);
      fadeTimer = window.setTimeout(() => callbacks.current.onDone(), 360);
    };

    if (prefersReducedMotion()) {
      finish();
      return () => window.clearTimeout(fadeTimer);
    }

    // 화면 크기에 맞춰 바탕 · Q 위치 · 크기
    const width = window.innerWidth;
    const height = window.innerHeight;
    const cx = width / 2;
    const cy = height * 0.44;
    const base = Math.min(width, height) * 0.0021;
    const end = (Math.hypot(width, height) / 44) * 1.2;
    svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
    [backdrop, maskRect].forEach((rect) => {
      rect.setAttribute('width', String(width));
      rect.setAttribute('height', String(height));
    });
    text.style.top = `${cy + 122 * base + 26}px`;

    // 빨려 들어갈 때 바깥으로 뻗는 빛줄기
    const streaks = Array.from({ length: STREAK_COUNT }, () => {
      const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      streakBox.appendChild(line);
      return {
        line,
        angle: Math.random() * Math.PI * 2,
        offset: Math.random(),
        width: 0.6 + Math.random() * 2.2,
      };
    });

    const setQ = (scale: number, rotate: number) => {
      group.setAttribute('transform', `translate(${cx} ${cy}) rotate(${rotate}) scale(${scale})`);
      hole.setAttribute('cx', String(cx));
      hole.setAttribute('cy', String(cy));
      hole.setAttribute('r', String(44 * scale));
    };

    const shown = [false, false, false];
    const started = performance.now();
    let frameId = 0;

    const frame = (now: number) => {
      const t = now - started;
      ring.setAttribute('stroke-dashoffset', String(RING_LENGTH * (1 - easeOut(clamp(t / 900)))));
      tail.setAttribute('transform', `scale(${easeBack(clamp((t - 600) / 550))})`);
      const shine = String(clamp((t - 800) / 400));
      shines.forEach((element) => element.setAttribute('opacity', shine));
      [900, 1250, 1600].forEach((at, index) => {
        if (t > at && !shown[index]) {
          words[index].classList.add(styles.wordOn);
          shown[index] = true;
        }
      });

      let scale = base * (0.82 + 0.18 * easeOut(clamp(t / 900)));
      let rotate = -8 * (1 - easeOut(clamp(t / 1100)));
      if (t > 1100 && t < 2300) scale *= 1 + 0.03 * Math.sin((t - 1100) / 140);

      const zoom = clamp((t - 2300) / 1300);
      if (zoom > 0) {
        text.classList.add(styles.textOut);
        const k = easeInOut(zoom);
        scale = base * Math.pow(end / base, k);
        rotate = 18 * k;
        streakBox.setAttribute(
          'opacity',
          String(Math.min(1, zoom * 3) * (1 - clamp((zoom - 0.85) / 0.15))),
        );
        const diagonal = Math.hypot(width, height) / 2;
        streaks.forEach((streak) => {
          const p = (streak.offset + zoom * 2.4) % 1;
          const r1 = 44 * scale + p * diagonal * 0.9;
          const length = 20 + p * p * diagonal * 0.5 * k;
          streak.line.setAttribute('x1', String(cx + Math.cos(streak.angle) * r1));
          streak.line.setAttribute('y1', String(cy + Math.sin(streak.angle) * r1));
          streak.line.setAttribute('x2', String(cx + Math.cos(streak.angle) * (r1 + length)));
          streak.line.setAttribute('y2', String(cy + Math.sin(streak.angle) * (r1 + length)));
          streak.line.setAttribute('stroke-width', String(streak.width * (0.5 + k * 1.5)));
          streak.line.setAttribute('stroke-opacity', String(0.25 + 0.6 * p));
        });
        if (zoom > 0.35) reveal();
      }
      setQ(scale, rotate);
      if (t < DURATION) frameId = requestAnimationFrame(frame);
      else finish();
    };
    frameId = requestAnimationFrame(frame);

    return () => {
      cancelAnimationFrame(frameId);
      window.clearTimeout(fadeTimer);
      streaks.forEach((streak) => streak.line.remove());
    };
  }, []);

  return (
    <div ref={rootRef} className={styles.intro} aria-hidden="true">
      <svg ref={svgRef} className={styles.svg}>
        <defs>
          <radialGradient id="landing-intro-bg" cx="50%" cy="50%" r="75%">
            <stop offset="0" className={styles.bg1} />
            <stop offset=".55" className={styles.bg2} />
            <stop offset="1" className={styles.bg3} />
          </radialGradient>
          <linearGradient id="landing-intro-ring" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" className={styles.ring1} />
            <stop offset=".35" className={styles.ring2} />
            <stop offset=".7" className={styles.ring3} />
            <stop offset="1" className={styles.ring4} />
          </linearGradient>
          <linearGradient id="landing-intro-tail" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" className={styles.tail1} />
            <stop offset=".6" className={styles.tail2} />
            <stop offset="1" className={styles.tail3} />
          </linearGradient>
          <filter id="landing-intro-glow" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="6" result="b" />
            <feMerge>
              <feMergeNode in="b" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
          <mask id="landing-intro-hole">
            <rect data-part="mask" fill="#fff" />
            <circle data-part="hole" r="0" fill="#000" />
          </mask>
        </defs>
        <g mask="url(#landing-intro-hole)">
          <rect data-part="backdrop" fill="url(#landing-intro-bg)" />
          <g data-part="streaks" className={styles.streaks} opacity="0" />
        </g>
        <g data-part="q" filter="url(#landing-intro-glow)">
          <circle
            data-part="ring"
            r="62"
            fill="none"
            stroke="url(#landing-intro-ring)"
            strokeWidth="36"
            strokeDasharray={RING_LENGTH}
            strokeDashoffset={RING_LENGTH}
            transform="rotate(-90)"
          />
          <circle data-part="outer" r="80" fill="none" className={styles.outer} opacity="0" />
          <circle data-part="inner" r="44" fill="none" className={styles.inner} opacity="0" />
          <path
            data-part="glint"
            d="M-40 -52 A66 66 0 0 1 30 -60"
            fill="none"
            className={styles.glint}
            opacity="0"
          />
          <polygon
            data-part="tail"
            points="12,18 132,118 58,98"
            fill="url(#landing-intro-tail)"
            transform="scale(0)"
            className={styles.tail}
          />
        </g>
      </svg>
      <div ref={textRef} className={styles.text}>
        {INTRO_WORDS.map((word, index) => (
          <span
            key={word}
            className={`${styles.word} ${index === INTRO_WORDS.length - 1 ? styles.brand : ''}`}
          >
            {word}
          </span>
        ))}
      </div>
    </div>
  );
}
