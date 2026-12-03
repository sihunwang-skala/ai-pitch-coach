// pages/Report/components/PracticeDialog.tsx — '이 문장 다시 말하기' 창 (W-F4, 작업 명세 C6·F5)
// 리포트의 카드·메시지 목록이 같은 messageId로 이 창을 엶 (W-F2)
// ① 원래 장면 재생(t0~t1, t1에서 멈춤)과 원래 인용 — 없으면 숨김
// ② 읽을 대사(처음 값 = 고른 쉼 목표의 대본 두 줄, 없으면 메시지 글) ③ 음성만 녹음(60초면 자동 정지) ④ 올리고 분석 → 결과 비교표
// ⑤ 이번 녹음 다시 듣기 ⑥ 완료 n/3, 세 번 끝나면 새 녹음 잠금 ⑦ 손짓·시선은 확인하지 않음
import { useEffect, useMemo, useRef, useState } from 'react';
import { videoDownloadUrl } from '@/api/videos';
import shared from '@/pages/Rehearsal/shared.module.css';
import {
  usePracticeAudioMutation,
  usePracticeLimitQuery,
  usePracticesQuery,
  useSubmitPracticeMutation,
} from '@/queries/practices';
import type { PracticeResult, PracticeView } from '@/types/api';
import { formatClock } from '@/utils/duration';
import {
  MAX_LINE_LENGTH,
  MAX_PRACTICE_DONE,
  MAX_RECORD_SEC,
  checkText,
  completedOf,
  isAnalyzing,
  currentLock,
  latestDone,
  lockText,
  originalSegment,
  practiceLine,
  recordView,
  retryOf,
  pauseText,
  rateText,
  type OriginalSegment,
  type PracticeOutcome,
} from '../practiceRules';
import type { ReportWithScenes } from '../sceneTypes';
import { useAudioRecorder } from '../useAudioRecorder';
import styles from './PracticeDialog.module.css';

interface PracticeDialogProps {
  proposalId: number;
  report: ReportWithScenes;
  messageId: string;
  messageText: string | null;
  onClose: () => void;
}

export function PracticeDialog({
  proposalId,
  report,
  messageId,
  messageText,
  onClose,
}: PracticeDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const attemptId = report.header.attemptId;
  const { data: practices = [], error: listError } = usePracticesQuery(
    proposalId,
    attemptId,
    messageId,
  );

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  const completed = completedOf(practices);
  const done = latestDone(practices);
  const original = originalSegment(practices, report, messageId);

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby="practice-dialog-title"
      data-message-id={messageId}
      onClose={onClose}
    >
      <header className={styles.header}>
        <h2 id="practice-dialog-title" className={styles.title}>
          이 문장 다시 말하기
        </h2>
        <span
          className={styles.count}
          aria-label={`완료 ${completed}회, 최대 ${MAX_PRACTICE_DONE}회`}
        >
          완료 {completed}/{MAX_PRACTICE_DONE}
        </span>
        <button type="button" className={styles.close} onClick={onClose}>
          닫기
        </button>
      </header>
      <p className={styles.message}>“{messageText ?? '메시지 글을 찾지 못했어요'}”</p>
      <p className={styles.note}>음성만 녹음해 손짓·시선은 확인하지 않아요</p>

      {original !== null && <OriginalScene original={original} videoId={report.header.videoId} />}

      {/* 메시지가 바뀌면 녹음·결과(한도 응답 포함)를 새로 시작 */}
      <PracticeRecorder
        key={`${attemptId}-${messageId}`}
        proposalId={proposalId}
        attemptId={attemptId}
        messageId={messageId}
        defaultLine={practiceLine(report, messageId, messageText)}
        practices={practices}
      />

      {listError !== null && (
        <p className={shared.error} role="alert">
          {listError.message}
        </p>
      )}

      {done?.result != null && (
        <ResultTable
          // 연습마다 새로 — 지난 녹음의 다시 듣기 주소가 새 결과에 남지 않게 (#337 승민 님 1)
          key={done.practiceId}
          proposalId={proposalId}
          attemptId={attemptId}
          practice={done}
          result={done.result}
        />
      )}
    </dialog>
  );
}

// ① 원래 장면 — 영상이 있으면 t0부터 재생하고 t1에서 멈춤. 영상이 없으면 인용만
function OriginalScene({
  original,
  videoId,
}: {
  original: OriginalSegment;
  videoId: number | null;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);

  function play() {
    const video = videoRef.current;
    if (video === null) return;
    video.currentTime = original.t0;
    void video.play().catch(() => undefined);
  }

  function handleTimeUpdate() {
    const video = videoRef.current;
    if (video !== null && original.t1 !== null && video.currentTime >= original.t1) video.pause();
  }

  const range =
    original.t1 === null
      ? formatClock(Math.round(original.t0))
      : `${formatClock(Math.round(original.t0))} ~ ${formatClock(Math.round(original.t1))}`;

  return (
    <section className={styles.section} aria-label="원래 장면">
      <h3 className={styles.sectionTitle}>원래 장면 · {range}</h3>
      <p className={styles.quote}>“{original.quote}”</p>
      {videoId !== null && (
        <>
          <video
            ref={videoRef}
            className={styles.video}
            src={videoDownloadUrl(videoId)}
            preload="metadata"
            controls
            onTimeUpdate={handleTimeUpdate}
          />
          <button type="button" className={styles.secondary} onClick={play}>
            ▶ 원래 장면 재생
          </button>
        </>
      )}
    </section>
  );
}

// ② 읽을 대사 · ③ 녹음 · ④ 올리기 · ⑤ 이번 녹음 듣기
function PracticeRecorder({
  proposalId,
  attemptId,
  messageId,
  defaultLine,
  practices,
}: {
  proposalId: number;
  attemptId: number;
  messageId: string;
  defaultLine: string;
  practices: PracticeView[];
}) {
  const [line, setLine] = useState(defaultLine);
  const recorder = useAudioRecorder();
  const submit = useSubmitPracticeMutation(proposalId, attemptId);
  const [outcome, setOutcome] = useState<PracticeOutcome | null>(null);
  // 완료 3번 또는 만들기 10번이면 더 녹음하지 않음 (목록 또는 서버의 한도 응답으로 — 한도 응답은 창을 다시 열어도 남음)
  const knownLimit = usePracticeLimitQuery(proposalId, attemptId, messageId);
  const lock = currentLock(practices, knownLimit);
  const analyzing = isAnalyzing(practices) || submit.isPending;

  // 이번 녹음 다시 듣기 주소 — 녹음이 바뀌면 새로 만들고 지난 주소는 풀어 줌
  const audioUrl = useMemo(
    () => (recorder.audio === null ? null : URL.createObjectURL(recorder.audio)),
    [recorder.audio],
  );
  useEffect(
    () => () => {
      if (audioUrl !== null) URL.revokeObjectURL(audioUrl);
    },
    [audioUrl],
  );

  // 같은 연습 ID로 다시 시도할 수 있는 결과 (업로드 실패·주소 다시 받기 실패·엔진 바쁨) — 문구는 오류 문구만, 다시 시도는 버튼 이름이 알려 줌
  const retry = retryOf(outcome);
  const retryId = retry?.practiceId ?? null;
  const retryUploaded = retry?.uploaded ?? false; // 이미 올렸으면 분석 접수만 다시
  const view = recordView(lock, retry, recorder.audio !== null);

  function send(practiceId: number | null) {
    if (recorder.audio === null) return;
    submit.mutate(
      { messageId, line, audio: recorder.audio, practiceId, uploaded: retryUploaded },
      {
        onSuccess: (result) => {
          setOutcome(result);
          // 접수됐으면(분석 중·끝·분석 실패) 같은 녹음을 또 보내지 않게 녹음 칸을 비움 — 지난 녹음은 결과표에서 다시 들음
          if (result.kind === 'analyzing' || result.kind === 'done' || result.kind === 'failed') {
            recorder.reset();
          }
        },
      },
    );
  }

  function recordAgain() {
    setOutcome(null);
    recorder.reset();
  }

  return (
    <section className={styles.section} aria-label="다시 말하기">
      <label className={styles.field}>
        <span className={styles.sectionTitle}>읽을 대사</span>
        <textarea
          className={styles.textarea}
          value={line}
          maxLength={MAX_LINE_LENGTH}
          rows={3}
          disabled={recorder.state === 'recording' || analyzing}
          onChange={(event) => setLine(event.target.value)}
        />
        <span className={styles.hint}>
          {line.trim().length}/{MAX_LINE_LENGTH}자
        </span>
      </label>

      {view === 'lock' && lock !== null ? (
        <p className={styles.locked} role="status">
          {lockText(lock, latestDone(practices) !== null)}
        </p>
      ) : (
        <div className={styles.recordRow}>
          {recorder.state === 'recording' ? (
            <button type="button" className={styles.primary} onClick={recorder.stop}>
              ■ 녹음 멈추기 {formatClock(recorder.elapsedSec)} / {formatClock(MAX_RECORD_SEC)}
            </button>
          ) : recorder.state === 'recorded' ? (
            <>
              <button
                type="button"
                className={styles.primary}
                disabled={analyzing || line.trim() === ''}
                onClick={() => send(retryId)}
              >
                {retryId === null ? '올리고 확인하기' : '같은 녹음으로 다시 시도'}
              </button>
              {/* 만들기 10번으로 잠긴 뒤 다시 시도만 남은 때는 숨김 — 누르면 이 녹음을 다시 보낼 길이 없어짐 */}
              {view === 'open' && (
                <button
                  type="button"
                  className={styles.secondary}
                  disabled={analyzing}
                  onClick={recordAgain}
                >
                  다시 녹음
                </button>
              )}
            </>
          ) : (
            <button
              type="button"
              className={styles.primary}
              disabled={recorder.state === 'starting' || analyzing || line.trim() === ''}
              onClick={recorder.start}
            >
              ● 음성 녹음 시작 (최대 {MAX_RECORD_SEC}초)
            </button>
          )}
        </div>
      )}

      {audioUrl !== null && (
        <div className={styles.field}>
          <span className={styles.sectionTitle}>이번 녹음</span>
          <audio className={styles.audio} src={audioUrl} controls />
        </div>
      )}

      {recorder.error !== null && (
        <p className={shared.error} role="alert">
          {recorder.error}
        </p>
      )}
      <OutcomeNotice outcome={outcome} busy={submit.isPending} analyzing={isAnalyzing(practices)} />
    </section>
  );
}

function OutcomeNotice({
  outcome,
  busy,
  analyzing,
}: {
  outcome: PracticeOutcome | null;
  busy: boolean;
  analyzing: boolean;
}) {
  if (busy) {
    return (
      <p className={styles.status} role="status">
        녹음을 올리는 중이에요…
      </p>
    );
  }
  if (analyzing) {
    return (
      <p className={styles.status} role="status">
        이번 녹음을 확인하는 중이에요…
      </p>
    );
  }
  if (outcome === null) return null;
  switch (outcome.kind) {
    case 'analyzing':
    case 'done':
    case 'limit': // 위 잠금 칸이 같은 말을 해서 두 번 쓰지 않음
      return null;
    case 'failed':
      return (
        <p className={shared.error} role="alert">
          이번 녹음은 확인하지 못했어요. 다시 녹음해 주세요. 완료 횟수에는 들어가지 않아요.
        </p>
      );
    default:
      return (
        <p className={shared.error} role="alert">
          {outcome.message}
        </p>
      );
  }
}

// ④ 결과 비교표 — 가장 최근에 끝난 연습
export function ResultTable({
  proposalId,
  attemptId,
  practice,
  result,
}: {
  proposalId: number;
  attemptId: number;
  practice: PracticeView;
  result: PracticeResult;
}) {
  const audio = usePracticeAudioMutation(proposalId, attemptId);
  return (
    <section className={styles.section} aria-label="결과">
      <h3 className={styles.sectionTitle}>{practice.tryNo}번째 녹음 결과</h3>
      <table className={styles.table}>
        <tbody>
          <tr>
            <th scope="row">말한 문장</th>
            <td>{result.saidText}</td>
          </tr>
          <tr>
            <th scope="row">원문 숫자·조건</th>
            <td className={toneClass(result.content.ok)}>{checkText(result.content)}</td>
          </tr>
          <tr>
            <th scope="row">읽으려던 대사</th>
            <td className={toneClass(result.lineCheck.ok)}>{checkText(result.lineCheck)}</td>
          </tr>
          <tr>
            <th scope="row">문장 사이 쉼</th>
            <td>{pauseText(result)}</td>
          </tr>
          <tr>
            <th scope="row">말 빠르기</th>
            <td>{rateText(result)}</td>
          </tr>
          <tr>
            <th scope="row">손짓·시선</th>
            <td className={styles.muted}>음성만 녹음해 확인하지 않아요</td>
          </tr>
        </tbody>
      </table>
      {audio.data === undefined ? (
        <button
          type="button"
          className={styles.secondary}
          disabled={audio.isPending}
          onClick={() => audio.mutate(practice.practiceId)}
        >
          이 녹음 다시 듣기
        </button>
      ) : (
        <audio className={styles.audio} src={audio.data.url} controls />
      )}
      {audio.isError && (
        <p className={shared.error} role="alert">
          {audio.error.message}
        </p>
      )}
    </section>
  );
}

function toneClass(ok: boolean | null): string {
  if (ok === true) return styles.good;
  if (ok === false) return styles.bad;
  return styles.muted;
}
