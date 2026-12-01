// layouts/ProposalLayout.tsx — 제안 하나를 연 뒤의 틀 (헤더 + 가운데 메뉴 + 각 화면). 로고를 누르면 내 제안으로 감
import { Outlet, useLocation, useParams } from 'react-router';
import { Layout, TopNav, type NavItem } from '@/components';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { isQaLocked } from '@/pages/Qa/qaLock';
import { paths } from '@/paths';
import { useAttemptsQuery } from '@/queries/attempts';
import { parseId } from '@/utils/params';
import { ProposalCoach } from './CoachLauncher';
import { HeaderProfile } from './HeaderProfile';

const QA_LOCKED_HINT = '발표 리허설을 1번 끝내면 열려요';

// 상단 메뉴 순서는 피그마 v4와 같음. 발표 스크립트는 선택 단계
// isQaLocked: 끝낸 발표가 없어서 질의응답 연습이 잠겼는지 → 자물쇠와 안내가 붙음 (눌러서 들어가면 잠김 화면)
function buildNavItems(proposalId: number, isQaLocked: boolean): NavItem[] {
  return [
    { key: 'home', label: '홈', to: paths.home(proposalId) },
    { key: 'documents', label: '자료 올리기', to: paths.documents(proposalId) },
    { key: 'script', label: '발표 스크립트', to: paths.script(proposalId) },
    { key: 'rehearsal', label: '발표 리허설', to: paths.rehearsal(proposalId) },
    {
      key: 'qa',
      label: '질의응답 연습',
      to: paths.qa(proposalId),
      lockedHint: isQaLocked ? QA_LOCKED_HINT : undefined,
    },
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
  const proposalId = parseId(params.proposalId);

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
      nav={<ProposalNav proposalId={proposalId} />}
      actions={<HeaderProfile />}
    >
      {/* 오른쪽 아래 AI 코치 — 화면을 옮겨도 같은 창 (리포트 화면은 보고 있는 회차를 알려 줌) */}
      <ProposalCoach proposalId={proposalId}>
        <Outlet />
      </ProposalCoach>
    </Layout>
  );
}

// 가운데 메뉴. 회차 목록을 받아 질의응답 연습이 잠겼는지 봄 (받는 중에는 잠기지 않은 것으로 보여 줌)
function ProposalNav({ proposalId }: { proposalId: number }) {
  const { pathname } = useLocation();
  const { data: attempts } = useAttemptsQuery(proposalId);

  return (
    <TopNav
      current={findCurrentKey(pathname)}
      items={buildNavItems(proposalId, isQaLocked(attempts))}
    />
  );
}
