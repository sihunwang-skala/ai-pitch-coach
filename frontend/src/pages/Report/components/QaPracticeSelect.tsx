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
  // 목록 맨 위가 지금 보는 마지막 연습인지 (마지막 연습이 다 만들어짐). 아니면(채점 중·실패) 맨 위도 지난 연습
  isLatestSaved: boolean;
}

const NOT_PICKED = ''; // 마지막 연습이 채점 중·실패라 목록에 없을 때 고르기 칸의 값

export function QaPracticeSelect({
  proposalId,
  history,
  reportId,
  isLatestSaved,
}: QaPracticeSelectProps) {
  const navigate = useNavigate();
  // 마지막 연습 = 주소에 번호 없이 (맨 위가 마지막 연습일 때만)
  const latestId = isLatestSaved ? history[0].reportId : null;
  const value = reportId ?? latestId ?? NOT_PICKED;
  // 고른 번호가 목록(최근 30개)에 없으면 그 줄을 따로 넣음 — 맞는 줄이 없으면 첫 줄이 골라진 것처럼 보여서 (#263 인서 님 3)
  const isPickedMissing = reportId !== null && !history.some((item) => item.reportId === reportId);

  return (
    <label className={`${styles.wrap} ${styles.dark}`}>
      <span className={styles.srOnly}>질의응답 연습 고르기</span>
      <select
        className={styles.select}
        value={value}
        onChange={(event) => {
          if (event.target.value === NOT_PICKED) {
            navigate(paths.qaReport(proposalId));
            return;
          }
          const picked = Number(event.target.value);
          navigate(paths.qaReport(proposalId, picked === latestId ? undefined : picked));
        }}
      >
        {latestId === null && <option value={NOT_PICKED}>마지막 연습</option>}
        {isPickedMissing && <option value={reportId}>고른 지난 연습</option>}
        {history.map((item, index) => (
          <option key={item.reportId} value={item.reportId}>
            {practiceOptionText(item, index === 0 && isLatestSaved)}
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
