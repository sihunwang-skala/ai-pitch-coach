// components/SplitPane/SplitPane.tsx — 단계 화면의 틀: 왼쪽 입력 패널 + 오른쪽 결과 영역 (왼쪽 패널은 없어도 됨)
import type { ReactNode } from 'react';
import styles from './SplitPane.module.css';

interface SplitPaneProps {
  left?: ReactNode; // 왼쪽 패널 내용 (단계마다 다름). 안 주면 오른쪽 영역만 화면 전체에 그림
  children: ReactNode; // 오른쪽 영역. 보통 PaneBody를 넣음
}

export function SplitPane({ left, children }: SplitPaneProps) {
  return (
    <div className={styles.pane}>
      {left !== undefined && <aside className={styles.left}>{left}</aside>}
      <div className={styles.right}>{children}</div>
    </div>
  );
}
