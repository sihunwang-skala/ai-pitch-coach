// pages/Rehearsal/RehearsalLivePage.tsx — 발표 리허설 · 실시간 발표 (카메라로 녹화하며 발표, 피그마 v4 '실시간 발표')
import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { PageHero } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { watchAnalysis } from '@/lib/analysisWatch';
import { createTimeline } from '@/lib/media';
import { useDeviceCheck } from '@/pages/DeviceCheck/useDeviceCheck';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { paths } from '@/paths';
import {
  getAnalysisRestart,
  RecordingUploadError,
  useAttemptsQuery,
  useRestartAnalysisMutation,
  useSubmitRehearsalMutation,
  type AnalysisRestart,
  type SubmitRehearsalInput,
} from '@/queries/attempts';
import { useProposalQuery } from '@/queries/proposals';
import { formatClock } from '@/utils/duration';
import { parseId } from '@/utils/params';
import { AnalysisDialog } from './components/AnalysisDialog';
import { LiveMetrics } from './components/LiveMetrics';
import { ModeBar } from './components/ModeBar';
import { getNextAttemptNo } from './nextAttemptNo';
import { useCountdown } from './useCountdown';
import { ExternalAiChoice } from './ExternalAiChoice';
import { useLiveCaption } from './useLiveCaption';
import { useLiveMetrics } from './useLiveMetrics';
import { useLiveVision } from './useLiveVision';
import { useRecorder, type RecorderState } from './useRecorder';
import shared from './shared.module.css';
import styles from './RehearsalLivePage.module.css';

const DEFAULT_LIMIT_SEC = 15 * 60; // 제안에 발표 시간이 없을 때 쓰는 제한 시간
const COUNTDOWN_SEC = 5; // '발표 시작하기'를 누른 뒤 녹화 전에 세는 시간

const RECORD_CHIP: Record<RecorderState, { tone: 'bad' | 'neutral'; text: string }> = {
  idle: { tone: 'neutral', text: '시작 전' },
  recording: { tone: 'bad', text: '녹화 중' },
  paused: { tone: 'neutral', text: '일시정지' },
  stopped: { tone: 'neutral', text: '녹화 끝' },
};

export function RehearsalLivePage() {
  const [take, setTake] = useState(0);
  const params = useParams();
  const proposalId = parseId(params.proposalId);
  if (proposalId === null) return <NotFoundPage />;
  return (
    <Live
      key={`${proposalId}-${take}`}
      proposalId={proposalId}
      onNewTake={() => setTake((n) => n + 1)}
    />
  );
}

function Live({ proposalId, onNewTake }: { proposalId: number; onNewTake: () => void }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const navigate = useNavigate();
  const { status, stream } = useDeviceCheck(); // 장치 확인과 같은 설정으로 카메라·마이크를 켬
  const recorder = useRecorder(stream);
  const [externalAiConsent, setExternalAiConsent] = useState(false);
  const liveCaption = useLiveCaption(proposalId, stream, recorder.state, externalAiConsent); // 녹화 중 음성을 받아쓰기 서버로
  const liveVision = useLiveVision(videoRef, recorder.state); // 녹화 중 카메라 화면에서 시선·몸짓을 감지
  // 위 두 훅이 모은 소리·장면으로 2초마다 오른쪽 실시간 지표를 새로 만듦
  const liveMetrics = useLiveMetrics(recorder.state, {
    audio: liveCaption.snapshot,
    frames: liveVision.frames,
  });
  const submit = useSubmitRehearsalMutation(proposalId);
  const restart = useRestartAnalysisMutation(proposalId); // 영상은 올렸는데 분석 시작이 실패했을 때 시작만 다시
  const { data: attempts } = useAttemptsQuery(proposalId);
  const { data: proposal } = useProposalQuery(proposalId);
  const [uploadRatio, setUploadRatio] = useState(0); // 영상이 올라간 비율 0~1
  const [finishError, setFinishError] = useState<Error | null>(null);
  const [isFinishing, setIsFinishing] = useState(false); // 녹화를 멈추고 마지막 받아쓰기 조각을 보내는 중
  // 값이 있으면 분석 중 창을 띄움 (videoSec는 진행 막대의 기준 시간)
  const [analyzing, setAnalyzing] = useState<{ attemptId: number; videoSec: number | null } | null>(
    null,
  );

  const recording = useRef<{ input: SubmitRehearsalInput; videoSec: number } | null>(null);
  const busy = useRef(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      recording.current = null;
    };
  }, []);

  // 카메라 영상을 <video>에 연결
  useEffect(() => {
    if (videoRef.current !== null) videoRef.current.srcObject = stream;
  }, [stream]);

  const chip = RECORD_CHIP[recorder.state];
  const isRecording = recorder.state === 'recording';
  const hasStarted = recorder.state !== 'idle';

  // 제한 시간(초)
  const minutes = proposal?.presentationMinutes ?? null;
  const limitSec = minutes === null ? DEFAULT_LIMIT_SEC : minutes * 60;

  const isOverLimit = recorder.elapsedSec > limitSec;
  // 둘 중 하나만 오류를 가짐 (다시 시작할 때 올리기 쪽 오류를 비움)
  const failure = finishError ?? restart.error ?? submit.error;
  const canDiscard = finishError !== null || failure instanceof RecordingUploadError;
  const restartInfo = getAnalysisRestart(failure); // 있으면 '발표 끝내기' 자리에 '분석 다시 시작'

  const progress = Math.min(1, recorder.elapsedSec / limitSec);

  // '발표 시작하기'를 눌러야 5초를 세고, 다 세면 녹화를 시작함 (화면에 들어오자마자 혼자 세지 않음)
  const [isArmed, setIsArmed] = useState(false); // 발표 시작하기를 눌렀는지
  const isCounting = isArmed && status === 'ready' && recorder.state === 'idle';
  const countdown = useCountdown(COUNTDOWN_SEC, isCounting, recorder.start);
  const cannotUseDevice = status === 'denied' || status === 'unavailable';

  function handleDiscard() {
    if (busy.current) return;
    if (
      failure instanceof RecordingUploadError &&
      failure.cleanupAttemptId !== undefined &&
      !window.confirm('정리되지 않은 회차가 남을 수 있어요. 녹화본을 버리고 새로 시작할까요?')
    ) {
      return;
    }
    onNewTake();
  }

  async function handleFinishOrUpload() {
    if (busy.current) return;
    busy.current = true;
    try {
      if (recording.current === null) {
        setIsFinishing(true);
        const videoSec = recorder.elapsedSec;
        const video = await recorder.stop();
        const live = await liveCaption.finish();
        if (!mounted.current) return;
        const contentType = video.type.split(';')[0].trim().toLowerCase();
        if (
          video.size === 0 ||
          !['video/mp4', 'video/quicktime', 'video/webm'].includes(contentType)
        ) {
          throw new Error('녹화한 영상을 읽을 수 없어요. 다시 녹화해 주세요.');
        }
        const extension =
          contentType === 'video/mp4' ? 'mp4' : contentType === 'video/quicktime' ? 'mov' : 'webm';
        recording.current = {
          videoSec,
          input: {
            source: 'RECORDING',
            externalAiConsent,
            video,
            contentType,
            fileName: `rehearsal.${extension}`,
            timeline: createTimeline(liveVision.finish(), live),
          },
        };
        setIsFinishing(false);
      }
      const { input, videoSec } = recording.current;
      setUploadRatio(0);
      restart.reset();
      const attempt = await submit.mutateAsync({
        ...input,
        cleanupAttemptId:
          failure instanceof RecordingUploadError ? failure.cleanupAttemptId : undefined,
        onUploadProgress: setUploadRatio,
      });
      if (mounted.current) {
        recording.current = null;
        submit.reset();
        if (input.externalAiConsent) setAnalyzing({ attemptId: attempt.attemptId, videoSec });
        else navigate(paths.rehearsalUpload(proposalId), { state: { savedRecording: true } });
      }
    } catch (error) {
      if (!(error instanceof RecordingUploadError) && getAnalysisRestart(error) === null) {
        recording.current = null;
        if (mounted.current) {
          setFinishError(error instanceof Error ? error : new Error('녹화를 마무리하지 못했어요.'));
          submit.reset();
        }
      }
    } finally {
      busy.current = false;
      if (mounted.current) setIsFinishing(false);
    }
  }

  // '분석 다시 시작': 남겨 둔 회차·영상으로 분석 시작만 다시 (영상을 다시 올리지 않음)
  async function handleRestart(info: AnalysisRestart) {
    if (busy.current) return;
    busy.current = true;
    submit.reset();
    try {
      const attempt = await restart.mutateAsync(info);
      if (mounted.current) {
        recording.current = null;
        restart.reset();
        if (info.storeOnly)
          navigate(paths.rehearsalUpload(proposalId), { state: { savedRecording: true } });
        else setAnalyzing({ attemptId: attempt.attemptId, videoSec: recorder.elapsedSec });
      }
    } catch (error) {
      if (!(error instanceof RecordingUploadError) && getAnalysisRestart(error) === null) {
        recording.current = null;
        if (mounted.current) {
          setFinishError(error instanceof Error ? error : new Error('분석을 시작하지 못했어요.'));
          restart.reset();
        }
      }
    } finally {
      busy.current = false;
    }
  }

  // TODO: 녹화 중에 다른 화면으로 나가려 하면 한 번 묻기

  return (
    <PageHero
      eyebrow={<ProposalSwitch proposalId={proposalId} />}
      title="발표 리허설"
      subtitle="실시간으로 발표하거나, 찍어 둔 영상을 올려 주세요."
    >
      <div className={styles.page}>
        <ModeBar
          proposalId={proposalId}
          mode="live"
          attemptLabel="회차"
          attemptNo={attempts === undefined ? null : getNextAttemptNo(attempts)}
        />

        <ExternalAiChoice
          checked={externalAiConsent}
          onChange={setExternalAiConsent}
          disabled={hasStarted || isCounting}
        />
        <div className={styles.row}>
          <section className={styles.live}>
            <div className={styles.preview}>
              <video ref={videoRef} className={styles.video} autoPlay muted playsInline />

              <span className={`${shared.chip} ${shared[chip.tone]} ${styles.recordChip}`}>
                {chip.text}
              </span>

              {cannotUseDevice && (
                <div className={styles.blocked}>
                  <p>카메라와 마이크를 쓸 수 없어요.</p>
                  <button
                    type="button"
                    className={shared.outline}
                    onClick={() => navigate(paths.rehearsal(proposalId))}
                  >
                    장치 확인으로 돌아가기
                  </button>
                </div>
              )}

              {isCounting && countdown > 0 && (
                <p className={styles.countdown} role="timer" aria-live="polite">
                  {countdown}
                </p>
              )}

              <div className={`${styles.timeBox} ${isOverLimit ? styles.over : ''}`}>
                {isOverLimit && (
                  <span className={`${shared.chip} ${shared.bad} ${styles.overChip}`}>
                    제한 시간을 넘었어요
                  </span>
                )}
                <p className={styles.time}>
                  <strong>{formatClock(recorder.elapsedSec)}</strong>
                  <span>/ {formatClock(limitSec)}</span>
                </p>
                <span className={styles.progress} aria-hidden="true">
                  <span className={styles.progressFill} style={{ width: `${progress * 100}%` }} />
                </span>
              </div>
            </div>

            {failure !== null && (
              <p className={shared.error} role="alert">
                {failure.message}
              </p>
            )}

            <div className={`${shared.actions} ${styles.actions}`}>
              {hasStarted ? (
                <>
                  {canDiscard && recorder.state === 'stopped' ? (
                    <button
                      type="button"
                      className={shared.outline}
                      disabled={isFinishing || submit.isPending || restart.isPending}
                      onClick={handleDiscard}
                    >
                      녹화 버리고 다시 시작
                    </button>
                  ) : (
                    <button
                      type="button"
                      className={shared.outline}
                      disabled={recorder.state === 'stopped'}
                      onClick={recorder.togglePause}
                    >
                      {recorder.state === 'paused' ? '이어서 하기' : '일시정지'}
                    </button>
                  )}
                  {restartInfo !== null || restart.isPending ? (
                    <button
                      type="button"
                      className={shared.primary}
                      disabled={restart.isPending}
                      onClick={() => restartInfo !== null && handleRestart(restartInfo)}
                    >
                      {restartInfo?.storeOnly
                        ? '저장 다시 시도'
                        : restart.isPending
                          ? '분석 준비 중…'
                          : '분석 다시 시작'}
                    </button>
                  ) : (
                    <button
                      type="button"
                      className={shared.primary}
                      disabled={
                        isFinishing ||
                        submit.isPending ||
                        (recorder.state === 'stopped' && !(failure instanceof RecordingUploadError))
                      }
                      onClick={handleFinishOrUpload}
                    >
                      {isFinishing
                        ? '마무리 중…'
                        : submit.isPending
                          ? uploadRatio >= 1
                            ? externalAiConsent
                              ? '분석 준비 중…'
                              : '저장 중…' // 다 올린 뒤에도 업로드 완료 → 분석 시작이 남음
                            : `올리는 중… ${Math.round(uploadRatio * 100)}%`
                          : failure instanceof RecordingUploadError
                            ? '녹화본 다시 올리기'
                            : '발표 끝내기'}
                    </button>
                  )}
                </>
              ) : isCounting ? (
                <>
                  {/* 세는 중: 그만두거나, 기다리지 않고 바로 시작 */}
                  <button
                    type="button"
                    className={shared.outline}
                    onClick={() => setIsArmed(false)}
                  >
                    취소
                  </button>
                  <button type="button" className={shared.primary} onClick={recorder.start}>
                    바로 시작
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  className={shared.primary}
                  disabled={status !== 'ready'}
                  onClick={() => setIsArmed(true)}
                >
                  발표 시작하기
                </button>
              )}
            </div>
          </section>

          <LiveMetrics metrics={liveMetrics} isMeasuring={isRecording} />
        </div>
      </div>

      {analyzing !== null && (
        <AnalysisDialog
          proposalId={proposalId}
          attemptId={analyzing.attemptId}
          videoSec={analyzing.videoSec}
          source="RECORDING"
          onClose={(stillAnalyzing) => {
            // 아직 분석 중인데 닫았으면 계속 지켜봄 — 끝나면 헤더의 알림(종)에 뜸
            if (stillAnalyzing) watchAnalysis(proposalId, analyzing.attemptId, 'RECORDING');
            setAnalyzing(null);
          }}
        />
      )}
    </PageHero>
  );
}
