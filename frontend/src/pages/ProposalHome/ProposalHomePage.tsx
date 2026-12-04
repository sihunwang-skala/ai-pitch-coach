// pages/ProposalHome/ProposalHomePage.tsx — 제안 홈 (제안 하나의 준비 현황, 피그마 v3 "제안 홈 v2")
// 처음 들어왔을 때: 4단계 안내 카드 / 연습한 뒤: 최근 연습 영상 카드. 둘 다 아래에 발표 팁 띠 · 이어서 할 일 · 발표까지 달력
// 제목·발표일은 내 제안 목록에서, 단계·할 일은 제안 홈 API에서, 최근 연습·달력은 회차 목록에서
// 서버는 숫자만 주고, 문구·상태는 homeRules.ts가 정함
import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { videoDownloadUrl } from '@/api/videos';
import { Button, PageHero } from '@/components';
import { ProposalHomeSkeleton } from './components/ProposalHomeSkeleton';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { paths } from '@/paths';
import { useAttemptsQuery } from '@/queries/attempts';
import { useProposalHomeQuery, useProposalsQuery } from '@/queries/proposals';
import { useQaReportSync } from '@/queries/qaReport';
import type { AttemptSummary } from '@/types/api';
import { countDaysUntil, formatMonthDay } from '@/utils/date';
import { formatClock } from '@/utils/duration';
import { parseId } from '@/utils/params';
import {
  HOME_TIPS,
  TIP_INTERVAL_MS,
  homeCalendar,
  homeGuides,
  homeSteps,
  homeSummary,
  homeTitle,
  homeTodoItems,
  isPresentationOver,
  needsQaSync,
  recentAttempts,
  stepLineReached,
  type CalendarDay,
  type HomeCalendar,
  type HomeStep,
  type HomeTodoItem,
} from './homeRules';
import styles from './ProposalHomePage.module.css';

const THUMB_FRAME_SEC = 0.1; // 썸네일로 보여 줄 장면 (맨 처음 화면)

const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];

export function ProposalHomePage() {
  const params = useParams();
  const proposalId = parseId(params.proposalId);
  if (proposalId === null) return <NotFoundPage />;
  return <ProposalHome proposalId={proposalId} />;
}

function ProposalHome({ proposalId }: { proposalId: number }) {
  const { data, isPending, isError, error } = useProposalsQuery();
  const homeQuery = useProposalHomeQuery(proposalId);
  const attemptsQuery = useAttemptsQuery(proposalId);
  useQaReportSync(proposalId, needsQaSync(homeQuery.data)); // 질의응답을 마치고 바로 홈으로 왔을 때 ④ 반영

  // 도는 표시 대신 회색 자리 — 받고 나면 같은 자리에 카드가 들어옴
  if (isPending || homeQuery.isPending || attemptsQuery.isPending) {
    return <ProposalHomeSkeleton proposalId={proposalId} />;
  }
  if (isError) return <p>{error.message}</p>;
  if (homeQuery.isError) return <p>{homeQuery.error.message}</p>;
  if (attemptsQuery.isError) return <p>{attemptsQuery.error.message}</p>;
  const home = homeQuery.data;
  const attempts = attemptsQuery.data;

  const proposal = data.find((item) => item.id === proposalId);
  if (proposal === undefined) return <NotFoundPage />;

  const date = proposal.presentationDate;
  const daysLeft = date === null ? null : countDaysUntil(date);
  const isOver = isPresentationOver(daysLeft); // 발표일이 지남 → 결과를 돌아보는 홈
  const steps = homeSteps(home, proposalId);
  const recent = recentAttempts(attempts);

  return (
    <PageHero
      eyebrow={<ProposalSwitch proposalId={proposalId} />}
      title={homeTitle(daysLeft)}
      subtitle={homeSummary(home, isOver)}
      below={<Stepper steps={steps} />}
    >
      {recent.length === 0 ? (
        <GuideCard proposalId={proposalId} />
      ) : (
        <RecentCard proposalId={proposalId} attempts={recent} />
      )}

      <TipBanner />

      <div className={styles.row}>
        <TodoCard
          todos={homeTodoItems(home, proposalId, isOver)}
          emptyText={
            isOver
              ? '발표가 끝났어요. 남은 할 일이 없어요.'
              : '지금은 할 일이 없어요. 분석이 끝나면 다음 할 일을 알려 드려요.'
          }
        />
        <CalendarCard calendar={homeCalendar(date, daysLeft, attempts)} />
      </div>
    </PageHero>
  );
}

// 제목 아래 4단계 한 줄. 누르면 그 화면으로 감
function Stepper({ steps }: { steps: HomeStep[] }) {
  return (
    <ol className={styles.stepper}>
      {steps.map((step, index) => (
        <li key={step.label} className={styles.stepItem}>
          {index > 0 && (
            <span
              className={`${styles.stepLine} ${stepLineReached(steps, index) ? styles.lineReached : ''}`}
              aria-hidden="true"
            />
          )}
          <Link
            to={step.path}
            className={`${styles.step} ${styles[step.state]}`}
            aria-current={step.state === 'current' ? 'step' : undefined}
          >
            <span className={styles.stepMark}>
              {step.state === 'done' ? <CheckIcon /> : index + 1}
            </span>
            <span className={styles.stepLabel}>{step.label}</span>
            {step.note !== null && <span className={styles.stepNote}>{step.note}</span>}
          </Link>
        </li>
      ))}
    </ol>
  );
}

function CheckIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-label="완료">
      <path
        d="M3 7.2 5.8 10 11 4.5"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

// 처음 들어왔을 때 — 4단계가 무엇을 하는지 한 칸씩
function GuideCard({ proposalId }: { proposalId: number }) {
  return (
    <section className={`${styles.card} ${styles.guideCard}`} aria-label="준비 순서">
      <ol className={styles.guides}>
        {homeGuides(proposalId).map((guide) => (
          <li key={guide.action}>
            <Link to={guide.path} className={styles.guide}>
              <span className={styles.guideText}>
                {guide.lines[0]}
                <br />
                {guide.lines[1]}
              </span>
              <span className={styles.guideAction}>{guide.action} →</span>
            </Link>
          </li>
        ))}
      </ol>
    </section>
  );
}

// 연습한 뒤 — 최근 회차 영상 카드. 누르면 그 회차 리포트(영상 다시 보기)로
function RecentCard({ proposalId, attempts }: { proposalId: number; attempts: AttemptSummary[] }) {
  return (
    <section className={styles.card}>
      <header className={styles.cardHead}>
        <h2 className={styles.cardTitle}>최근 연습</h2>
        <span className={styles.cardMeta}>{attempts.length}개</span>
      </header>
      <ul className={styles.videos}>
        {attempts.map((attempt) => (
          <li key={attempt.attemptId}>
            <Link
              to={paths.report(proposalId, attempt.attemptId)}
              className={styles.video}
              aria-label={`${attempt.attemptNo}회차 리포트 영상 보기`}
            >
              <span className={styles.thumb}>
                {attempt.videoId != null && <VideoThumb videoId={attempt.videoId} />}
                <span className={styles.play} aria-hidden="true" />
                {attempt.durationSec !== null && (
                  <span className={styles.duration}>
                    {formatClock(Math.round(attempt.durationSec))}
                  </span>
                )}
              </span>
              <span className={styles.videoMeta}>
                <span className={styles.videoNo}>{attempt.attemptNo}회차</span>
                {attempt.rehearsedAt !== null && (
                  <span className={styles.videoDate}>{formatMonthDay(attempt.rehearsedAt)}</span>
                )}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

// 썸네일 — 그 회차 영상의 맨 처음 화면 (12/4 인서 님). 영상 앞부분만 받아 첫 장면에서 멈춰 둠
// 받지 못하면(주소 만료 등) 숨겨서 원래 어두운 바탕이 보임. 화면 읽기 프로그램에는 링크 이름만 읽힘
function VideoThumb({ videoId }: { videoId: number }) {
  const [failed, setFailed] = useState(false);
  if (failed) return null;
  return (
    <video
      className={styles.thumbVideo}
      src={videoDownloadUrl(videoId)}
      preload="metadata"
      muted
      playsInline
      tabIndex={-1}
      aria-hidden="true"
      // 메타데이터만 받으면 화면이 비어 있는 브라우저가 있어서 첫 장면으로 살짝 옮겨 그 장면을 그리게 함
      onLoadedMetadata={(event) => {
        event.currentTarget.currentTime = THUMB_FRAME_SEC;
      }}
      onError={() => setFailed(true)}
    />
  );
}

// 발표 팁 띠 — 4초마다 다음 팁. 띠(배경)는 그대로 두고 글만 납작한 블록처럼 위로 한 면 굴러감
// 지난 팁 글은 위로 누우며 흐려지고, 다음 팁 글이 아래에서 일어서며 또렷해짐 (두 글이 같은 축을 중심으로 같이 돎)
// 움직임을 줄이도록 설정한 사용자에게는 첫 팁만 (넘기지 않음)
function TipBanner() {
  const [tick, setTick] = useState(0); // 넘긴 횟수. 지금 팁 = tick번째, 지난 팁 = tick - 1번째
  const stageRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
    const timer = setInterval(() => setTick((value) => value + 1), TIP_INTERVAL_MS);
    return () => clearInterval(timer);
  }, []);

  // 블록 축의 깊이 = 글 칸 높이의 반. 팁 길이·화면 폭에 따라 줄 수가 바뀌어서 재서 CSS 변수로 넘김
  useEffect(() => {
    const stage = stageRef.current;
    if (stage === null || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(([entry]) => {
      stage.style.setProperty('--tip-depth', `${entry.contentRect.height / 2}px`);
    });
    observer.observe(stage);
    return () => observer.disconnect();
  }, []);

  const current = HOME_TIPS[tick % HOME_TIPS.length];
  const previous = tick === 0 ? null : HOME_TIPS[(tick - 1) % HOME_TIPS.length];

  return (
    <div className={styles.tip} role="note" aria-label="발표 팁">
      <div ref={stageRef} className={styles.tipStage}>
        {/* key: 넘길 때마다 두 글을 새로 그려서 움직임이 처음부터 다시 돎 */}
        {previous !== null && (
          <p
            key={`out-${tick}`}
            className={`${styles.tipText} ${styles.tipOut}`}
            aria-hidden="true"
          >
            {previous}
          </p>
        )}
        <p
          key={`in-${tick}`}
          className={`${styles.tipText} ${previous !== null ? styles.tipIn : ''}`}
        >
          {current}
        </p>
      </div>
    </div>
  );
}

function TodoCard({ todos, emptyText }: { todos: HomeTodoItem[]; emptyText: string }) {
  const navigate = useNavigate();
  return (
    <section className={styles.card}>
      <header className={styles.cardHead}>
        <h2 className={styles.cardTitle}>이어서 할 일</h2>
        <span className={styles.cardMeta}>{todos.length}개</span>
      </header>
      {todos.length === 0 && <p className={styles.todoText}>{emptyText}</p>}
      <ol className={styles.todoList}>
        {todos.map((todo, index) => (
          <li
            key={todo.title}
            className={`${styles.todoItem} ${index === 0 ? styles.todoFirst : ''}`}
          >
            <span className={styles.todoNumber}>{index + 1}</span>
            <div className={styles.todoBody}>
              <p className={styles.todoTitle}>{todo.title}</p>
              <p className={styles.todoText}>{todo.text}</p>
            </div>
            <span className={styles.todoAction}>
              <Button
                variant={index === 0 ? 'primary' : 'outline'}
                onClick={() => navigate(todo.path)}
              >
                {todo.action}
              </Button>
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}

// 발표까지 달력 — 오늘이 있는 달(발표가 끝났으면 발표한 달). 연습한 날은 옅은 동그라미, 오늘은 테두리, 발표일은 진한 동그라미
// 오늘 연습했으면 아래 글을 '오늘 연습'으로 — 옅은 동그라미가 오늘 테두리와 겹쳐 잘 안 보여서
function CalendarCard({ calendar }: { calendar: HomeCalendar }) {
  return (
    <section className={`${styles.card} ${styles.calendarCard}`}>
      <header className={styles.cardHead}>
        <h2 className={styles.cardTitle}>{calendar.title}</h2>
        <span className={styles.spacer} />
        {calendar.streak >= 2 && (
          <span className={styles.streak}>{calendar.streak}일 연속 연습</span>
        )}
        <span className={styles.monthLabel}>{calendar.monthLabel}</span>
      </header>
      <table className={styles.month}>
        <thead>
          <tr>
            {WEEKDAYS.map((weekday) => (
              <th key={weekday} scope="col">
                {weekday}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {calendar.weeks.map((week, weekIndex) => (
            <tr key={weekIndex}>
              {week.map((cell, dayIndex) => (
                <td key={dayIndex}>
                  {cell.day !== null && (
                    <>
                      <span
                        className={[
                          styles.date,
                          cell.practiced ? styles.practiced : '',
                          cell.today ? styles.today : '',
                          cell.presentation ? styles.presentation : '',
                        ].join(' ')}
                        aria-current={cell.today ? 'date' : undefined}
                      >
                        {cell.day}
                      </span>
                      <span className={styles.dateNote}>{dateNote(cell)}</span>
                    </>
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

// 날짜 아래 작은 글: 발표일 · 오늘(연습했으면 '오늘 연습')
function dateNote(cell: CalendarDay): string {
  if (cell.presentation) return '발표';
  if (cell.today) return cell.practiced ? '오늘 연습' : '오늘';
  return '';
}
