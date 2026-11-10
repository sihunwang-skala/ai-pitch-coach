// components/SplitPane/SplitPane.tsx — 단계 화면의 틀: 왼쪽 입력 패널 + 오른쪽 결과 영역
import type { ReactNode } from 'react';
import styles from './SplitPane.module.css';

interface SplitPaneProps {
  left: ReactNode; // 왼쪽 패널 내용 (단계마다 다름)
  children: ReactNode; // 오른쪽 영역. 보통 PaneBody를 넣음
}

export function SplitPane({ left, children }: SplitPaneProps) {
  return (
    <div className={styles.pane}>
      <aside className={styles.left}>{left}</aside>
      <div className={styles.right}>{children}</div>
    </div>
  );
}
