// pages/Report/components/NextPracticeBanner.tsx — 다음 연습 배너 (피그마 v5 section.next-practice)
// "다음 연습 · 4회차 / 7장 · 11장만 다시 신경 쓰면 돼요" + 칩 + 모의 질의응답 연습하기 · 다시 발표 연습하기
// 무엇을 고를지는 reportRules.pickNextFocus
import { Link } from 'react-router';
import { paths } from '@/paths';
import { useAttemptsQuery } from '@/queries/attempts';
import type { ReportView } from '@/types/api';
import { nextAttemptNo, pickNextFocus } from '../reportRules';
import styles from './NextPracticeBanner.module.css';

interface NextPracticeBannerProps {
  proposalId: number;
  report: ReportView;
}

export function NextPracticeBanner({ proposalId, report }: NextPracticeBannerProps) {
  const focus = pickNextFocus(report);
  // 회차 목록은 리포트 위 회차 고르기와 같은 캐시라 보통 다시 묻지 않음
  const { data: attempts } = useAttemptsQuery(proposalId);
  const nextNo = nextAttemptNo(attempts);

  return (
    <section className={styles.banner} aria-labelledby="next-practice-title">
      <div className={styles.body}>
        <p className={styles.eyebrow}>다음 연습{nextNo !== null && ` · ${nextNo}회차`}</p>
        <h2 id="next-practice-title" className={styles.title}>
          {focus.title}
        </h2>
        {focus.chips.length > 0 && (
          <ul className={styles.chips}>
            {focus.chips.map((chip) => (
              <li key={chip} className={styles.chip}>
                {chip}
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className={styles.actions}>
        <Link to={paths.qa(proposalId)} className={styles.ghost}>
          모의 질의응답 연습하기
        </Link>
        <Link to={paths.rehearsal(proposalId)} className={styles.primary}>
          다시 발표 연습하기 →
        </Link>
      </div>
    </section>
  );
}
