// components/TopNav/TopNav.tsx — 헤더 가운데 메뉴 (홈 · 자료 올리기 · … · 리포트). 지금 화면만 흰 알약으로 표시
import { Link } from 'react-router';
import styles from './TopNav.module.css';

export interface NavItem {
  key: string;
  label: string;
  to: string;
  locked?: boolean; // 아직 들어갈 수 없는 메뉴 (예: 발표를 한 번도 안 했을 때의 질의응답 연습)
}

interface TopNavProps {
  current: string; // 지금 보고 있는 메뉴의 key
  items: NavItem[];
  onLockedClick: () => void; // 잠긴 메뉴를 눌렀을 때 (안내 띄우기)
}

export function TopNav({ current, items, onLockedClick }: TopNavProps) {
  return (
    <nav className={styles.nav} aria-label="제안 메뉴">
      {items.map((item) => {
        const isCurrent = item.key === current;

        if (item.locked === true) {
          return (
            <button
              key={item.key}
              type="button"
              className={`${styles.item} ${styles.locked}`}
              aria-disabled="true"
              onClick={onLockedClick}
            >
              {item.label}
            </button>
          );
        }
        return (
          <Link
            key={item.key}
            to={item.to}
            className={`${styles.item} ${isCurrent ? styles.current : ''}`}
            aria-current={isCurrent ? 'page' : undefined}
          >
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
