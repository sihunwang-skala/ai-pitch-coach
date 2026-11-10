// components/Layout/Layout.tsx — 모든 화면을 감싸는 틀 (보라색 헤더 + 콘텐츠 영역)
import type { ReactNode } from 'react';
import styles from './Layout.module.css';

interface LayoutProps {
  children: ReactNode;
  subtitle?: string; // 서비스 이름 아래 한 줄. 제안 안에서는 제안 이름·발주처
  actions?: ReactNode; // 헤더 오른쪽 (내 제안·닫기 등)
  tabs?: ReactNode; // 헤더 아래쪽 단계 탭
}

export function Layout({
  children,
  subtitle = '제안 발표 준비를 한 곳에서',
  actions,
  tabs,
}: LayoutProps) {
  const hasTabs = tabs !== undefined;

  return (
    <div className={styles.layout}>
      <header className={`${styles.header} ${hasTabs ? styles.withTabs : ''}`}>
        <div className={styles.row}>
          <div className={styles.icon} aria-hidden="true">
            ▤
          </div>
          <div className={styles.brand}>
            <p className={styles.title}>제안 준비 AI</p>
            <p className={styles.subtitle}>{subtitle}</p>
          </div>
          {actions !== undefined && <div className={styles.actions}>{actions}</div>}
        </div>
        {tabs}
      </header>
      <main className={styles.main}>{children}</main>
    </div>
  );
}
