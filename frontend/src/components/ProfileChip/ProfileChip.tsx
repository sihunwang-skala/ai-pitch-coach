// components/ProfileChip/ProfileChip.tsx — 헤더 오른쪽 '나' 동그라미 (누르면 계정 메뉴. 피그마 '계정 메뉴 (‘나’ 아이콘)')
// 메뉴: 이름 · 이메일 · 역할 칩 / 계정 설정 · 알림 설정 · 로그아웃
// 피그마의 요금제 칩과 '요금제 바꾸기'는 넣지 않음 — 계정이 정해져 있고 요금제가 없음
import { Menu } from '@/components/Menu/Menu';
import { MenuItem } from '@/components/Menu/MenuItem';
import styles from './ProfileChip.module.css';

interface ProfileChipProps {
  name: string;
  role: string;
  email: string;
  accountSettingsTo?: string; // '계정 설정' 화면 주소. 없으면 그 줄이 꺼진 채로 보임
  onOpenNotificationSettings?: () => void; // '알림 설정' 창 열기. 없으면 그 줄이 꺼진 채로 보임
  onLogout?: () => void; // 없으면 로그아웃 줄이 꺼진 채로 보임
}

export function ProfileChip({
  name,
  role,
  email,
  accountSettingsTo,
  onOpenNotificationSettings,
  onLogout,
}: ProfileChipProps) {
  return (
    <Menu
      triggerClassName={styles.avatar}
      triggerLabel={`내 계정 (${name})`}
      panelClassName={styles.panel}
      label="나"
    >
      <div className={styles.info}>
        <p className={styles.name}>{name}</p>
        <p className={styles.email}>{email}</p>
      </div>
      <div className={styles.chipRow}>
        <span className={styles.chip}>{role}</span>
      </div>
      <hr className={styles.line} />
      <MenuItem to={accountSettingsTo} disabled={accountSettingsTo === undefined}>
        계정 설정
      </MenuItem>
      <MenuItem
        onClick={onOpenNotificationSettings}
        disabled={onOpenNotificationSettings === undefined}
      >
        알림 설정
      </MenuItem>
      <MenuItem tone="danger" disabled={onLogout === undefined} onClick={onLogout}>
        로그아웃
      </MenuItem>
    </Menu>
  );
}
