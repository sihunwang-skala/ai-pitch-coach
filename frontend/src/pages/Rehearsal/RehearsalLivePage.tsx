// pages/Rehearsal/RehearsalLivePage.tsx — 발표 리허설 · 실시간 발표 (카메라로 녹화하며 발표, 피그마 v4 '실시간 발표')
import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router';
import { PageHero } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { watchAnalysis } from '@/lib/analysisWatch';
import { createEmptyTimeline } from '@/lib/media';
import { useDeviceCheck } from '@/pages/DeviceCheck/useDeviceCheck';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { paths } from '@/paths';
import { useSubmitRehearsalMutation } from '@/queries/attempts';
import { useCompareQuery } from '@/queries/compare';
import { useProposalQuery } from '@/queries/proposals';
import { formatClock } from '@/utils/duration';
import { parseId } from '@/utils/params';
import { AnalysisDialog } from './components/AnalysisDialog';
import { LiveMetrics } from './components/LiveMetrics';
import { ModeBar } from './components/ModeBar';
import { EMPTY_LIVE_METRICS } from './emptyLiveMetrics';
import { getNextAttemptNo } from './nextAttemptNo';
import { useCountdown } from './useCountdown';
import { useRecorder, type RecorderState } from './useRecorder';
import shared from './shared.module.css';
import styles from './RehearsalLivePage.module.css';

const DEFAULT_LIMIT_SEC = 15 * 60; // 제안에 발표 시간이 없을 때 쓰는 제한 시간
const COUNTDOWN_SEC = 5; // 장치 확인에서 넘어왔을 때 녹화 전에 세는 시간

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
  const submit = useSubmitRehearsalMutation(proposalId);
  const { data: compare } = useCompareQuery(proposalId);
  const { data: proposal } = useProposalQuery(proposalId);
  const location = useLocation();
  const [uploadRatio, setUploadRatio] = useState(0); // 영상이 올라간 비율 0~1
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

  const progress = Math.min(1, recorder.elapsedSec / limitSec);

  // 장치 확인에서 '발표 시작'을 누르고 넘어왔으면 5초를 센 뒤 자동으로 녹화를 시작함 (주소로 바로 들어오면 버튼을 눌러야 함)
  // 처음 그릴 때 한 번만 읽어 둠 — 아래에서 주소의 표시를 지워도 지금 세는 건 이어짐
  const [cameFromDeviceCheck] = useState(
    () => (location.state as { autoStart?: boolean } | null)?.autoStart === true,
  );

  // 표시를 읽었으면 바로 지움. location.state는 새로고침해도 남아서, 안 지우면 새로고침할 때마다 다시 세고 혼자 녹화를 시작함
  useEffect(() => {
    if ((location.state as { autoStart?: boolean } | null)?.autoStart !== true) return;
    navigate(
      { pathname: location.pathname, search: location.search },
      { replace: true, state: null },
    );
  }, [location.state, location.pathname, location.search, navigate]);

  const isCounting = cameFromDeviceCheck && status === 'ready' && recorder.state === 'idle';
  const countdown = useCountdown(COUNTDOWN_SEC, isCounting, recorder.start);
  const cannotUseDevice = status === 'denied' || status === 'unavailable';

  async function handleFinish() {
    const video = await recorder.stop();
    const videoSec = recorder.elapsedSec; // 녹화한 시간 = 영상 길이
    // 녹화한 영상을 올리고, 성공하면 분석 중 창을 띄움
    setUploadRatio(0); // 지난번에 실패했으면 그때 %가 남아 있어서 0부터 다시
    submit.mutate(
      {
        source: 'RECORDING',
        video,
        fileName: 'rehearsal.webm',
        timeline: createEmptyTimeline(),
        onUploadProgress: setUploadRatio,
      },
      { onSuccess: (attempt) => setAnalyzing({ attemptId: attempt.attemptId, videoSec }) },
    );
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
          attemptNo={compare === undefined ? null : getNextAttemptNo(compare.attempts)}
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
                  <span className={`${shared.chip} ${shared.warn} ${styles.overChip}`}>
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

            {submit.isError && (
              <p className={shared.error} role="alert">
                {submit.error.message}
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
                  <button
                    type="button"
                    className={shared.primary}
                    disabled={recorder.state === 'stopped' || submit.isPending}
                    onClick={handleFinish}
                  >
                    {submit.isPending
                      ? uploadRatio >= 1
                        ? '분석 준비 중…' // 다 올린 뒤에도 업로드 완료 → 분석 시작이 남음
                        : `올리는 중… ${Math.round(uploadRatio * 100)}%`
                      : '발표 끝내기'}
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  className={shared.primary}
                  disabled={status !== 'ready'}
                  onClick={recorder.start}
                >
                  {isCounting ? '바로 시작' : '녹화 시작'}
                </button>
              )}
            </div>
          </section>

          <LiveMetrics metrics={EMPTY_LIVE_METRICS} isMeasuring={isRecording} />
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
