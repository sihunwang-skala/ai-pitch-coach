// components/TopNav/TopNav.tsx — 헤더 가운데 메뉴 (홈 · 자료 올리기 · … · 리포트). 지금 화면만 흰 알약으로 표시
import { Link } from 'react-router';
import styles from './TopNav.module.css';

export interface NavItem {
  key: string;
  label: string;
  to: string;
  // 아직 쓸 수 없는 메뉴면 그 이유 (예: 발표를 한 번도 안 했을 때의 질의응답 연습). 자물쇠가 붙고, 마우스를 올리면 이 글이 뜸
  lockedHint?: string;
  // 잠겼을 때 누르면 부름 — 있으면 그 화면으로 가지 않음 (예: 질의응답 연습은 화면 대신 아래 안내, 12/3). 없으면 들어가서 그 화면이 안내
  onLockedClick?: () => void;
}

interface TopNavProps {
  current: string; // 지금 보고 있는 메뉴의 key
  items: NavItem[];
}

export function TopNav({ current, items }: TopNavProps) {
  return (
    <nav className={styles.nav} aria-label="제안 메뉴">
      {items.map((item) => {
        const isCurrent = item.key === current;
        const isLocked = item.lockedHint !== undefined;
        const hintId = `nav-hint-${item.key}`;

        return (
          <Link
            key={item.key}
            to={item.to}
            className={`${styles.item} ${isCurrent ? styles.current : ''} ${isLocked ? styles.locked : ''}`}
            aria-current={isCurrent ? 'page' : undefined}
            aria-describedby={isLocked ? hintId : undefined}
            onClick={(event) => {
              if (!isLocked || item.onLockedClick === undefined) return;
              event.preventDefault();
              item.onLockedClick();
            }}
          >
            {isLocked && (
              // 자물쇠 (14px)
              <svg viewBox="0 0 14 14" width="14" height="14" fill="none" aria-hidden="true">
                <path
                  d="M4.08333 6.41667V4.66667C4.08333 3.89312 4.39062 3.15125 4.93761 2.60427C5.48459 2.05729 6.22645 1.75 7 1.75C7.77355 1.75 8.51541 2.05729 9.06239 2.60427C9.60938 3.15125 9.91667 3.89312 9.91667 4.66667V6.41667M3.5 6.41667H10.5V11.6667H3.5V6.41667Z"
                  stroke="currentColor"
                  strokeWidth="1.16667"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            )}
            {item.label}
            {isLocked && (
              <span id={hintId} role="tooltip" className={styles.hint}>
                {item.lockedHint}
              </span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}
