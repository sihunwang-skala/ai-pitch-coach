// layouts/PublicLayout.tsx — 로그인 전 화면의 틀 (랜딩 · 로그인 · 회원가입 · 요금)
// 헤더(피그마 v3-C): 가운데 메뉴 [사용 방법 · 기능 · 요금], 오른쪽 [로그인][무료로 시작]
// '사용 방법' · '기능'은 랜딩의 그 칸으로 (주소 끝 #how · #features → LandingPage가 내려 줌)
// '무료로 시작'은 로그인으로 (계정 5개 고정 · 회원가입 없음, 11/17 결정). 랜딩의 같은 버튼도 같음
import { Link, NavLink, Outlet } from 'react-router';
import { Layout } from '@/components';
import { paths } from '@/paths';
import styles from './PublicLayout.module.css';

export function PublicLayout() {
  return (
    <Layout
      homeTo={paths.landing()}
      nav={
        <nav className={styles.nav} aria-label="소개">
          <Link className={styles.navLink} to={{ pathname: paths.landing(), hash: '#how' }}>
            사용 방법
          </Link>
          <Link className={styles.navLink} to={{ pathname: paths.landing(), hash: '#features' }}>
            기능
          </Link>
          <NavLink
            className={({ isActive }) => `${styles.navLink} ${isActive ? styles.navOn : ''}`}
            to={paths.pricing()}
          >
            요금
          </NavLink>
        </nav>
      }
      actions={
        <>
          <Link className={styles.link} to={paths.login()}>
            로그인
          </Link>
          <Link className={styles.cta} to={paths.login()}>
            무료로 시작
          </Link>
        </>
      }
    >
      <Outlet />
    </Layout>
  );
}
