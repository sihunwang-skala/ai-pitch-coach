// pages/Compare/components/CoachingPoints.tsx — 다음 회차에서 신경 쓸 점 목록
import styles from './CoachingPoints.module.css';

interface CoachingPointsProps {
  points: string[];
}

export function CoachingPoints({ points }: CoachingPointsProps) {
  if (points.length === 0) return <p className={styles.empty}>아직 코칭 포인트가 없어요</p>;

  return (
    <ol className={styles.list}>
      {points.map((point, index) => (
        // 문구가 고정된 목록이라 순서를 key로 씀
        <li key={index} className={styles.item}>
          <span className={styles.num}>{index + 1}</span>
          {point}
        </li>
      ))}
    </ol>
  );
}
