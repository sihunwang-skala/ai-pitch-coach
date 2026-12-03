// components/Skeleton/SkeletonCard.tsx — '불러오는 중' 회색 자리의 흰 카드 하나 (발표 리포트 '불러오는 중'과 같은 방식)
// 진짜 카드와 같은 흰 바탕 · 모서리 · 그림자에, 제목 줄과 글 줄을 회색 막대로. 큰 칸(영상·그래프 자리)은 block으로
// 막대의 색과 움직임은 styles/skeleton.module.css. 화면마다 카드 배치는 쓰는 쪽에서 (회색 자리가 진짜 화면과 같은 자리에 오게)
import type { CSSProperties } from 'react';
import skeleton from '@/styles/skeleton.module.css';
import styles from './SkeletonCard.module.css';

interface SkeletonCardProps {
  lines?: string[]; // 글 줄마다 너비 (예 ['80%', '60%'])
  block?: number; // 큰 회색 칸의 높이(px). 없으면 안 그림
  title?: boolean; // 제목 줄 (기본 있음)
  chips?: number; // 제목 줄 오른쪽 작은 칩 수
  className?: string;
  style?: CSSProperties;
}

export function SkeletonCard({
  lines = ['86%', '64%'],
  block,
  title = true,
  chips = 0,
  className = '',
  style,
}: SkeletonCardProps) {
  return (
    <div className={`${styles.card} ${className}`} style={style} aria-hidden="true">
      {title && (
        <div className={styles.head}>
          <span className={`${skeleton.bone} ${styles.title}`} />
          {Array.from({ length: chips }, (_, key) => (
            <span key={key} className={`${skeleton.bone} ${styles.chip}`} />
          ))}
        </div>
      )}
      {block !== undefined && (
        <span className={`${skeleton.bone} ${styles.block}`} style={{ height: block }} />
      )}
      {lines.map((width, key) => (
        <span key={key} className={`${skeleton.bone} ${styles.line}`} style={{ width }} />
      ))}
    </div>
  );
}

// 회색 막대 하나 (카드 밖 — 탭·단계 줄 같은 곳)
export function SkeletonBar({ width, height }: { width: number | string; height?: number }) {
  return (
    <span
      className={`${skeleton.bone} ${styles.bar}`}
      style={{ width, height }}
      aria-hidden="true"
    />
  );
}
