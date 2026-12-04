// components/PageHero/PageHero.tsx — 화면 배경(짙은 초록 → 흰색 그라데이션 + 유리 Q)과 큰 제목 줄. 본문은 children으로 그 위에 올림
import type { ReactNode } from 'react';
import glassQ from '@/assets/glass-q.png';
import styles from './PageHero.module.css';

interface PageHeroProps {
  title: string;
  subtitle?: string;
  eyebrow?: ReactNode; // 제목 위 작은 줄 (제안 이름 칩 등)
  beforeTitle?: ReactNode; // 제목 바로 왼쪽 (뒤로가기 버튼 등)
  actions?: ReactNode; // 제목 오른쪽 (검색·버튼 등)
  actionsAtBottom?: boolean; // actions를 제목 줄의 아래쪽에 맞춤 (기본은 위쪽)
  below?: ReactNode; // 제목 아래 (단계 줄 등)
  centered?: boolean; // 제목과 본문을 화면 가운데에 (계정 설정처럼 좁은 한 줄 화면)
  children: ReactNode; // 본문 (카드들)
}

export function PageHero({
  title,
  subtitle,
  eyebrow,
  beforeTitle,
  actions,
  actionsAtBottom = false,
  below,
  centered = false,
  children,
}: PageHeroProps) {
  return (
    <div className={`${styles.hero} ${centered ? styles.centered : ''}`}>
      <div className={styles.backdrop} aria-hidden="true" />
      <img className={styles.glassQ} src={glassQ} alt="" aria-hidden="true" />

      <div className={styles.head}>
        <div className={styles.titleRow}>
          <div className={styles.titles}>
            {eyebrow}
            <div className={styles.titleLine}>
              {beforeTitle}
              <h1 className={styles.title}>{title}</h1>
            </div>
            {subtitle !== undefined && <p className={styles.subtitle}>{subtitle}</p>}
          </div>
          {actions !== undefined && (
            <div className={`${styles.actions} ${actionsAtBottom ? styles.bottom : ''}`}>
              {actions}
            </div>
          )}
        </div>
        {below}
      </div>

      <div className={styles.body}>{children}</div>
    </div>
  );
}
