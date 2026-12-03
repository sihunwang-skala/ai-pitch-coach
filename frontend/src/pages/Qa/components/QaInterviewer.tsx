import { useEffect, useRef } from 'react';
import { REST_POSE, type SpeechPose } from '@/lib/audio/pcmPlayer';
import type { QaPhase } from '../qaSession';
import headMotion from './interviewer-motion.json';
import { INTERVIEWER_ATLAS, PHOTO_HEIGHT, PHOTO_WIDTH } from './interviewerAtlas';
import styles from './QaInterviewer.module.css';

const ASSET_PATH = `${import.meta.env.BASE_URL}interviewer/`;
const POSE_STEPS = 10;
const MOUTH_ROWS = 7; // 우 → 아 → 이 순서의 입모양
const HEAD_MOTION_SCALE = 0.5;

interface InterviewerProps {
  phase: QaPhase;
  countdown: number;
  readSpeechPose: () => SpeechPose;
}

function getRegionStyle(rect: { x: number; y: number; width: number; height: number }) {
  return {
    left: `${(rect.x / PHOTO_WIDTH) * 100}%`,
    top: `${(rect.y / PHOTO_HEIGHT) * 100}%`,
    width: `${(rect.width / PHOTO_WIDTH) * 100}%`,
    height: `${(rect.height / PHOTO_HEIGHT) * 100}%`,
  };
}

function loadPoseImage(name: string) {
  const image = new Image();
  image.decoding = 'async';
  image.src = ASSET_PATH + name;
  return image;
}

// 인접한 눈·입 사진을 섞는다. 투명한 바깥 가장자리는 원본 피부와 자연스럽게 이어진다.
function paintPose(
  context: CanvasRenderingContext2D,
  atlas: HTMLImageElement,
  amount: number,
  rowPosition = 0,
  rows = 1,
) {
  const { width, height } = context.canvas;
  context.clearRect(0, 0, width, height);
  if (amount < 0.006 || !atlas.complete || !atlas.naturalWidth) return;
  const position = Math.min(1, amount) * (POSE_STEPS - 1);
  const lower = Math.floor(position);
  const fraction = position - lower;
  const tileWidth = atlas.naturalWidth / POSE_STEPS;
  const tileHeight = atlas.naturalHeight / rows;
  const firstRow = Math.floor(rowPosition);
  const rowFraction = rowPosition - firstRow;
  context.globalCompositeOperation = 'lighter';
  for (let row = firstRow; row <= Math.min(firstRow + 1, rows - 1); row++) {
    const rowWeight = row === firstRow ? 1 - rowFraction : rowFraction;
    for (let step = lower; step <= Math.min(lower + 1, POSE_STEPS - 1); step++) {
      const weight = rowWeight * (step === lower ? 1 - fraction : fraction);
      if (weight < 0.001) continue;
      context.globalAlpha = weight;
      context.drawImage(
        atlas,
        step * tileWidth,
        row * tileHeight,
        tileWidth,
        tileHeight,
        0,
        0,
        width,
        height,
      );
    }
  }
  context.globalAlpha = 1;
}

// 행렬의 원점은 사진 왼쪽 위다. 첫 장의 자세를 정면으로 삼고 이동량만 화면 비율로 바꾼다.
function getHeadTransform(elapsedMs: number) {
  const { frames, fps } = headMotion;
  const position = ((elapsedMs / 1000) * fps) % frames.length;
  const index = Math.floor(position);
  const next = frames[(index + 1) % frames.length];
  const weight = position - index;
  const [a, b, c, d, x, y] = frames[index].map((value, axis) => {
    const interpolated = value + weight * (next[axis] - value);
    return (interpolated - frames[0][axis]) * HEAD_MOTION_SCALE;
  });
  return `translate(${(x / PHOTO_WIDTH) * 100}%, ${(y / PHOTO_HEIGHT) * 100}%) matrix(${1 + a}, ${b}, ${c}, ${1 + d}, 0, 0)`;
}

export function QaInterviewer({ phase, countdown, readSpeechPose }: InterviewerProps) {
  const headRef = useRef<HTMLDivElement>(null);
  const eyesRef = useRef<HTMLCanvasElement>(null);
  const mouthRef = useRef<HTMLCanvasElement>(null);
  const phaseRef = useRef(phase);

  useEffect(() => {
    phaseRef.current = phase;
  }, [phase]);

  useEffect(() => {
    const head = headRef.current;
    const eyes = eyesRef.current?.getContext('2d');
    const mouth = mouthRef.current?.getContext('2d');
    if (!head || !eyes || !mouth) return;

    const motionPreference = window.matchMedia('(prefers-reduced-motion: reduce)');
    const eyeAtlas = loadPoseImage('eyes.webp');
    const mouthAtlas = loadPoseImage('mouth.webp');
    const startedAt = performance.now();
    let blinkAt = startedAt + 1500 + Math.random() * 1300;
    let lastDrawAt = startedAt;
    let frame = 0;
    let open = 0;
    let round = 0;
    let wide = 0;
    let previousBlink = 0;

    const draw = (now: number) => {
      frame = requestAnimationFrame(draw);
      if (now - lastDrawAt < 1000 / 40) return;
      const elapsedSec = Math.min(0.1, (now - lastDrawAt) / 1000);
      lastDrawAt = now;
      const isAsking = phaseRef.current === 'asking';
      const pose = isAsking ? readSpeechPose() : REST_POSE;
      const mix = 1 - Math.exp(-elapsedSec / 0.035);
      const jawMix = pose.open < open ? 1 - Math.exp(-elapsedSec / 0.022) : mix;
      const previousOpen = open;
      open = isAsking ? open + (pose.open - open) * jawMix : 0;
      round += (pose.round - round) * mix;
      wide += (pose.wide - wide) * mix;
      if (open >= 0.006 || previousOpen >= 0.006) {
        const row = ((MOUTH_ROWS - 1) / 2) * (1 + Math.max(-1, Math.min(1, wide - round)));
        paintPose(mouth, mouthAtlas, open, row, MOUTH_ROWS);
      }

      // 동작 줄이기를 켜도 현재 질문을 읽는 입술은 음성과 계속 맞춘다.
      head.style.transform = motionPreference.matches ? '' : getHeadTransform(now - startedAt);
      const blinkMs = now - blinkAt;
      const blink =
        motionPreference.matches || blinkMs < 0
          ? 0
          : Math.max(0, Math.min(blinkMs / 72, (200 - blinkMs) / 128));
      if (blinkMs > 200) blinkAt = now + 2300 + Math.random() * 3300;
      if (blink || previousBlink) paintPose(eyes, eyeAtlas, blink);
      previousBlink = blink;
    };

    frame = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(frame);
      eyes.clearRect(0, 0, eyes.canvas.width, eyes.canvas.height);
      mouth.clearRect(0, 0, mouth.canvas.width, mouth.canvas.height);
      head.style.transform = '';
    };
  }, [readSpeechPose]);

  return (
    <div className={styles.shot}>
      <img
        className={styles.photo}
        src={ASSET_PATH + 'portrait.jpg'}
        alt="정면을 바라보는 정장 차림의 AI 평가위원"
      />
      <div className={styles.head} ref={headRef} aria-hidden="true">
        <img className={styles.photo} src={ASSET_PATH + 'portrait.jpg'} alt="" />
        <canvas
          ref={eyesRef}
          data-feature="eyes"
          className={styles.patch}
          width={INTERVIEWER_ATLAS.eyes.width}
          height={INTERVIEWER_ATLAS.eyes.height}
          style={getRegionStyle(INTERVIEWER_ATLAS.eyes)}
        />
        <canvas
          ref={mouthRef}
          data-feature="lips"
          className={styles.patch}
          width={INTERVIEWER_ATLAS.mouth.width}
          height={INTERVIEWER_ATLAS.mouth.height}
          style={getRegionStyle(INTERVIEWER_ATLAS.mouth)}
        />
      </div>
      {phase === 'counting' && (
        <span className={styles.countdown} role="timer" aria-live="polite">
          {countdown}
        </span>
      )}
    </div>
  );
}
