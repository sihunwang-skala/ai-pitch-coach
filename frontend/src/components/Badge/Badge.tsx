// components/Badge/Badge.tsx — level로만 색을 정하는 배지
import type { BadgeLevel } from '@/types/api';
import styles from './Badge.module.css';

interface BadgeProps {
  level: BadgeLevel | null; // null이면 회색 (판단 보류·준비 중)
  text: string;
}

const LEVEL_CLASS: Record<BadgeLevel, string> = {
  GOOD: styles.good,
  WARN: styles.warn,
  BAD: styles.bad,
};

export function Badge({ level, text }: BadgeProps) {
  const levelClass = level ? LEVEL_CLASS[level] : styles.neutral;

  return <span className={`${styles.badge} ${levelClass}`}>{text}</span>;
}
