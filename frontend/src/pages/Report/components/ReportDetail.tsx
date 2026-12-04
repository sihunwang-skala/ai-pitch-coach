// pages/Report/components/ReportDetail.tsx — 리포트의 확인 항목 카드와 접힌 상세 (W-F2, 작업 명세 F3)
// 확인 항목 카드(StrategyChecks): 유형 · 핵심 결과 표, '공통 기준 펼쳐 보기'로 공통 기준 확인 항목이 이어서 나옴 (12/4 인서 님)
// 접힌 상세(ReportDetail)를 펼치면 (12/4 인서 님 순서)
// ① 항목별 점수 · 말하기와 참고 지표 — 따로 펼치지 않아도 바로 보임
// ② 근거 카드 셋(빠뜨린 메시지 · 숫자 대조 · 내 말버릇) — 숫자 대조의 시각을 누르면 그 발언부터 재생
// ③ 메시지별 결과 — 시각(누르면 원음) 또는 보류 사유, 고른 목표, '이 문장 다시 말하기'
// 이번 발표 점수는 첫 화면 '이번 회차에서 고칠 것' 맨 왼쪽에 둠 (12/4 인서 님)
import { useId, useState } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import {
  type CheckRow,
  checkRows,
  checkSummary,
  contextLabel,
  messageRows,
  observationText,
  strategyRows,
  strategyScene,
} from '../coachingRules';
import type { ReportWithScenes } from '../sceneTypes';
import { EvidenceCards, SeekButton } from './EvidenceCards';
import { ItemScores } from './ItemScores';
import styles from './ReportDetail.module.css';

interface ReportDetailProps {
  report: ReportWithScenes;
  canSeek: boolean;
  onSeek: (sec: number) => void;
  onPractice: ((messageId: string) => void) | null; // 내보내기 문서에서는 null
  defaultOpen?: boolean; // 내보내기(PDF·그림)는 펼친 채로
}

export function ReportDetail({
  report,
  canSeek,
  onSeek,
  onPractice,
  defaultOpen = false,
}: ReportDetailProps) {
  const [isOpen, setIsOpen] = useState(defaultOpen);
  const panelId = useId();

  return (
    <section className={styles.detail}>
      <h2 className={styles.heading}>
        <button
          type="button"
          className={styles.toggle}
          aria-expanded={isOpen}
          aria-controls={panelId}
          onClick={() => setIsOpen((open) => !open)}
        >
          <span>자세히 보기 · 기준 · 근거 · 항목별 점수</span>
          <span className={styles.toggleHint}>{isOpen ? '접기 ⌃' : '펼쳐 보기 ⌄'}</span>
        </button>
      </h2>
      {/* 접혀 있어도 자리는 두고 hidden으로 숨김 → aria-controls가 늘 이 칸을 가리킴 */}
      {/* 펼치면 항목별 점수 카드가 바로(따로 펼치지 않아도) 위에, 근거 카드 셋이 그 아래 (12/4 인서 님) */}
      <div id={panelId} className={styles.panel} hidden={!isOpen}>
        <ItemScores
          rubricVersion={report.header.rubricVersion}
          items={report.items}
          score={report.score}
          evidence={report.evidence}
          canSeek={canSeek}
          onSeek={onSeek}
          withEvidence={false}
          collapsible={false}
        />
        <h3 className={styles.subheading}>근거 · 빠뜨린 메시지 · 숫자 대조 · 내 말버릇</h3>
        <EvidenceCards evidence={report.evidence} canSeek={canSeek} onSeek={onSeek} />
        <MessageList report={report} canSeek={canSeek} onSeek={onSeek} onPractice={onPractice} />
      </div>
    </section>
  );
}

type CheckSectionProps = Pick<ReportDetailProps, 'report' | 'canSeek' | 'onSeek'> & {
  defaultOpen?: boolean; // 내보내기(PDF·그림)는 공통 기준까지 펼친 채로
};

// ① 확인 항목 카드 — 그 회차를 분석할 때 쓴 기준(report.context). 지금 제안의 유형이 아님
// 위: 유형 · 핵심 결과(설득형 R1·R2 / 청중 참여형 P1·P2, 발언 듣기 버튼) (#409 W-F2)
// 아래 '공통 기준 펼쳐 보기'를 누르면 같은 카드 안에 공통 기준 확인 항목이 이어서 나옴 (12/4 인서 님)
// 유형 기준이 없는 회차(옛 리포트)는 공통 기준만 — 머리와 펼쳐 보기 버튼
// 표는 결과(아이콘 + 충족·미충족·판단 보류) · 확인 항목 · 근거 세 칸, 머리 오른쪽에 상태별 개수 (12/4 QA 25번)
export function StrategyChecks({
  report,
  canSeek,
  onSeek,
  defaultOpen = false,
}: CheckSectionProps) {
  const titleId = useId();
  const panelId = useId();
  const [isOpen, setIsOpen] = useState(defaultOpen);
  const strategy = strategyRows(report);
  const ids = new Set(strategy.map((row) => row.id));
  const common = checkRows(report).filter((row) => !ids.has(row.id));
  const hasStrategy =
    report.context?.some((context) => ['request', 'engagement'].includes(context)) ?? false;
  // 유형 항목만 있고 공통 항목이 없으면 펼칠 것이 없음
  const hasCommon = !(common.length === 0 && strategy.length > 0);
  if (!hasStrategy && !hasCommon) return null;

  return (
    <section className={styles.card} aria-labelledby={titleId}>
      {hasStrategy ? (
        <>
          <CheckHead
            id={titleId}
            title={`${contextLabel(report.context)} · 핵심 결과`}
            rows={strategy}
          />
          <CheckTable rows={strategy} report={report} withScene canSeek={canSeek} onSeek={onSeek} />
        </>
      ) : (
        <CheckHead id={titleId} title="공통 기준 확인 항목" rows={common} />
      )}
      {hasCommon && (
        <>
          <div id={panelId} className={styles.commonPanel} hidden={!isOpen}>
            {hasStrategy && <CheckHead title="공통 기준 확인 항목" rows={common} sub />}
            <CheckTable rows={common} report={report} canSeek={canSeek} onSeek={onSeek} />
          </div>
          <button
            type="button"
            className={styles.moreToggle}
            aria-expanded={isOpen}
            aria-controls={panelId}
            onClick={() => setIsOpen((open) => !open)}
          >
            {isOpen ? '접기 ⌃' : '공통 기준 펼쳐 보기 ⌄'}
          </button>
        </>
      )}
    </section>
  );
}

// 표 머리 — 제목 + 오른쪽에 상태별 개수 칩
function CheckHead({
  id,
  title,
  rows,
  sub = false,
}: {
  id?: string;
  title: string;
  rows: CheckRow[];
  sub?: boolean; // 같은 카드 안 둘째 표(공통 기준)의 머리
}) {
  const Heading = sub ? 'h4' : 'h3';
  return (
    <header className={`${styles.checkHead} ${sub ? styles.checkHeadSub : ''}`}>
      <Heading id={id} className={styles.cardTitle}>
        {title}
      </Heading>
      {rows.length > 0 && (
        <ul className={styles.checkSummary}>
          {checkSummary(rows).map((part) => (
            <li key={part.status} className={`${shared.chip} ${shared[part.tone]}`}>
              {part.status} {part.count}
            </li>
          ))}
        </ul>
      )}
    </header>
  );
}

// 결과 · 확인 항목 · 근거 세 칸 표. withScene: 유형 핵심 결과 — 그 발언 듣기 버튼과 손짓 안내
function CheckTable({
  rows,
  report,
  withScene = false,
  canSeek,
  onSeek,
}: {
  rows: CheckRow[];
  report: ReportWithScenes;
  withScene?: boolean;
  canSeek: boolean;
  onSeek: (sec: number) => void;
}) {
  if (rows.length === 0)
    return <p className={styles.sub}>이 회차에는 유형별 확인 항목이 없어요.</p>;
  return (
    <table className={styles.checkTable}>
      <thead>
        <tr>
          <th scope="col">결과</th>
          <th scope="col">확인 항목</th>
          <th scope="col">근거</th>
        </tr>
      </thead>
      <tbody>
        {/* 같은 항목(P1 질문 여러 번)이 여러 줄일 수 있어서 순서를 붙임 */}
        {rows.map((row, index) => {
          const scene = withScene ? strategyScene(report, row) : null;
          return (
            <tr key={`${index}-${row.id}`}>
              <td className={styles.checkResult}>
                <span className={`${styles.checkStatus} ${styles[row.tone]}`}>
                  <CheckIcon tone={row.tone} />
                  {row.status}
                </span>
              </td>
              <th scope="row" className={styles.checkLabel}>
                {row.label}
              </th>
              <td className={styles.checkEvidence}>
                <div className={styles.evidenceLines}>
                  {row.quote !== null && <p className={styles.quote}>“{row.quote}”</p>}
                  {row.reason !== null && <p className={styles.sub}>{row.reason}</p>}
                  {row.wait !== null && <p className={styles.sub}>{row.wait}</p>}
                  {row.note !== null && <p className={styles.sub}>{row.note}</p>}
                  {[row.quote, row.reason, row.wait, row.note].every((part) => part === null) && (
                    <p className={styles.sub}>–</p>
                  )}
                  {scene && (
                    <>
                      <SeekButton
                        sec={scene.startSec}
                        label="발언 듣기"
                        canSeek={canSeek}
                        onSeek={onSeek}
                      />
                      {scene.gesture && (
                        <p className={styles.sub}>
                          이 발언 구간에서 손 움직임을 감지했어요.{' '}
                          {row.id === 'P1'
                            ? '질문을 건넨 순간과 동작이 맞는지 영상에서 확인해 보세요.'
                            : '요청을 설명한 순간과 동작이 맞는지 영상에서 확인해 보세요.'}
                        </p>
                      )}
                    </>
                  )}
                </div>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

// 결과 칸의 동그란 아이콘 — 충족 ✓ · 미충족 ✕ · 판단 보류 –
function CheckIcon({ tone }: { tone: CheckRow['tone'] }) {
  return (
    <svg
      className={styles.checkIcon}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx="8" cy="8" r="7" strokeWidth="1.5" />
      {tone === 'good' && <path d="M5 8.2l2 2L11 6" />}
      {tone === 'bad' && <path d="M5.8 5.8l4.4 4.4M10.2 5.8l-4.4 4.4" />}
      {tone === 'neutral' && <path d="M5.5 8h5" />}
    </svg>
  );
}

// ② 메시지별 결과
function MessageList({
  report,
  canSeek,
  onSeek,
  onPractice,
}: {
  report: ReportWithScenes;
  canSeek: boolean;
  onSeek: (sec: number) => void;
  onPractice: ((messageId: string) => void) | null;
}) {
  const rows = messageRows(report);
  if (rows.length === 0) return null;
  return (
    <section className={styles.card}>
      <h3 className={styles.cardTitle}>메시지별 결과</h3>
      <ul className={styles.list}>
        {rows.map((row) => (
          <li key={row.messageId} className={styles.item}>
            <p className={styles.itemLabel}>“{row.text ?? '메시지 글을 찾지 못했어요'}”</p>
            <p className={styles.sub}>
              {row.t0 === null ? (
                row.hold
              ) : (
                <SeekButton sec={row.t0} label="장면 보기" canSeek={canSeek} onSeek={onSeek} />
              )}
            </p>
            {row.observed !== null && <p className={styles.sub}>{row.observed}</p>}
            {row.plan !== null && (
              <PlanBox instruction={row.plan.instruction} observation={row.observation} />
            )}
            {onPractice !== null && (
              <button
                type="button"
                className={styles.practice}
                onClick={() => onPractice(row.messageId)}
              >
                이 문장 다시 말하기
              </button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

const RESULT_TONE = { OBSERVED: 'good', NOT_OBSERVED: 'warn', UNAVAILABLE: 'neutral' } as const;

// 내가 고른 목표와 그 결과 칩
function PlanBox({
  instruction,
  observation,
}: {
  instruction: string;
  observation: ReturnType<typeof messageRows>[number]['observation'];
}) {
  return (
    <div className={styles.plan}>
      <p className={styles.planHead}>
        <span className={styles.planLabel}>고른 목표</span>
        {instruction}
      </p>
      {observation !== null && (
        <span className={`${shared.chip} ${shared[RESULT_TONE[observation.status]]}`}>
          {observationText(observation)}
        </span>
      )}
    </div>
  );
}
