// components/SplitPane/PaneBody.tsx — 오른쪽 영역의 본문 + 아래 고정 줄(설명·버튼)
import type { ReactNode } from 'react';
import styles from './SplitPane.module.css';

interface PaneBodyProps {
  children: ReactNode;
  footer?: ReactNode; // 아래 줄에 놓는 설명·버튼
}

export function PaneBody({ children, footer }: PaneBodyProps) {
  return (
    <>
      <div className={styles.content}>{children}</div>
      {footer !== undefined && <footer className={styles.footer}>{footer}</footer>}
    </>
  );
}
