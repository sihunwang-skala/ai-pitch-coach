// components/ProfileChip/ProfileChip.tsx — 헤더 오른쪽 프로필 (누르면 내 정보·로그아웃 메뉴)
import { Menu } from '@/components/Menu/Menu';
import { MenuItem } from '@/components/Menu/MenuItem';
import styles from './ProfileChip.module.css';

interface ProfileChipProps {
  name: string;
  role: string;
  email: string;
}

export function ProfileChip({ name, role, email }: ProfileChipProps) {
  return (
    <Menu
      triggerClassName={styles.chip}
      label={
        <>
          <span className={styles.avatar} aria-hidden="true">
            {name.slice(0, 1)}
          </span>
          <span className={styles.who}>
            <span className={styles.name}>{name}</span>
            <span className={styles.role}>{role}</span>
          </span>
          <span aria-hidden="true">⌄</span>
        </>
      }
    >
      <div className={styles.info}>
        <p className={styles.infoName}>{name}</p>
        <p className={styles.infoSub}>
          {email} · {role}
        </p>
      </div>
      {/* 로그인이 생기면 연결 (중간점검 이후) */}
      <MenuItem disabled>내 정보</MenuItem>
      <MenuItem tone="danger" disabled>
        로그아웃
      </MenuItem>
    </Menu>
  );
}
