// components/Button/Button.tsx — 화면 전체에서 쓰는 버튼 (primary / outline / ghost)
import type { ReactNode } from 'react';
import styles from './Button.module.css';

interface ButtonProps {
  variant: 'primary' | 'outline' | 'ghost';
  children: ReactNode;
  disabled?: boolean;
  onClick: () => void;
}

export function Button({ variant, children, disabled = false, onClick }: ButtonProps) {
  return (
    <button
      type="button"
      className={`${styles.button} ${styles[variant]}`}
      disabled={disabled}
      onClick={onClick}
    >
      {children}
    </button>
  );
}
