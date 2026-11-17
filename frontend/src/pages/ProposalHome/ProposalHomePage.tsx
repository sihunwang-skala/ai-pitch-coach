// pages/ProposalHome/ProposalHomePage.tsx — 제안 홈 (제안 하나의 준비 현황, 피그마 v4)
// 제목·발표일은 내 제안 목록에서 읽고, 숫자·할 일은 제안 홈 API가 생길 때까지 mocks/proposalHome.ts의 예시 값을 보여 줌
import { Link, useNavigate, useParams } from 'react-router';
import { Badge, Button, Loading, PageHero } from '@/components';
import { MOCK_PROPOSAL_HOME, type HomeTodo } from '@/mocks/proposalHome';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { paths } from '@/paths';
import { useProposalsQuery } from '@/queries/proposals';
import { countDaysUntil, formatDday, formatMonthDay } from '@/utils/date';
import { parseId } from '@/utils/params';
import styles from './ProposalHomePage.module.css';

const home = MOCK_PROPOSAL_HOME;

function buildTodoPath(target: HomeTodo['target'], proposalId: number): string {
  if (target === 'script') return paths.script(proposalId);
  if (target === 'rehearsal') return paths.rehearsal(proposalId);
  return paths.qa(proposalId);
}

export function ProposalHomePage() {
  const params = useParams();
  const navigate = useNavigate();
  const proposalId = parseId(params.proposalId);
  const { data, isPending, isError, error } = useProposalsQuery();

  if (proposalId === null) return <NotFoundPage />;
  if (isPending) return <Loading />;
  if (isError) return <p>{error.message}</p>;

  const proposal = data.find((item) => item.id === proposalId);
  if (proposal === undefined) return <NotFoundPage />;

  const date = proposal.presentationDate;
  const chipText =
    date === null ? proposal.title : `${proposal.title} · 발표 ${formatMonthDay(date)}`;
  const title = date === null ? '제안 발표 준비' : `제안 발표 ${formatDday(countDaysUntil(date))}`;

  return (
    <PageHero
      eyebrow={
        <Link className={styles.switch} to={paths.proposals()}>
          {chipText} ⌄
        </Link>
      }
      title={title}
      subtitle={home.summary}
      below={
        <ol className={styles.stepper}>
          {home.steps.map((step, index) => (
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
        {home.metrics.map((metric) => (
          <li key={metric.label} className={styles.metric}>
            <div className={styles.metricBody}>
              <p className={styles.metricLabel}>{metric.label}</p>
              <p className={styles.metricValue}>{metric.value}</p>
              <Badge level={metric.badgeLevel} text={metric.badgeText} />
            </div>
            <div className={styles.trend}>
              {metric.trend !== null && (
                <div className={styles.trendBars} aria-hidden="true">
                  {metric.trend.map((ratio, index) => (
                    <span
                      key={index}
                      className={`${styles.trendBar} ${
                        index === metric.trend.length - 1 ? styles.trendBarLatest : ''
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
                  onClick={() => navigate(buildTodoPath(todo.target, proposalId))}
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
            <Badge level={null} text={`제한 ${home.timeLimit}`} />
          </header>
          <ul className={styles.chart}>
            {home.attemptTimes.map((attempt, index) => (
              <li key={attempt.label} className={styles.chartItem}>
                <span className={styles.chartValue}>{attempt.time}</span>
                <span
                  className={`${styles.chartBar} ${
                    index === home.attemptTimes.length - 1 ? styles.chartBarLatest : ''
                  }`}
                  style={{ height: `${Math.round(attempt.ratio * 100)}%` }}
                />
                <span className={styles.chartLabel}>{attempt.label}</span>
              </li>
            ))}
          </ul>
          <p className={styles.todoText}>{home.timeNote}</p>
        </section>
      </div>

      {/* AI 코치 대화창은 아직 없음 */}
      <button className={styles.coach} type="button" disabled title="준비 중이에요">
        ✦ AI 코치
      </button>
    </PageHero>
  );
}
