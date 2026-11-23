// pages/Report/components/FirstFixCard.tsx — 리포트 맨 위 "먼저 고칠 것" 카드 (피그마 v4 section.card.insight)
import shared from '@/pages/Rehearsal/shared.module.css';
import type { FirstFix } from '../reportRules';
import styles from '../ReportPage.module.css';

interface FirstFixCardProps {
  fix: FirstFix;
  hasVideo: boolean; // false면(엔진에서 가져온 회차, 영상을 끝내 못 불러옴) 옮길 영상이 없어서 "그 장면 보기"를 숨김
  onSeek: (sec: number) => void; // 영상의 그 시각으로 이동
}

export function FirstFixCard({ fix, hasVideo, onSeek }: FirstFixCardProps) {
  const { startSec } = fix;
  return (
    <section className={styles.card}>
      <span className={`${shared.chip} ${shared.bad}`}>먼저 고칠 것</span>
      <h2 className={styles.insightTitle}>{fix.title}</h2>
      {fix.description !== null && <p className={styles.insightText}>{fix.description}</p>}
      {hasVideo && startSec !== null && (
        <div className={shared.actions}>
          <button type="button" className={shared.primary} onClick={() => onSeek(startSec)}>
            그 장면 보기
          </button>
        </div>
      )}
    </section>
  );
}
