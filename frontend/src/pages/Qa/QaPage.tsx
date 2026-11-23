// pages/Qa/QaPage.tsx — 질의응답 연습 (피그마 v4 '질의응답 연습'). AI가 목소리로 묻고, 목소리로 답함
// 순서: 질의응답 시작하기 → 5초 세기 → AI 질문(듣는 동안 마이크 꺼짐) → 질문이 끝나면 바로 답변 → 답변 끝내기 → 다음 질문 … → 연습 끝내기
// '말하기' 버튼은 없음 — 실제 질의응답처럼 질문이 끝나자마자 답해야 함 (인서 11/23)
// 피그마와 다른 점: 평가위원 줄 대신 질문 종류(일반·꼬리질문·끼어들기)를 보여 줌 — 음성 쪽에 평가위원 구분이 없어서
import { useEffect } from 'react';
import { useNavigate, useParams } from 'react-router';
import { PageHero } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { IS_QA_AVAILABLE } from '@/lib/qaTransport';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import { formatClock } from '@/utils/duration';
import { useCountdown } from '@/pages/Rehearsal/useCountdown';
import { parseId } from '@/utils/params';
import styles from './QaPage.module.css';
import { KIND_LABEL, PHASE_LABEL, type QaPhase, type QuestionKind } from './qaSession';
import { useQaSession } from './useQaSession';

const KINDS: QuestionKind[] = ['normal', 'followup', 'interjection'];
const WAVE_BARS = 28; // 소리 막대 개수
const COUNTDOWN_SEC = 5; // 시작하기를 누른 뒤 세는 시간 (실시간 발표와 같음)

// 카드 제목 — 지금 무엇을 하는 중인지
const CARD_TITLE: Record<QaPhase, string> = {
  idle: '질의응답 연습을 시작할까요?',
  counting: '곧 질의응답을 시작해요',
  thinking: '다음 질문을 준비하는 중',
  asking: 'AI가 질문하는 중',
  answering: '질문에 답하는 중',
  ended: '연습을 마쳤어요',
};

export function QaPage() {
  const params = useParams();
  const proposalId = parseId(params.proposalId);
  if (proposalId === null) return <NotFoundPage />;
  return <Qa proposalId={proposalId} />;
}

function Qa({ proposalId }: { proposalId: number }) {
  const navigate = useNavigate();
  const { state, answerSec, start, begin, finishAnswer, repeatQuestion, skipQuestion, end } =
    useQaSession();
  const { phase } = state;
  const isLive = phase !== 'idle' && phase !== 'counting' && phase !== 'ended'; // 연습이 진행 중
  // 시작하기를 누르면 5초를 세고, 다 세면 연습을 시작함
  const countdown = useCountdown(COUNTDOWN_SEC, phase === 'counting', begin);

  // 스페이스로 답변 끝내기 (마우스로 버튼을 찾지 않아도 되게)
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.code !== 'Space' || event.repeat) return; // 꾹 누르고 있을 때 되풀이되는 것은 무시
      if (phase !== 'answering') return; // 답하는 중이 아니면 스페이스는 평소처럼 동작
      // 글을 적는 칸에서는 스페이스가 띄어쓰기여야 함
      if (event.target instanceof HTMLElement && event.target.closest('input, textarea')) return;
      // 원래 동작을 막음: 화면이 아래로 내려가는 것, 그리고 방금 누른 버튼(다시 듣기 등)에 포커스가 남아 그 버튼이 다시 눌리는 것
      event.preventDefault();
      finishAnswer();
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [phase, finishAnswer]);

  return (
    <PageHero
      eyebrow={<ProposalSwitch proposalId={proposalId} />}
      title="질의응답 연습"
      subtitle="AI 평가위원이 음성으로 묻고, 발표자가 음성으로 답해요."
      actions={
        isLive && (
          <div className={styles.pills}>
            <span className={styles.pill}>
              질문 <strong>{state.questionNo}</strong>
            </span>
            <span className={styles.pill} role="status">
              상태 <strong>{PHASE_LABEL[phase]}</strong>
            </span>
          </div>
        )
      }
    >
      <div className={styles.page}>
        {/* 질문 종류 — 지금 질문에 해당하는 칩만 색이 켜짐 */}
        {isLive && (
          <div className={styles.kindBar}>
            <span className={styles.kindLabel}>질문 종류</span>
            {KINDS.map((kind) => {
              const isNow = state.kind === kind;
              return (
                <span
                  key={kind}
                  className={`${styles.kind} ${isNow ? styles[kind] : ''}`}
                  aria-current={isNow ? 'true' : undefined}
                >
                  {KIND_LABEL[kind]}
                  {kind === 'followup' && isNow && ` ${state.followupDepth}/${state.followupMax}`}
                </span>
              );
            })}
            <span className={styles.kindCount}>질문 {state.questionNo}</span>
          </div>
        )}

        <section className={styles.card}>
          <div className={styles.cardHead}>
            <h2 className={styles.cardTitle}>{CARD_TITLE[phase]}</h2>
            {phase === 'answering' && (
              <span className={`${shared.chip} ${shared.bad}`}>녹음 중</span>
            )}
            {phase === 'asking' && <span className={`${shared.chip} ${shared.info}`}>질문 중</span>}
          </div>

          {/* 시작 전 */}
          {phase === 'idle' && (
            <div className={styles.intro}>
              {IS_QA_AVAILABLE ? (
                <>
                  <ol className={styles.guide}>
                    <li>시작하기를 누르면 5초 뒤에 AI가 첫 질문을 해요.</li>
                    <li>
                      질문이 끝나면 바로 녹음이 시작돼요. 실제 질의응답처럼 곧바로 답해 주세요.
                    </li>
                    <li>다 말했으면 답변 끝내기(스페이스)를 눌러 주세요.</li>
                  </ol>
                  <div className={shared.actions}>
                    <button type="button" className={shared.primary} onClick={start}>
                      질의응답 시작하기
                    </button>
                  </div>
                </>
              ) : (
                <p className={shared.text}>
                  질의응답 연습은 준비 중이에요. 음성 연결이 끝나면 여기서 바로 시작할 수 있어요.
                </p>
              )}
            </div>
          )}

          {/* 시작 전에 세는 큰 숫자 */}
          {phase === 'counting' && (
            <div className={styles.stage}>
              <p className={styles.time} role="timer" aria-live="polite">
                {countdown}
              </p>
              <p className={styles.hint}>마이크 앞에서 준비해 주세요. 곧 첫 질문이 나와요.</p>
            </div>
          )}

          {/* 연습 중 */}
          {isLive && (
            <>
              <div className={styles.stage}>
                {/* 답하는 중이 아닐 때는 00:00 — AI가 질문하는 동안 지난 답변의 시간이 남아 보이지 않게 */}
                <p className={styles.time} role="timer">
                  {formatClock(phase === 'answering' ? answerSec : 0)}
                </p>
                {/* 소리 막대 — 내가 말하거나 AI가 말하는 동안에만 움직임 (지금은 꾸밈. 진짜 소리 크기는 연결 뒤에) */}
                <div
                  className={`${styles.wave} ${phase === 'answering' || phase === 'asking' ? styles.waveOn : ''}`}
                  aria-hidden="true"
                >
                  {Array.from({ length: WAVE_BARS }, (_, index) => (
                    <span key={index} style={{ animationDelay: `${(index % 7) * 0.09}s` }} />
                  ))}
                </div>
                <p className={styles.hint}>
                  질문은 음성으로만 들려줘요. 글자는 연습이 끝난 뒤 리포트에서 볼 수 있어요.
                </p>
              </div>

              <div className={styles.buttons}>
                <div className={shared.actions}>
                  <button
                    type="button"
                    className={shared.outline}
                    disabled={phase !== 'answering'}
                    onClick={repeatQuestion}
                  >
                    다시 듣기
                  </button>
                  <button
                    type="button"
                    className={shared.outline}
                    disabled={phase === 'thinking'}
                    onClick={skipQuestion}
                  >
                    건너뛰기
                  </button>
                </div>
                <button
                  type="button"
                  className={shared.primary}
                  disabled={phase !== 'answering'}
                  onClick={finishAnswer}
                >
                  답변 끝내기
                </button>
              </div>
            </>
          )}

          {/* 끝낸 뒤 */}
          {phase === 'ended' && (
            <div className={styles.intro}>
              {state.error !== null && (
                <p className={shared.error} role="alert">
                  연습이 끊겼어요. {state.error}
                </p>
              )}
              <p className={shared.text}>
                답변 {state.answeredCount}개를 마쳤어요. AI가 끼어든 횟수는{' '}
                {state.interjectionCount}
                번이에요.
              </p>
              <div className={shared.actions}>
                <button
                  type="button"
                  className={shared.primary}
                  onClick={() => navigate(paths.qaReport(proposalId))}
                >
                  질의응답 리포트 보기
                </button>
                <button type="button" className={shared.outline} onClick={start}>
                  다시 연습하기
                </button>
              </div>
            </div>
          )}
        </section>

        {isLive && (
          <div className={styles.footer}>
            <p className={styles.footerText}>
              답변 {state.answeredCount}개 저장됨 · AI가 끼어든 횟수 {state.interjectionCount}번
            </p>
            <button type="button" className={shared.primary} onClick={end}>
              연습 끝내기
            </button>
          </div>
        )}
      </div>
    </PageHero>
  );
}
