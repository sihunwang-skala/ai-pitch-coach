// pages/Qa/QaPage.tsx — 질의응답 연습 화면 (피그마 v4 '질의응답 연습'). AI가 목소리로 묻고, 목소리로 답함
// 평가위원 6명은 동그라미 아래 이름표로, 남은 시간은 카드 머리 오른쪽에 작은 시계와 함께 (피그마 12/2). 위쪽 평가위원 줄은 없앰
// 가운데에는 동그라미(QaOrb) — AI가 질문하는 동안 뾰족한 모양이 움직임. 큰 시계와 소리 막대는 없앰 (12/2)
// 버튼은 셋, 모두 동그란 그림 버튼: 연습 시작하기(▶) → (누르면 사라지고 3초를 셈) → 답변 끝내기(■) · 오른쪽 끝에 연습 끝내기. 제목 왼쪽에는 뒤로가기(시작 전 화면으로)
// 들어오면 마이크 확인 창(QaMicDialog)이 먼저 뜸. 첫 연습이면 본 질문 전에 연습 질문(마이크 확인 + 일반 질문 2개)이 오고,
// 그동안은 '연습' 표시를 하고 남은 시간은 줄지 않으며 질문 수·평가위원에 넣지 않음 (#201, #202 리뷰)
// 다시 듣기 · 건너뛰기 버튼은 없음 — 건너뛰기는 없애기로 했고, 다시 듣기는 "다시 말씀해 주세요"라고 말하면 음성 쪽이 처리 (11/24)
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Navigate, useNavigate, useParams } from 'react-router';
import { PageHero } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { CountdownBeeper } from '@/lib/audio/countdownBeep';
import { IS_QA_AVAILABLE } from '@/lib/qaTransport';
import { QA_MESSAGES } from '@/lib/qaVoiceTransport';
import { getProposalNotice } from '@/pages/Documents/documentRows';
import { useRequirementContext } from '@/pages/Documents/useRequirementContext';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import shared from '@/pages/Rehearsal/shared.module.css';
import { useCountdown } from '@/pages/Rehearsal/useCountdown';
import { paths } from '@/paths';
import { useAttemptsQuery } from '@/queries/attempts';
import { useDocumentsQuery } from '@/queries/documents';
import { useProposalQuery } from '@/queries/proposals';
import { formatClock } from '@/utils/duration';
import { parseId } from '@/utils/params';
import { QaConnecting } from './components/QaConnecting';
import { QaDoneDialog } from './components/QaDoneDialog';
import { QaEndConfirmDialog } from './components/QaEndConfirmDialog';
import { QaMicDialog } from './components/QaMicDialog';
import { QaOrb, type QaOrbMode } from './components/QaOrb';
import styles from './QaPage.module.css';
import { COUNTDOWN_SEC, EVALUATORS, getPracticeMin, getShortName } from './qaConfig';
import { isQaLocked } from './qaLock';
import {
  getEnding,
  getRemainingSec,
  isPracticeRunning,
  isTimeShort,
  shouldEndOnTimeUp,
  type QaEnding,
  type QaPhase,
} from './qaSession';
import { useMicCheck } from './useMicCheck';
import { useQaSession } from './useQaSession';

// 끝난 뒤 카드 제목
const ENDED_TITLE: Record<QaEnding, string> = {
  finished: '연습을 마쳤어요',
  notStarted: '연습을 시작하지 못했어요',
  interrupted: '연습이 중간에 끊겼어요',
};

// 카드 제목 — 지금 무엇을 하는 중인지. asker = 지금 묻는 평가위원 이름 (모르면 'AI 평가위원')
// warmup = 본 질문 전의 연습 질문 중
function getCardTitle(phase: QaPhase, asker: string, ending: QaEnding, warmup: boolean): string {
  if (phase === 'idle') return '준비되면 연습 시작하기를 눌러 주세요';
  if (phase === 'counting') return '곧 질의응답을 시작해요';
  if (warmup && phase === 'asking') return '연습 질문을 듣는 중';
  if (warmup && phase === 'answering') return '연습 질문에 답하는 중';
  if (phase === 'thinking') return '다음 질문을 준비하는 중';
  if (phase === 'ending') return '이번 연습의 종료를 확인하는 중';
  if (phase === 'asking') return `${asker}의 질문을 듣는 중`;
  if (phase === 'answering') return `${asker}의 질문에 답하는 중`;
  return ENDED_TITLE[ending];
}

// 가운데 동그라미가 보여 줄 모습
function getOrbMode(phase: QaPhase): QaOrbMode {
  if (phase === 'counting') return 'counting';
  if (phase === 'asking') return 'speaking'; // AI가 말하는 중
  if (phase === 'answering') return 'listening'; // 내가 답하는 중
  return 'idle';
}

// 제목 아래 안내 문구
function getHint(phase: QaPhase, warmup: boolean): string {
  if (phase === 'idle')
    return `연습 시작하기를 누르면 ${COUNTDOWN_SEC}초를 센 뒤 첫 질문이 나와요.`;
  if (phase === 'ending') return '마이크 녹음을 마쳤어요.';
  if (phase === 'counting') {
    return `마이크 앞에서 준비해 주세요. ${COUNTDOWN_SEC}초 뒤에 첫 질문이 나와요.`;
  }
  if (warmup) return '연습이에요. 채점하지 않아요.';
  return '질문은 음성으로만 들려줘요. 글자는 연습이 끝난 뒤 리포트에서 볼 수 있어요.';
}

export function QaPage() {
  const params = useParams();
  const proposalId = parseId(params.proposalId);
  if (proposalId === null) return <NotFoundPage />;
  return <QaGate proposalId={proposalId} />;
}

// 연습 화면의 틀: 짙은 머리(제안 이름 칩 · 뒤로가기 · 제목 · 설명) 아래에 내용
// 준비하는 동안의 회색 자리(QaConnecting)와 연습 화면이 같은 틀을 써서, 준비가 끝나도 머리가 그대로 있음
function QaFrame({ proposalId, children }: { proposalId: number; children: ReactNode }) {
  const navigate = useNavigate();
  return (
    <PageHero
      eyebrow={<ProposalSwitch proposalId={proposalId} />}
      beforeTitle={
        // 제목 왼쪽 뒤로가기: 시작 전 화면(진행 방법 + 내가 추가한 질문)으로 돌아감 (피그마 v4 'button.back')
        // 연습 중에 눌러도 됨 — 화면을 떠나면 useQaSession이 음성 통로를 닫음
        <button
          type="button"
          className={styles.back}
          aria-label="내 질문으로 돌아가기"
          onClick={() => navigate(paths.qa(proposalId))}
        >
          {/* 왼쪽 꺾쇠 (16px) */}
          <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
            <path
              d="M10 3 5 8l5 5"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </button>
      }
      title="질의응답 연습"
      subtitle="AI 평가위원이 음성으로 묻고, 발표자가 음성으로 답해요."
    >
      {children}
    </PageHero>
  );
}

// 남은 시간 옆의 작은 원 시계 — 남은 만큼만 채워짐. fraction = 남은 시간 ÷ 전체 시간 (0~1)
function TimeClock({ fraction }: { fraction: number }) {
  const rest = Math.min(1, Math.max(0, fraction));
  // 맨 위에서 시작해 시계 방향으로 rest만큼 채운 부채꼴. 끝점은 각도로 구함 (가운데 12,12 · 반지름 9)
  const angle = Math.PI * 2 * rest;
  const x = 12 + 9 * Math.sin(angle);
  const y = 12 - 9 * Math.cos(angle);
  return (
    <svg viewBox="0 0 24 24" className={styles.clock} aria-hidden="true">
      <circle cx="12" cy="12" r="11" className={styles.clockBack} />
      {rest >= 1 ? (
        <circle cx="12" cy="12" r="9" className={styles.clockFill} />
      ) : (
        <path
          d={`M12 12 L12 3 A9 9 0 ${rest > 0.5 ? 1 : 0} 1 ${x.toFixed(2)} ${y.toFixed(2)} Z`}
          className={styles.clockFill}
        />
      )}
    </svg>
  );
}

// 카드 아래 '알아 두세요' 줄 — 시작 전과 준비하는 동안 보여 줌
function QaTip() {
  return (
    <p className={styles.tip}>
      알아 두세요 · 질문을 못 들었으면 “다시 말씀해 주세요”라고 말하면 돼요 · 답이 길어지거나 주제를
      벗어나면 평가위원이 끼어들 수 있어요
    </p>
  );
}

// 연습 화면을 그리기 전에 잠겼는지부터 봄
// Qa를 먼저 그리면 화면이 뜨자마자 마이크 권한을 묻기 때문에, 잠긴 제안인데 권한 창이 뜰 수 있음 (승민 님 #101 리뷰)
// 제안서가 없을 때도 같음: 시작하면 접속권 API가 409라서 시작 전 화면으로 돌려보냄 (거기서 자료 올리기로 안내)
function QaGate({ proposalId }: { proposalId: number }) {
  const attempts = useAttemptsQuery(proposalId);
  const documents = useDocumentsQuery(proposalId);
  const proposal = useProposalQuery(proposalId);
  const requirement = useRequirementContext(proposalId); // 제안 전략마다 필수 자료가 다름 (12/3)
  // 회차 목록·문서 목록·제안(연습 시간)·필수 자료 판단을 받는 동안: 연습 화면 자리를 회색으로 (피그마 '질의응답 연습 · 연결 중 (회색)')
  // 제안도 기다림 — 안 기다리면 남은 시간이 기본값(분)으로 보였다가 제안에 정한 시간으로 바뀜 (12/3 테스트 피드백)
  if (attempts.isPending || documents.isPending || proposal.isPending || requirement.isPending) {
    return (
      <QaFrame proposalId={proposalId}>
        <div className={styles.page}>
          <QaConnecting />
          <QaTip />
        </div>
      </QaFrame>
    );
  }
  // 잠겨 있는데 주소로 바로 들어왔으면 시작 전 화면으로 돌려보냄 (거기서 잠김 화면을 보여 줌)
  if (isQaLocked(attempts.data)) return <Navigate to={paths.qa(proposalId)} replace />;
  // 문서 목록을 못 받았으면 막지 않음 (그래도 제안서가 없으면 서버 409로 알게 됨)
  if (
    documents.data !== undefined &&
    getProposalNotice(documents.data, requirement.context) !== null
  ) {
    return <Navigate to={paths.qa(proposalId)} replace />;
  }
  return <Qa key={proposalId} proposalId={proposalId} />;
}

function Qa({ proposalId }: { proposalId: number }) {
  const navigate = useNavigate();
  // 들어왔을 때 뜨는 마이크 확인 창을 닫았는지. 창이 열려 있는 동안만 마이크를 잡아 두고 소리 크기를 잼
  // (창은 연습을 시작하기 전에 닫히고 다시 열리지 않아서, 연습 녹음이 마이크를 잡을 때는 이미 꺼져 있음)
  const [consent, setConsent] = useState(false);
  const [isMicClosed, setIsMicClosed] = useState(false);
  const mic = useMicCheck(IS_QA_AVAILABLE, !isMicClosed); // 쓸 수 없는 화면에서는 마이크 권한을 묻지 않음
  // 창에서 고른 마이크로 연습함
  const { state, sessionSec, start, begin, finishAnswer, end } = useQaSession({
    proposalId,
    micDeviceId: mic.chosenId,
  });
  const { data: proposal } = useProposalQuery(proposalId);
  const practiceMin = getPracticeMin(proposal?.qaMinutes); // 제안에 정한 질의응답 시간
  const { phase } = state;
  // 마이크를 확인하는 동안(시작 전)에는 연습 화면 자리를 회색으로 — 그 위에 마이크 확인 창이 떠 있음
  const isPreparing = phase === 'idle' && IS_QA_AVAILABLE && mic.status === 'checking';
  const ending = getEnding(state);
  // 본 질문이 오가는 중 (연습 질문 중에는 아님) — 남은 시간이 줄고 평가위원 색·진행 상황을 보여 줌
  const isRunning = isPracticeRunning(state);
  // 연습 시작하기를 누른 뒤부터 끝내기 전까지 (3초 세기 · 연습 질문 포함) — 이때 답변 끝내기와 연습 끝내기가 보임
  const isStarted = phase !== 'idle' && phase !== 'ending' && phase !== 'ended';
  const reportPath = state.reportTarget ? paths.qaReport(proposalId, state.reportTarget) : null;
  // 연습 시작하기를 누르면 3초를 세고, 다 세면 연습을 시작함
  const countdown = useCountdown(COUNTDOWN_SEC, phase === 'counting', begin);
  // 세는 동안 초마다 '띵', 다 세면 조금 높은 '띵' (12/3 테스트 피드백). 리허설 녹화 카운트다운에는 소리를 넣지 않아서 여기서만
  // 숫자가 0이 되는 그림에서도 phase는 아직 'counting'이라 시작 소리까지 남
  const beeperRef = useRef<CountdownBeeper | null>(null);
  useEffect(() => {
    if (phase !== 'counting') return;
    beeperRef.current ??= new CountdownBeeper();
    beeperRef.current.beep(countdown);
  }, [phase, countdown]);
  useEffect(() => {
    if (phase === 'counting') return;
    beeperRef.current?.close();
    beeperRef.current = null;
  }, [phase]);

  const asker = EVALUATORS.find((item) => item.key === state.evaluator)?.name ?? 'AI 평가위원';
  // 본 질문이 오가는 중 (묻는 위원을 진하게). 연습 질문은 평가위원이 묻는 게 아니라 켜지 않음
  const isSpeaking = !state.warmup && (phase === 'asking' || phase === 'answering');
  const remainingSec = getRemainingSec(practiceMin * 60, sessionSec);
  // 연습 시간이 다 됐는지. sessionSec는 다시 시작할 때만 0이 되므로, 끝난 뒤에도 '시간이 다 돼서 끝났는지' 알 수 있음
  const isTimeUp = remainingSec === 0;

  // 남은 시간이 0이 되면 연습을 자동으로 끝냄 (답하는 중이었어도 끝냄 — 실제 질의응답도 시간이 되면 끊김)
  // AI 평가위원이 말하는 중이면 그 말이 끝난 뒤에 끝냄 (말 도중에 창이 뜨지 않게, 12/4 QA 20번)
  const endsNow = shouldEndOnTimeUp(state, isTimeUp);
  useEffect(() => {
    if (endsNow) end();
  }, [endsNow, end]);

  // 연습 끝내기를 눌러 '정말 끝낼까요?' 창이 떠 있는지. 시작한 동안에만 열림 (시간이 다 돼 끝나면 창도 사라짐)
  const [isEndAsked, setIsEndAsked] = useState(false);
  const isEndConfirmOpen = isEndAsked && isStarted;

  // 스페이스로 답변 끝내기 (마우스로 버튼을 찾지 않아도 되게)
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.code !== 'Space' || event.repeat) return; // 꾹 누르고 있을 때 되풀이되는 것은 무시
      if (phase !== 'answering') return; // 답하는 중이 아니면 스페이스는 평소처럼 동작
      if (isEndConfirmOpen) return; // 끝낼지 묻는 창이 떠 있으면 그 창의 버튼이 먼저
      // 글을 적는 칸에서는 스페이스가 띄어쓰기여야 함
      if (event.target instanceof HTMLElement && event.target.closest('input, textarea')) return;
      // 원래 동작을 막음: 화면이 아래로 내려가는 것, 방금 누른 버튼에 포커스가 남아 그 버튼이 다시 눌리는 것
      event.preventDefault();
      finishAnswer();
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [phase, finishAnswer, isEndConfirmOpen]);

  // 끝냈을 때 창을 닫았는지. 닫으면 창 뒤의 '연습을 마쳤어요' 카드(다시 연습하기)가 보임
  const [isDoneClosed, setIsDoneClosed] = useState(false);
  const isDoneOpen = phase === 'ended' && state.error === null && !isDoneClosed;
  // 제안서가 없어서 접속권을 못 받음 (서버 409 QA_NEEDS_PROPOSAL) — Q&A #272부터는 안 오지만 안전망으로 남겨 둠
  const needsProposal = state.error === QA_MESSAGES.needsProposal;

  // 쓸 수 없는 화면(준비 중)에서는 마이크를 묻지 않아서 창도 안 띄움
  const isMicOpen = IS_QA_AVAILABLE && phase === 'idle' && !isMicClosed;

  // '정말 끝낼까요?'에서 끝내기를 눌렀을 때
  function handleEndConfirm() {
    setIsEndAsked(false);
    end();
  }

  // '다시 연습하기'를 눌렀을 때
  function handleRetry() {
    setIsDoneClosed(false);
    setIsEndAsked(false); // 시간이 다 돼 끝났을 때 묻던 창이 다시 뜨지 않게
    start();
  }

  return (
    <QaFrame proposalId={proposalId}>
      {isPreparing ? (
        <div className={styles.page}>
          <QaConnecting />
          <QaTip />
        </div>
      ) : (
        <div className={styles.page}>
          <section className={styles.card}>
            {/* 카드 머리 — 왼쪽: 제목과 안내 한 줄 / 오른쪽: 녹음 중 칩과 남은 연습 시간 */}
            <div className={styles.cardHead}>
              <div className={styles.headText}>
                <h2 className={styles.cardTitle}>
                  {getCardTitle(phase, asker, ending, state.warmup)}
                </h2>
                {phase !== 'ended' && <p className={styles.hint}>{getHint(phase, state.warmup)}</p>}
              </div>
              {phase === 'answering' && (
                <span className={`${shared.chip} ${shared.bad} ${styles.recChip}`}>녹음 중</span>
              )}
              {phase !== 'ended' && (
                <span
                  className={`${styles.timeLeft} ${isRunning && isTimeShort(remainingSec) ? styles.timeShort : ''}`}
                >
                  <TimeClock fraction={remainingSec / (practiceMin * 60)} />
                  <span className={styles.hidden}>남은 시간</span>
                  <strong>{formatClock(remainingSec)}</strong>
                </span>
              )}
            </div>

            {phase !== 'ended' && (
              <>
                {/* data-tone = 지금 묻는 평가위원 → 동그라미와 켜진 이름표의 색 (연습 중이 아니면 기본 색) */}
                <div
                  className={styles.stage}
                  data-tone={isRunning ? (state.evaluator ?? undefined) : undefined}
                >
                  {/* 가운데 동그라미 — 3초 세는 동안에는 안에 숫자, AI가 질문하는 동안에는 뾰족한 모양이 움직임 */}
                  <QaOrb mode={getOrbMode(phase)} countdown={countdown} />
                  {/* 평가위원 6명 — 지금 묻는 위원만 채움 */}
                  <ul className={styles.tags} aria-label="AI 평가위원">
                    {EVALUATORS.map((item) => {
                      const isAsking = isSpeaking && item.key === state.evaluator;
                      return (
                        <li
                          key={item.key}
                          className={`${styles.tag} ${isAsking ? styles.tagOn : ''}`}
                          aria-current={isAsking ? 'true' : undefined}
                        >
                          {getShortName(item)}
                        </li>
                      );
                    })}
                  </ul>
                </div>

                {phase === 'idle' && IS_QA_AVAILABLE && (
                  <label className={styles.voiceConsent}>
                    <input
                      type="checkbox"
                      checked={consent}
                      onChange={(e) => setConsent(e.target.checked)}
                    />
                    이번 연습에서 음성, 전사와 제안 자료를 OpenAI에 보내 질문·평가를 생성하는 데
                    동의해요. 외부 서비스의 보관 기간은 이 화면에서 확인할 수 없어요.
                  </label>
                )}
                {/* 아래 줄 — 가운데: 시작 전에는 연습 시작하기(▶), 시작한 뒤에는 답변 끝내기(■) / 오른쪽 끝: 연습 끝내기 */}
                <div className={styles.buttons}>
                  <p className={styles.notice} role="status">
                    {phase === 'idle' &&
                      !IS_QA_AVAILABLE &&
                      '질의응답 연습은 준비 중이에요. 음성 연결이 끝나면 시작할 수 있어요.'}
                    {/* 마이크 확인 창을 닫은 뒤에도 왜 못 누르는지 알 수 있게 */}
                    {phase === 'idle' && IS_QA_AVAILABLE && mic.status === 'blocked' && (
                      <span className={shared.error}>
                        마이크를 쓸 수 없어요. 브라우저 설정에서 마이크를 허용해 주세요.
                      </span>
                    )}
                  </p>
                  {phase === 'idle' ? (
                    <button
                      type="button"
                      className={styles.round}
                      disabled={!consent || !IS_QA_AVAILABLE || mic.status !== 'ready'}
                      onClick={start}
                    >
                      <span className={styles.roundCircle}>
                        {/* 재생 세모 */}
                        <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
                          <path
                            d="M8 5.5v13a1 1 0 0 0 1.5.86l10.5-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"
                            fill="currentColor"
                          />
                        </svg>
                      </span>
                      연습 시작하기
                    </button>
                  ) : (
                    // 시작한 뒤: 답변 끝내기 (답하는 중에만 켜짐)
                    <button
                      type="button"
                      className={styles.round}
                      disabled={phase !== 'answering'}
                      onClick={finishAnswer}
                    >
                      <span className={styles.roundCircle}>
                        {/* 정지 네모 */}
                        <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
                          <rect x="5" y="5" width="14" height="14" rx="3" fill="currentColor" />
                        </svg>
                      </span>
                      답변 끝내기
                    </button>
                  )}
                  <div className={styles.buttonsEnd}>
                    {isStarted && (
                      <button
                        type="button"
                        className={`${styles.round} ${styles.roundSmall}`}
                        onClick={() => setIsEndAsked(true)}
                      >
                        <span className={styles.roundCircle}>
                          {/* 문 밖으로 나가는 화살표 */}
                          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
                            <path
                              d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"
                              fill="none"
                              stroke="currentColor"
                              strokeWidth="2"
                              strokeLinecap="round"
                              strokeLinejoin="round"
                            />
                          </svg>
                        </span>
                        연습 끝내기
                      </button>
                    )}
                  </div>
                </div>
              </>
            )}

            {/* 끝낸 뒤 */}
            {phase === 'ended' && (
              <div className={styles.ended}>
                {/* 오류 문장은 서버·통로가 준 그대로 (무엇 때문인지는 제목이 말함) */}
                {state.error !== null && (
                  <p className={shared.error} role="alert">
                    {state.error}
                  </p>
                )}
                {/* 시작도 못 했으면 답변 수·리포트는 의미가 없어서 다시 연습하기만 */}
                {ending !== 'notStarted' && (
                  <p className={shared.text}>
                    {ending === 'finished' && isTimeUp && '연습 시간이 다 돼서 끝났어요. '}
                    답변 {state.answeredCount}개를 마쳤어요. AI 평가위원이 끼어든 횟수는{' '}
                    {state.interjectionCount}번이에요.
                  </p>
                )}
                <div className={shared.actions}>
                  {(reportPath || ending === 'interrupted') && (
                    <button
                      type="button"
                      className={shared.primary}
                      onClick={() => navigate(reportPath ?? paths.qaReport(proposalId))}
                    >
                      {reportPath ? '질의응답 리포트 보기' : '최근 리포트 보기'}
                    </button>
                  )}
                  {/* 제안서가 없어 못 시작함: 다시 해도 같아서 자료 올리기로 가는 버튼만 */}
                  {needsProposal ? (
                    <button
                      type="button"
                      className={shared.primary}
                      onClick={() => navigate(paths.documents(proposalId))}
                    >
                      자료 올리기로 가기
                    </button>
                  ) : (
                    <button
                      type="button"
                      className={ending === 'notStarted' ? shared.primary : shared.outline}
                      onClick={handleRetry}
                    >
                      다시 연습하기
                    </button>
                  )}
                </div>
              </div>
            )}
          </section>

          {/* 카드 아래 줄 — 시작 전: 알아 둘 것 / 연습 중: 진행 상황 */}
          {phase === 'idle' && <QaTip />}
          {isRunning && (
            <p className={styles.footerText}>
              답변 {state.answeredCount}개 저장됨 · 연습 시간 {practiceMin}분 중{' '}
              {formatClock(sessionSec)} 지남
            </p>
          )}
        </div>
      )}

      {/* 들어왔을 때: 마이크 확인 창 (권한이 막혔으면 다시 확인 버튼) */}
      {isMicOpen && (
        <QaMicDialog proposalId={proposalId} mic={mic} onClose={() => setIsMicClosed(true)} />
      )}

      {/* 연습 끝내기를 눌렀을 때: 정말 끝낼지 묻는 창 */}
      {isEndConfirmOpen && (
        <QaEndConfirmDialog onConfirm={handleEndConfirm} onCancel={() => setIsEndAsked(false)} />
      )}

      {/* 연습을 끝냈을 때 창 */}
      {isDoneOpen && (
        <QaDoneDialog
          reportPath={reportPath}
          proposalId={proposalId}
          answeredCount={state.answeredCount}
          isTimeUp={isTimeUp}
          onClose={() => setIsDoneClosed(true)}
        />
      )}
    </QaFrame>
  );
}
