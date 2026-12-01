// pages/Report/QaReportPage.tsx — 질의응답 리포트 탭
// 질의응답 결과를 받는 API가 아직 없어서 지금은 '리포트 만드는 중' 화면만 보여 줌 (API가 생기면 여기서 리포트로 바꿈)
// 주소가 잘못된 경우는 바깥 틀(RehearsalLayout)이 없는 화면으로 처리함
import { useParams } from 'react-router';
import { parseId } from '@/utils/params';
import { QaReportLoading } from './components/QaReportLoading';

export function QaReportPage() {
  const proposalId = parseId(useParams().proposalId);
  if (proposalId === null) return null;
  return <QaReportLoading proposalId={proposalId} />;
}
