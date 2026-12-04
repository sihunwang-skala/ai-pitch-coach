// layouts/PublicLayout.tsx — 로그인 전 화면의 틀 (랜딩 · 로그인 · 요금)
// 헤더(피그마 v3-C): 가운데 메뉴 [이용 흐름 · 기능 · 요금], 오른쪽 [로그인][무료로 시작]
// '이용 흐름' · '기능'은 랜딩의 그 칸으로 (주소 끝 #how · #features → LandingPage가 내려 줌)
// '무료로 시작'은 회원가입으로 (피그마 회원가입 프레임 제목이 '무료로 시작하기'). 랜딩의 같은 버튼도 같음
// 회원가입을 닫아 둔 빌드(VITE_SIGNUP_ENABLED=false)에서는 로그인으로 (paths.start)
// 랜딩('/') · 요금에서는 밝은 헤더(팀 시안 v4): 옅은 회색 바탕, 메뉴는 로고 옆, 로그인은 글자, 시작하기는 검정 알약
// 휴대폰(720px 이하) 밝은 헤더에서는 랜딩 칸으로 내려가는 두 메뉴만 숨기고 '요금'은 남김
import { Link, NavLink, Outlet, useLocation } from 'react-router';
import { Layout } from '@/components';
import { paths } from '@/paths';
import styles from './PublicLayout.module.css';

export function PublicLayout() {
  const { pathname } = useLocation();
  const light = pathname === paths.landing() || pathname === paths.pricing();
  const lightClass = light ? styles.light : '';

  return (
    <Layout
      homeTo={paths.landing()}
      light={light}
      nav={
        <nav className={`${styles.nav} ${lightClass}`} aria-label="소개">
          <Link
            className={`${styles.navLink} ${styles.navSection}`}
            to={{ pathname: paths.landing(), hash: '#how' }}
          >
            이용 흐름
          </Link>
          <Link
            className={`${styles.navLink} ${styles.navSection}`}
            to={{ pathname: paths.landing(), hash: '#features' }}
          >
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
        <span className={`${styles.actions} ${lightClass}`}>
          <Link className={styles.link} to={paths.login()}>
            로그인
          </Link>
          <Link className={styles.cta} to={paths.start()}>
            {light ? '시작하기' : '무료로 시작'}
          </Link>
        </span>
      }
    >
      <Outlet />
    </Layout>
  );
}
