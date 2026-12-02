// pages/Report/components/QaPracticeSelect.tsx — 질의응답 리포트 탭 줄 오른쪽의 연습 고르기 (발표 리포트의 회차 고르기와 같은 모양)
// 저장해 둔 연습을 끝난 날짜·시각으로 보여 줌 ('N번째 연습'은 발표가 바뀌면 1부터 다시라 날짜로, 수정사항 #10).
// 맨 위(가장 최근) 연습을 고르면 마지막 연습 화면으로, 그 밖은 지난 연습 리포트로 감 (#31)
import { useNavigate } from 'react-router';
import { paths } from '@/paths';
import type { QaReportHistoryItem } from '@/types/api';
import { practiceOptionText } from '../qaReportRules';
import styles from './AttemptSelect.module.css';

interface QaPracticeSelectProps {
  proposalId: number;
  history: QaReportHistoryItem[]; // 최근 것부터, 1개 이상
  reportId: number | null; // 고른 지난 연습. null이면 마지막 연습
}

export function QaPracticeSelect({ proposalId, history, reportId }: QaPracticeSelectProps) {
  const navigate = useNavigate();
  const latestId = history[0].reportId;
  const value = reportId ?? latestId;

  return (
    <label className={`${styles.wrap} ${styles.dark}`}>
      <span className={styles.srOnly}>질의응답 연습 고르기</span>
      <select
        className={styles.select}
        value={value}
        onChange={(event) => {
          const picked = Number(event.target.value);
          navigate(paths.qaReport(proposalId, picked === latestId ? undefined : picked));
        }}
      >
        {history.map((item, index) => (
          <option key={item.reportId} value={item.reportId}>
            {practiceOptionText(item, index === 0)}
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
