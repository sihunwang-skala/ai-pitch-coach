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
  useAttemptsQuery,
  useRestartAnalysisMutation,
  useSubmitRehearsalMutation,
  type AnalysisRestart,
} from '@/queries/attempts';
import { useProposalQuery } from '@/queries/proposals';
import { formatClock } from '@/utils/duration';
import { parseId } from '@/utils/params';
import { AnalysisDialog } from './components/AnalysisDialog';
import { LiveMetrics } from './components/LiveMetrics';
import { ModeBar } from './components/ModeBar';
import { getNextAttemptNo } from './nextAttemptNo';
import { useCountdown } from './useCountdown';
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
  const params = useParams();
  const proposalId = parseId(params.proposalId);
  if (proposalId === null) return <NotFoundPage />;
  return <Live proposalId={proposalId} />;
}

function Live({ proposalId }: { proposalId: number }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const navigate = useNavigate();
  const { status, stream } = useDeviceCheck(); // 장치 확인과 같은 설정으로 카메라·마이크를 켬
  const recorder = useRecorder(stream);
  const liveCaption = useLiveCaption(proposalId, stream, recorder.state); // 녹화 중 음성을 받아쓰기 서버로
  const liveVision = useLiveVision(videoRef, recorder.state); // 녹화 중 카메라 화면에서 시선·몸짓을 감지
  // 위 두 훅이 모은 소리·장면으로 2초마다 오른쪽 실시간 지표를 새로 만듦
  const liveMetrics = useLiveMetrics(recorder.state, {
    audio: liveCaption.snapshot,
    frames: liveVision.frames,
    recordedSec: recorder.elapsedSec,
  });
  const submit = useSubmitRehearsalMutation(proposalId);
  const restart = useRestartAnalysisMutation(proposalId); // 영상은 올렸는데 분석 시작이 실패했을 때 시작만 다시
  const { data: attempts } = useAttemptsQuery(proposalId);
  const { data: proposal } = useProposalQuery(proposalId);
  const [uploadRatio, setUploadRatio] = useState(0); // 영상이 올라간 비율 0~1
  const [isFinishing, setIsFinishing] = useState(false); // 녹화를 멈추고 마지막 받아쓰기 조각을 보내는 중
  // 값이 있으면 분석 중 창을 띄움 (videoSec는 진행 막대의 기준 시간)
  const [analyzing, setAnalyzing] = useState<{ attemptId: number; videoSec: number | null } | null>(
    null,
  );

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
  const failure = restart.error ?? submit.error;
  const restartInfo = getAnalysisRestart(failure); // 있으면 '발표 끝내기' 자리에 '분석 다시 시작'

  const progress = Math.min(1, recorder.elapsedSec / limitSec);

  // '발표 시작하기'를 눌러야 5초를 세고, 다 세면 녹화를 시작함 (화면에 들어오자마자 혼자 세지 않음)
  const [isArmed, setIsArmed] = useState(false); // 발표 시작하기를 눌렀는지
  const isCounting = isArmed && status === 'ready' && recorder.state === 'idle';
  const countdown = useCountdown(COUNTDOWN_SEC, isCounting, recorder.start);
  const cannotUseDevice = status === 'denied' || status === 'unavailable';

  async function handleFinish() {
    setIsFinishing(true);
    const video = await recorder.stop();
    const videoSec = recorder.elapsedSec; // 녹화한 시간 = 영상 길이
    // 마지막 받아쓰기 조각까지 보낸 뒤에 올림 — 엔진은 분석을 받을 때 그때까지 받아 적은 단어를 옮겨 둠
    const live = await liveCaption.finish();
    setIsFinishing(false);
    // 녹화한 영상을 올리고, 성공하면 분석 중 창을 띄움
    setUploadRatio(0); // 지난번에 실패했으면 그때 %가 남아 있어서 0부터 다시
    submit.mutate(
      {
        source: 'RECORDING',
        video,
        fileName: 'rehearsal.webm',
        timeline: createTimeline(liveVision.finish(), live),
        onUploadProgress: setUploadRatio,
      },
      { onSuccess: (attempt) => setAnalyzing({ attemptId: attempt.attemptId, videoSec }) },
    );
  }

  // '분석 다시 시작': 남겨 둔 회차·영상으로 분석 시작만 다시 (영상을 다시 올리지 않음)
  function handleRestart(info: AnalysisRestart) {
    submit.reset(); // 다시 시작이 실패하면 그 오류만 보이게
    restart.mutate(info, {
      onSuccess: (attempt) =>
        setAnalyzing({ attemptId: attempt.attemptId, videoSec: recorder.elapsedSec }),
    });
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
                  <button
                    type="button"
                    className={shared.outline}
                    disabled={recorder.state === 'stopped'}
                    onClick={recorder.togglePause}
                  >
                    {recorder.state === 'paused' ? '이어서 하기' : '일시정지'}
                  </button>
                  {restartInfo !== null || restart.isPending ? (
                    <button
                      type="button"
                      className={shared.primary}
                      disabled={restart.isPending}
                      onClick={() => restartInfo !== null && handleRestart(restartInfo)}
                    >
                      {restart.isPending ? '분석 준비 중…' : '분석 다시 시작'}
                    </button>
                  ) : (
                    <button
                      type="button"
                      className={shared.primary}
                      disabled={recorder.state === 'stopped' || submit.isPending}
                      onClick={handleFinish}
                    >
                      {isFinishing
                        ? '마무리 중…'
                        : submit.isPending
                          ? uploadRatio >= 1
                            ? '분석 준비 중…' // 다 올린 뒤에도 업로드 완료 → 분석 시작이 남음
                            : `올리는 중… ${Math.round(uploadRatio * 100)}%`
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

        <p className={styles.footnote}>
          카메라와 마이크 권한이 필요해요. 녹화본은 사내 클라우드에만 저장돼요.
        </p>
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
