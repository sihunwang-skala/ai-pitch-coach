// components/Card/Card.tsx — 흰 배경 + 테두리 카드 (제목·오른쪽 버튼 자리는 선택)
import type { ReactNode } from 'react';
import styles from './Card.module.css';

interface CardProps {
  title?: string;
  actions?: ReactNode; // 제목 오른쪽에 놓는 버튼 등
  children: ReactNode;
}

export function Card({ title, actions, children }: CardProps) {
  const hasHeader = title !== undefined || actions !== undefined;

  return (
    <section className={styles.card}>
      {hasHeader && (
        <header className={styles.header}>
          {title !== undefined && <h2 className={styles.title}>{title}</h2>}
          {actions !== undefined && <div className={styles.actions}>{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}
