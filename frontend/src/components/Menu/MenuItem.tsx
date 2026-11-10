// components/Menu/MenuItem.tsx — Menu 안의 한 줄 (주소가 있으면 링크, 없으면 버튼)
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import styles from './Menu.module.css';

interface MenuItemProps {
  children: ReactNode;
  to?: string; // 눌렀을 때 갈 주소
  onClick?: () => void;
  tone?: 'default' | 'primary' | 'danger';
  isSelected?: boolean; // 지금 보고 있는 항목
  disabled?: boolean;
}

export function MenuItem({
  children,
  to,
  onClick,
  tone = 'default',
  isSelected = false,
  disabled = false,
}: MenuItemProps) {
  const className = `${styles.item} ${styles[tone]} ${isSelected ? styles.selected : ''}`;

  if (to !== undefined && !disabled) {
    return (
      <Link className={className} to={to} role="menuitem">
        {children}
      </Link>
    );
  }
  return (
    <button
      type="button"
      className={className}
      role="menuitem"
      disabled={disabled}
      onClick={onClick}
    >
      {children}
    </button>
  );
}
