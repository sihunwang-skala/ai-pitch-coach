// pages/Qa/components/QaOrb.tsx — 질의응답 연습 화면 가운데의 동그라미 (피그마 v4 'figure.voice-orb')
// 예전의 큰 시계와 소리 막대 자리. AI가 질문을 읽는 동안에는 동그라미의 가장자리 여기저기가 소리 크기 막대처럼 길쭉하고 둥글게 쿵쿵 튀어나옴
// 색은 바깥에서 정한 --tone을 따름 (QaPage가 지금 묻는 평가위원의 색을 넣음, 없으면 기본 청록). 색이 바뀔 때는 서서히 넘어감
// 지금은 꾸밈 — 진짜 소리 크기에 맞추지는 않음. 나중에 소리 크기를 받으면 AMPLITUDE 자리에 넣으면 됨
import { useEffect, useId, useRef } from 'react';
import styles from './QaOrb.module.css';

// 동그라미가 보여 줄 모습
//  idle: 가만히 / counting: 가운데에 세는 숫자 / speaking: AI가 질문하는 중(가장자리가 쿵쿵 튐) / listening: 내가 답하는 중(아주 살짝 움직임)
export type QaOrbMode = 'idle' | 'counting' | 'speaking' | 'listening';

const SIZE = 200; // 그림판 한 변 (viewBox). 화면 크기는 CSS가 정함
const CENTER = SIZE / 2;
const RADIUS = 62; // 가만히 있을 때의 반지름 (튀어나올 자리를 남겨 둠)
const POINT_COUNT = 144; // 가장자리를 잇는 점의 개수 (많을수록 매끈함)

// 모습마다 가장자리가 얼마나 튀어나오는지 (가장 세게 튈 때 반지름의 몇 배만큼 나오는지). 0이면 완전한 동그라미
const AMPLITUDE: Record<QaOrbMode, number> = {
  idle: 0,
  counting: 0,
  speaking: 0.4,
  listening: 0.04,
};

// 바탕 물결 — 가장자리 전체가 잔잔하게 출렁임. 한 바퀴에 몇 번(waves), 얼마나 빨리(speed), 얼마나 세게(weight)
const WAVES = [
  { waves: 3, speed: 3.4, weight: 0.1 },
  { waves: 5, speed: -5.1, weight: 0.07 },
];

// 혹 — 가장자리의 한 부분만 쿵 하고 튀어나왔다 들어감 (음악의 소리 크기 막대처럼)
// 혹은 8개. angle = 어느 쪽에서 튀는지(도), beat = 얼마나 자주 튀는지, offset = 튀는 때를 서로 어긋나게
// 혹마다 박자가 달라서 여기저기서 번갈아 튐
const LOBES = [
  { angle: 10, beat: 6.2, offset: 0 },
  { angle: 55, beat: 9.4, offset: 2.9 },
  { angle: 100, beat: 8.9, offset: 1.7 },
  { angle: 145, beat: 11.3, offset: 4.4 },
  { angle: 190, beat: 5.3, offset: 3.1 },
  { angle: 235, beat: 9.7, offset: 0.6 },
  { angle: 280, beat: 7.4, offset: 2.4 },
  { angle: 325, beat: 10.6, offset: 5.2 },
];
const LOBE_WIDTH = 0.17; // 혹 하나의 너비 (라디안). 작을수록 좁고 길쭉하게 튐
const LOBE_DRIFT = 0.35; // 혹들이 천천히 도는 빠르기 — 늘 같은 자리에서만 튀지 않게

// 두 각도의 차이를 -π ~ π 사이로 (359도와 1도는 2도 차이)
function getAngleGap(a: number, b: number): number {
  let gap = a - b;
  while (gap > Math.PI) gap -= Math.PI * 2;
  while (gap < -Math.PI) gap += Math.PI * 2;
  return gap;
}

// 어느 방향(angle)의 가장자리가 지금(seconds) 얼마나 튀어나와 있는지. 0이면 제자리, 1이면 가장 많이
function getBump(angle: number, seconds: number): number {
  let bump = 0;
  for (const wave of WAVES) {
    bump += wave.weight * Math.sin(wave.waves * angle + wave.speed * seconds);
  }
  for (const lobe of LOBES) {
    // 박자: sin을 여러 번 곱해서, 천천히 오르내리지 않고 쿵 하고 튀었다가 금방 가라앉게 함
    const pulse = Math.max(0, Math.sin(lobe.beat * seconds + lobe.offset)) ** 4;
    // 혹의 가운데에서 멀어질수록 0에 가까워짐 — 끝이 둥근 종 모양. 너비가 좁아서 길쭉한 손가락처럼 나옴
    const center = (lobe.angle * Math.PI) / 180 + LOBE_DRIFT * seconds;
    const gap = getAngleGap(angle, center);
    bump += pulse * Math.exp(-((gap / LOBE_WIDTH) ** 2));
  }
  return bump;
}

// 지금 시각(seconds)과 튀는 정도(amplitude)로 가장자리 선(path의 d)을 만듦
// 점들을 곡선으로 이음. 점을 촘촘히(144개) 찍어서 좁은 혹도 모양이 뭉개지지 않음
function getBlobPath(seconds: number, amplitude: number): string {
  // 전체도 박자에 맞춰 살짝 커졌다 작아짐 (쿵 할 때 동그라미가 같이 부풂)
  const beat = Math.max(0, Math.sin(7.1 * seconds)) ** 6;
  const size = RADIUS * (1 + amplitude * 0.12 * beat);
  const points: { x: number; y: number }[] = [];
  for (let index = 0; index < POINT_COUNT; index += 1) {
    const angle = (Math.PI * 2 * index) / POINT_COUNT;
    const radius = size * (1 + amplitude * getBump(angle, seconds));
    points.push({ x: CENTER + radius * Math.cos(angle), y: CENTER + radius * Math.sin(angle) });
  }

  // 끝 점 다음은 다시 첫 점 (닫힌 모양)
  const at = (index: number) => points[(index + POINT_COUNT) % POINT_COUNT];
  let path = `M${points[0].x.toFixed(2)} ${points[0].y.toFixed(2)}`;
  for (let index = 0; index < POINT_COUNT; index += 1) {
    const before = at(index - 1);
    const from = at(index);
    const to = at(index + 1);
    const after = at(index + 2);
    // 곡선의 손잡이 둘: 출발점에서는 (앞 점 → 다음 점) 방향으로, 도착점에서는 (출발점 → 그다음 점) 방향으로
    const c1x = from.x + (to.x - before.x) / 6;
    const c1y = from.y + (to.y - before.y) / 6;
    const c2x = to.x - (after.x - from.x) / 6;
    const c2y = to.y - (after.y - from.y) / 6;
    path += ` C${c1x.toFixed(2)} ${c1y.toFixed(2)} ${c2x.toFixed(2)} ${c2y.toFixed(2)} ${to.x.toFixed(2)} ${to.y.toFixed(2)}`;
  }
  return `${path} Z`;
}

const CIRCLE_PATH = getBlobPath(0, 0); // 가만히 있을 때의 모양 (완전한 동그라미)

interface QaOrbProps {
  mode: QaOrbMode;
  countdown?: number; // 세는 숫자 (mode가 counting일 때만 씀)
}

export function QaOrb({ mode, countdown }: QaOrbProps) {
  const pathRef = useRef<SVGPathElement>(null);
  // 그라데이션 id — 화면에 동그라미가 여럿 있어도 겹치지 않게 그릴 때마다 다른 id (#202 리뷰)
  const gradientId = useId();

  // 가장자리를 화면이 그려질 때마다(1초에 약 60번) 조금씩 바꿈
  // 상태(useState)로 하면 그때마다 화면 전체를 다시 그리므로, 선(path)의 d만 직접 바꿈
  useEffect(() => {
    const path = pathRef.current;
    if (path === null) return;
    // 움직임을 줄여 달라고 한 사람에게는 동그라미 그대로
    const reduceMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    const target = reduceMotion ? 0 : AMPLITUDE[mode];

    let frame = 0;
    let amplitude = Number(path.dataset.amplitude ?? 0); // 방금까지의 들쭉날쭉한 정도에서 이어서 (모습이 바뀔 때 툭 끊기지 않게)
    function draw(now: number) {
      // 목표 값으로 조금씩 다가감 → 말하기 시작하면 서서히 일렁이고, 끝나면 서서히 동그라미로 돌아옴
      amplitude += (target - amplitude) * 0.12;
      if (path === null) return;
      path.dataset.amplitude = String(amplitude);
      // 거의 동그라미가 됐고 목표도 0이면 그만 그림 (가만히 있을 때 쉬게)
      if (target === 0 && amplitude < 0.001) {
        path.setAttribute('d', CIRCLE_PATH);
        path.dataset.amplitude = '0';
        return;
      }
      path.setAttribute('d', getBlobPath(now / 1000, amplitude));
      frame = requestAnimationFrame(draw);
    }
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [mode]);

  return (
    <div className={styles.orb}>
      <svg viewBox={`0 0 ${SIZE} ${SIZE}`} className={styles.art} aria-hidden="true">
        <defs>
          {/* 동그라미 색: 왼쪽 위 청록 → 오른쪽 아래 짙은 청록 */}
          <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" className={styles.coreFrom} />
            <stop offset="1" className={styles.coreTo} />
          </linearGradient>
        </defs>
        {/* 옅은 테두리 — 동그라미 바깥 */}
        <circle cx={CENTER} cy={CENTER} r="96" className={styles.ring} />
        {/* 동그라미 — 말할 때 가장자리가 울룩불룩해짐 */}
        <path ref={pathRef} d={CIRCLE_PATH} fill={`url(#${gradientId})`} />
      </svg>
      {/* 3초 세는 숫자 — 바뀔 때마다 읽어 줌 */}
      {mode === 'counting' && (
        <p className={styles.count} role="timer" aria-live="polite">
          {countdown}
        </p>
      )}
    </div>
  );
}
