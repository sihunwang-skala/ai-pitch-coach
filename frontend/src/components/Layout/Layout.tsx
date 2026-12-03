// components/Layout/Layout.tsx — 모든 화면을 감싸는 틀 (위에 고정된 짙은 초록 헤더 + 콘텐츠 영역)
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import glassQ from '@/assets/glass-q.png';
import styles from './Layout.module.css';

interface LayoutProps {
  children: ReactNode;
  homeTo: string; // 로고를 눌렀을 때 갈 주소
  nav?: ReactNode; // 헤더 가운데 메뉴 (제안 안에서만)
  actions?: ReactNode; // 헤더 오른쪽 (알림·프로필 등)
  tabs?: ReactNode; // 헤더 아래쪽 줄 (지금은 쓰는 화면 없음)
}

export function Layout({ children, homeTo, nav, actions, tabs }: LayoutProps) {
  return (
    <div className={styles.layout}>
      <header className={styles.header}>
        <div className={styles.row}>
          <Link className={styles.logo} to={homeTo}>
            <span className={styles.mark} aria-hidden="true">
              <img className={styles.markImage} src={glassQ} alt="" />
            </span>
            원큐
          </Link>
          <div className={styles.nav}>{nav}</div>
          <div className={styles.actions}>{actions}</div>
        </div>
        {tabs}
      </header>
      <main className={styles.main}>{children}</main>
    </div>
  );
}
