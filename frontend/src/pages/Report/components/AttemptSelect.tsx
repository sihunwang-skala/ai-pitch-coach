// pages/Report/components/AttemptSelect.tsx — 리포트 탭 줄 오른쪽의 회차 고르기 (피그마 v4 div.tabbar > select.round)
// 고르면 그 회차 리포트 주소로 감. 분석이 끝났거나(DONE) 분석 중인(ANALYZING → '리포트 만드는 중') 회차를 고를 수 있고,
// 나머지(올리는 중·실패)는 왜 없는지 헷갈리지 않게 목록에 꺼 둔 채로 보여 줌
import { useNavigate } from 'react-router';
import { paths } from '@/paths';
import { useAttemptsQuery } from '@/queries/attempts';
import type { AttemptStatus, AttemptSummary } from '@/types/api';
import { formatMonthDay } from '@/utils/date';
import styles from './AttemptSelect.module.css';

// 아직 리포트가 없는 회차에 붙이는 글
const NOT_READY_TEXT: Record<Exclude<AttemptStatus, 'DONE'>, string> = {
  UPLOADING: '올리는 중',
  ANALYZING: '분석 중',
  FAILED: '분석 실패',
};

// 목록 한 줄 글 — 예 '3회차 · 10.26', '4회차 · 분석 중'
function optionText(attempt: AttemptSummary): string {
  const head = `${attempt.attemptNo}회차`;
  if (attempt.status === 'UPLOADING' && attempt.savedVideoId) return `${head} · 저장됨`;
  if (attempt.status !== 'DONE') return `${head} · ${NOT_READY_TEXT[attempt.status]}`;
  return attempt.rehearsedAt === null ? head : `${head} · ${formatMonthDay(attempt.rehearsedAt)}`;
}

interface AttemptSelectProps {
  proposalId: number;
  attemptId: number; // 지금 보고 있는 회차
  tone?: 'light' | 'dark'; // dark = 리포트 머리(짙은 배경) 위 반투명 칸
}

export function AttemptSelect({ proposalId, attemptId, tone = 'light' }: AttemptSelectProps) {
  const navigate = useNavigate();
  const { data: attempts } = useAttemptsQuery(proposalId);

  // 목록을 받기 전이거나, 지금 회차가 목록에 없으면(방금 만든 회차 등) 고르기 칸을 숨김 — 다른 회차가 골라진 것처럼 보이지 않게
  if (attempts === undefined || !attempts.some((attempt) => attempt.attemptId === attemptId)) {
    return null;
  }

  return (
    <label className={`${styles.wrap} ${tone === 'dark' ? styles.dark : ''}`}>
      <span className={styles.srOnly}>리포트 회차 고르기</span>
      <select
        className={styles.select}
        value={attemptId}
        onChange={(event) => navigate(paths.report(proposalId, Number(event.target.value)))}
      >
        {attempts.map((attempt) => (
          <option
            key={attempt.attemptId}
            value={attempt.attemptId}
            disabled={
              attempt.status !== 'DONE' &&
              attempt.status !== 'ANALYZING' &&
              attempt.attemptId !== attemptId
            }
          >
            {optionText(attempt)}
          </option>
        ))}
      </select>
      {/* 아래 화살표 — 브라우저 기본 화살표를 끄고(appearance: none) 피그마 아이콘 자리에 그림 */}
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
