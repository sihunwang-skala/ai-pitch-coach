// pages/Report/components/QaPracticeSelect.tsx — 질의응답 리포트 탭 줄 오른쪽의 연습 고르기 (발표 리포트의 회차 고르기와 같은 모양)
// 저장해 둔 연습을 끝난 날짜·시각으로 보여 줌 ('N번째 연습'은 발표가 바뀌면 1부터 다시라 날짜로, 수정사항 #10).
// 저장된 리포트를 고르면 해당 리포트의 주소를 열고, 마지막 연습은 따로 선택할 수 있다.
import { useNavigate } from 'react-router';
import { paths } from '@/paths';
import type { QaReportHistoryItem } from '@/types/api';
import { practiceOptionText } from '../qaReportRules';
import styles from './AttemptSelect.module.css';

interface QaPracticeSelectProps {
  proposalId: number;
  history: QaReportHistoryItem[]; // 최근 것부터, 1개 이상
  reportId: number | null; // 고른 지난 연습. null이면 마지막 연습
  isExactReport: boolean; // 종료 접수의 발표 ID·연습 번호로 연 리포트
}

const LATEST = '';
const EXACT = 'exact';

export function QaPracticeSelect({
  proposalId,
  history,
  reportId,
  isExactReport,
}: QaPracticeSelectProps) {
  const navigate = useNavigate();
  const value = isExactReport ? EXACT : (reportId ?? LATEST);
  // 고른 번호가 목록(최근 30개)에 없으면 그 줄을 따로 넣음 — 맞는 줄이 없으면 첫 줄이 골라진 것처럼 보여서 (#263 인서 님 3)
  const isPickedMissing = reportId !== null && !history.some((item) => item.reportId === reportId);

  return (
    <label className={`${styles.wrap} ${styles.dark}`}>
      <span className={styles.srOnly}>질의응답 연습 고르기</span>
      <select
        className={styles.select}
        value={value}
        onChange={(event) => {
          if (event.target.value === LATEST) {
            navigate(paths.qaReport(proposalId));
            return;
          }
          navigate(paths.qaSavedReport(proposalId, Number(event.target.value)));
        }}
      >
        <option value={LATEST}>마지막 연습</option>
        {isExactReport && (
          <option value={EXACT} disabled>
            보고 있는 연습
          </option>
        )}
        {isPickedMissing && <option value={reportId}>고른 지난 연습</option>}
        {history.map((item) => (
          <option key={item.reportId} value={item.reportId}>
            {practiceOptionText(item, false)}
          </option>
        ))}
      </select>
      <svg className={styles.icon} viewBox="0 0 16 16" aria-hidden="true">
        <path
          d="M4 6l4 4 4-4"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </label>
  );
}
