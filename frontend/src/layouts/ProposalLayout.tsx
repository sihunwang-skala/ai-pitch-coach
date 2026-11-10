// layouts/ProposalLayout.tsx — 제안 하나를 연 뒤의 틀 (헤더 + 단계 탭 + 각 단계 화면)
import { useEffect, useState } from 'react';
import { Link, Outlet, useMatch, useParams } from 'react-router';
import { Layout, Menu, MenuItem, StepTabs, Toast, type Step } from '@/components';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { paths } from '@/paths';
import { parseId } from '@/utils/params';
import { HeaderProfile } from './HeaderProfile';
import styles from './ProposalLayout.module.css';

const TOAST_MS = 2500; // 안내가 떠 있는 시간
const LOCKED_MESSAGE = '이전 단계를 먼저 끝내 주세요';
const OVERVIEW_PATTERN = '/presentations/:presentationId'; // router.tsx의 개요 주소와 같아야 함

// 단계 완료 여부는 서버 값이 생기면 그 값으로 바꿈. 지금은 화면이 있는 단계만 열어 둠
function buildSteps(presentationId: number): Step[] {
  return [
    { key: 'overview', label: '개요', status: 'open', to: paths.overview(presentationId) },
    { key: 'rfp', label: 'RFP 분석', status: 'locked', to: null },
    { key: 'strategy', label: '제안 전략', status: 'locked', to: null },
    { key: 'check', label: '제안서 점검', status: 'locked', to: null },
    {
      key: 'rehearsal',
      label: '제안 발표 준비',
      status: 'open',
      to: paths.compare(presentationId),
    },
    { key: 'qna', label: '질의응답 준비', status: 'locked', to: null },
  ];
}

export function ProposalLayout() {
  const params = useParams();
  const presentationId = parseId(params.presentationId);
  // 주소 끝에 /가 붙어도 개요로 판단하도록 문자열 비교 대신 주소 패턴으로 확인
  const isOverview = useMatch({ path: OVERVIEW_PATTERN, end: true }) !== null;
  // 같은 문구를 다시 띄워도 시간이 새로 시작되도록 객체로 보관
  const [toast, setToast] = useState<{ message: string } | null>(null);

  useEffect(() => {
    if (toast === null) return;
    const timer = setTimeout(() => setToast(null), TOAST_MS);
    return () => clearTimeout(timer);
  }, [toast]);

  // 숫자가 아닌 제안 주소는 없는 화면으로 처리
  if (presentationId === null) {
    return (
      <Layout actions={<HeaderProfile />}>
        <NotFoundPage />
      </Layout>
    );
  }

  return (
    <Layout
      actions={
        <>
          <Menu triggerClassName={styles.chip} label="내 제안 ⌄">
            {/* 제안 이름 목록은 내 제안 목록 조회 훅(useProposalsQuery)이 생기면 이 위에 추가 */}
            <MenuItem disabled>+ 새 제안</MenuItem>
            <MenuItem to={paths.proposals()} tone="primary">
              전체 보기 →
            </MenuItem>
          </Menu>
          <HeaderProfile />
          <Link className={styles.close} to={paths.proposals()} aria-label="닫고 내 제안으로">
            ✕
          </Link>
        </>
      }
      tabs={
        <StepTabs
          current={isOverview ? 'overview' : 'rehearsal'}
          steps={buildSteps(presentationId)}
          onLockedClick={() => setToast({ message: LOCKED_MESSAGE })}
        />
      }
    >
      <Outlet />
      {toast !== null && <Toast message={toast.message} />}
    </Layout>
  );
}
