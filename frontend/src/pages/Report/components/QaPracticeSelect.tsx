// pages/Report/components/QaPracticeSelect.tsx — 질의응답 리포트 탭 줄 오른쪽의 연습 고르기 (발표 리포트의 회차 고르기와 같은 모양)
// 발표 리포트처럼 '몇 회차 · 끝난 날짜·시각'만 보여 줌 ('마지막 연습'·'연습' 같은 말은 안 붙임, 12/3 피드백).
// 맨 위 줄(가장 최근 연습)은 마지막 연습 주소, 나머지는 저장해 둔 그 연습의 리포트 주소를 엶.
import { useNavigate } from 'react-router';
import { paths } from '@/paths';
import type { QaReportTarget } from '@/lib/qaReportTarget';
import type { QaReportHistoryItem } from '@/types/api';
import { findPracticeItem, practiceOptionText } from '../qaReportRules';
import styles from './AttemptSelect.module.css';

interface QaPracticeSelectProps {
  proposalId: number;
  history: QaReportHistoryItem[]; // 최근 것부터, 1개 이상
  reportId: number | null; // 고른 지난 연습. null이면 마지막 연습
  target?: QaReportTarget; // 종료 직후 발표 번호·연습 번호로 연 리포트
}

const LATEST = '';
const EXACT = 'exact';

export function QaPracticeSelect({ proposalId, history, reportId, target }: QaPracticeSelectProps) {
  const navigate = useNavigate();
  // 종료 직후 연 리포트는 목록에서 같은 발표·연습 줄을 골라 둠. 아직 목록에 없으면(저장 전) 따로 한 줄
  const exactItem = target ? findPracticeItem(history, target.talkId, target.practice) : null;
  const latestId = history[0].reportId; // 맨 위 줄 = 가장 최근 연습 → 마지막 연습 주소로
  const pickedId = exactItem?.reportId ?? reportId;
  const value =
    target !== undefined && exactItem === null
      ? EXACT
      : pickedId === null || pickedId === latestId
        ? LATEST
        : pickedId;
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
        {target !== undefined && exactItem === null && (
          <option value={EXACT} disabled>
            보고 있는 회차
          </option>
        )}
        {isPickedMissing && <option value={reportId}>고른 회차</option>}
        {history.map((item, index) => (
          <option key={item.reportId} value={index === 0 ? LATEST : item.reportId}>
            {practiceOptionText(item, history.length - index)}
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
