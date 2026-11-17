// layouts/ProposalLayout.tsx — 제안 하나를 연 뒤의 틀 (헤더 + 가운데 메뉴 + 각 화면). 로고를 누르면 내 제안으로 감
import { useEffect, useState } from 'react';
import { Outlet, useLocation, useParams } from 'react-router';
import { Layout, Toast, TopNav, type NavItem } from '@/components';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { paths } from '@/paths';
import { parseId } from '@/utils/params';
import { HeaderProfile } from './HeaderProfile';

const TOAST_MS = 2500; // 안내가 떠 있는 시간
const LOCKED_MESSAGE = '발표 리허설을 한 번 마치면 열려요';

// 상단 메뉴 순서는 피그마 v4와 같음. 발표 스크립트는 선택 단계
// 질의응답 연습 잠금(발표 0회)은 제안 상세의 latestAttemptId가 생기면 locked로 연결
function buildNavItems(proposalId: number): NavItem[] {
  return [
    { key: 'home', label: '홈', to: paths.home(proposalId) },
    { key: 'documents', label: '자료 올리기', to: paths.documents(proposalId) },
    { key: 'script', label: '발표 스크립트', to: paths.script(proposalId) },
    { key: 'rehearsal', label: '발표 리허설', to: paths.rehearsal(proposalId) },
    { key: 'qa', label: '질의응답 연습', to: paths.qa(proposalId) },
    { key: 'report', label: '리포트', to: paths.compare(proposalId) },
  ];
}

// 주소의 제안 번호 다음 칸으로 지금 메뉴를 판단 (/proposals/3/documents → documents)
function findCurrentKey(pathname: string): string {
  const segment = pathname.split('/').filter((part) => part !== '')[2];
  if (segment === undefined) return 'home';
  if (segment === 'attempts' || segment === 'compare' || segment === 'qa-report') return 'report';
  return segment;
}

export function ProposalLayout() {
  const params = useParams();
  const { pathname } = useLocation();
  const proposalId = parseId(params.proposalId);
  // 같은 문구를 다시 띄워도 시간이 새로 시작되도록 객체로 보관
  const [toast, setToast] = useState<{ message: string } | null>(null);

  useEffect(() => {
    if (toast === null) return;
    const timer = setTimeout(() => setToast(null), TOAST_MS);
    return () => clearTimeout(timer);
  }, [toast]);

  // 숫자가 아닌 제안 주소는 없는 화면으로 처리
  if (proposalId === null) {
    return (
      <Layout homeTo={paths.proposals()} actions={<HeaderProfile />}>
        <NotFoundPage />
      </Layout>
    );
  }

  return (
    <Layout
      homeTo={paths.proposals()}
      nav={
        <TopNav
          current={findCurrentKey(pathname)}
          items={buildNavItems(proposalId)}
          onLockedClick={() => setToast({ message: LOCKED_MESSAGE })}
        />
      }
      actions={<HeaderProfile />}
    >
      <Outlet />
      {toast !== null && <Toast message={toast.message} />}
    </Layout>
  );
}
