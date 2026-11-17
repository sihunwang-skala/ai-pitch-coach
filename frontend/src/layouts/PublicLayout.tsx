// layouts/PublicLayout.tsx — 로그인 전 화면의 틀 (랜딩 · 로그인 · 회원가입 · 요금). 헤더에 로고와 로그인 링크만
import { Link, Outlet } from 'react-router';
import { Layout } from '@/components';
import { paths } from '@/paths';
import styles from './PublicLayout.module.css';

export function PublicLayout() {
  return (
    <Layout
      homeTo={paths.landing()}
      actions={
        <>
          <Link className={styles.link} to={paths.pricing()}>
            요금
          </Link>
          <Link className={styles.link} to={paths.login()}>
            로그인
          </Link>
          <Link className={styles.cta} to={paths.signup()}>
            무료로 시작
          </Link>
        </>
      }
    >
      <Outlet />
    </Layout>
  );
}
