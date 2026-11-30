// pages/ProposalHome/ProposalHomePage.tsx — 제안 홈 (제안 하나의 준비 현황, 피그마 v3 "제안 홈")
// 제목·발표일은 내 제안 목록에서, 단계·카드·할 일·회차별 발표 시간은 제안 홈 API(GET /api/proposals/{id}/home)에서
// 서버는 숫자만 주고, 문구·배지·막대 높이는 homeRules.ts가 정함
import { useNavigate, useParams } from 'react-router';
import { Badge, Button, Loading, PageHero } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { useProposalHomeQuery, useProposalsQuery } from '@/queries/proposals';
import { countDaysUntil, formatDday } from '@/utils/date';
import { parseId } from '@/utils/params';
import {
  homeLimitText,
  homeMetrics,
  homeSteps,
  homeSummary,
  homeTimeBars,
  homeTimeNote,
  todoPath,
} from './homeRules';
import styles from './ProposalHomePage.module.css';

export function ProposalHomePage() {
  const params = useParams();
  const proposalId = parseId(params.proposalId);
  if (proposalId === null) return <NotFoundPage />;
  return <ProposalHome proposalId={proposalId} />;
}

function ProposalHome({ proposalId }: { proposalId: number }) {
  const navigate = useNavigate();
  const { data, isPending, isError, error } = useProposalsQuery();
  const homeQuery = useProposalHomeQuery(proposalId);

  if (isPending || homeQuery.isPending) return <Loading />;
  if (isError) return <p>{error.message}</p>;
  if (homeQuery.isError) return <p>{homeQuery.error.message}</p>;
  const home = homeQuery.data;

  const proposal = data.find((item) => item.id === proposalId);
  if (proposal === undefined) return <NotFoundPage />;

  const timeBars = homeTimeBars(home);
  const date = proposal.presentationDate;
  const title = date === null ? '제안 발표 준비' : `제안 발표 ${formatDday(countDaysUntil(date))}`;

  return (
    <PageHero
      eyebrow={<ProposalSwitch proposalId={proposalId} />}
      title={title}
      subtitle={homeSummary(home)}
      below={
        <ol className={styles.stepper}>
          {homeSteps(home).map((step, index) => (
            <li key={step.label} className={`${styles.step} ${styles[step.state]}`}>
              <span className={styles.stepMark}>{step.state === 'done' ? '✓' : index + 1}</span>
              <span className={styles.stepLabel}>{step.label}</span>
              <span className={styles.stepNote}>{step.note}</span>
            </li>
          ))}
        </ol>
      }
    >
      <ul className={styles.metrics}>
        {homeMetrics(home).map((metric) => (
          <li key={metric.label} className={styles.metric}>
            <div className={styles.metricBody}>
              <p className={styles.metricLabel}>{metric.label}</p>
              <p className={styles.metricValue}>{metric.value}</p>
              <Badge level={metric.badge.level} text={metric.badge.text} />
            </div>
            <div className={styles.trend}>
              {metric.trend !== null && (
                <div className={styles.trendBars} aria-hidden="true">
                  {metric.trend.map((ratio, index, trend) => (
                    <span
                      key={index}
                      className={`${styles.trendBar} ${
                        index === trend.length - 1 ? styles.trendBarLatest : ''
                      }`}
                      style={{ height: `${Math.round(ratio * 100)}%` }}
                    />
                  ))}
                </div>
              )}
              <p className={styles.trendLabel}>{metric.trendLabel}</p>
            </div>
          </li>
        ))}
      </ul>

      <div className={styles.row}>
        <section className={styles.card}>
          <header className={styles.cardHead}>
            <h2 className={styles.cardTitle}>이어서 할 일</h2>
            <span className={styles.cardMeta}>{home.todos.length}개</span>
          </header>
          {home.todos.length === 0 && (
            <p className={styles.todoText}>
              지금은 할 일이 없어요. 분석이 끝나면 다음 할 일을 알려 드려요.
            </p>
          )}
          <ol className={styles.todoList}>
            {home.todos.map((todo, index) => (
              <li
                key={todo.title}
                className={`${styles.todoItem} ${index === 0 ? styles.todoFirst : ''}`}
              >
                <span className={styles.todoNumber}>{index + 1}</span>
                <div className={styles.todoBody}>
                  <p className={styles.todoTitle}>{todo.title}</p>
                  <p className={styles.todoText}>{todo.text}</p>
                </div>
                <Button
                  variant={index === 0 ? 'primary' : 'outline'}
                  onClick={() => navigate(todoPath(todo.target, proposalId))}
                >
                  {todo.action}
                </Button>
              </li>
            ))}
          </ol>
        </section>

        <section className={styles.card}>
          <header className={styles.cardHead}>
            <h2 className={styles.cardTitle}>회차별 발표 시간</h2>
            <Badge level={null} text={homeLimitText(home)} />
          </header>
          <ul className={styles.chart}>
            {timeBars.map((attempt, index) => (
              <li key={attempt.label} className={styles.chartItem}>
                <span className={styles.chartValue}>{attempt.time}</span>
                <span
                  className={`${styles.chartBar} ${
                    index === timeBars.length - 1 ? styles.chartBarLatest : ''
                  }`}
                  style={{ height: `${Math.round(attempt.ratio * 100)}%` }}
                />
                <span className={styles.chartLabel}>{attempt.label}</span>
              </li>
            ))}
          </ul>
          <p className={styles.todoText}>{homeTimeNote(home)}</p>
        </section>
      </div>

      {/* AI 코치 대화창은 아직 없음 */}
      <button className={styles.coach} type="button" disabled title="준비 중이에요">
        ✦ AI 코치
      </button>
    </PageHero>
  );
}
