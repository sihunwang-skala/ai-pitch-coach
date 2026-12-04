// pages/Landing/LandingFooter.tsx — 로그인 전 화면(랜딩 · 요금) 맨 아래 검정 바닥글 (팀 시안 v4)
import styles from './LandingFooter.module.css';

export function LandingFooter() {
  return (
    <footer className={styles.footer}>
      <div className={styles.row}>
        <span>© 2026 원큐</span>
        <span className={styles.links}>
          <span>이용약관</span>
          <span>개인정보 처리방침</span>
          <span>문의</span>
        </span>
      </div>
    </footer>
  );
}
