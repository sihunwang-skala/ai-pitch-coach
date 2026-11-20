// pages/Rehearsal/RehearsalLivePage.tsx — 발표 리허설 · 실시간 발표 (카메라로 녹화하며 발표, 피그마 v4 '실시간 발표')
import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { PageHero } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { createEmptyTimeline } from '@/lib/media';
import { useDeviceCheck } from '@/pages/DeviceCheck/useDeviceCheck';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { paths } from '@/paths';
import { useSubmitRehearsalMutation } from '@/queries/attempts';
import { useCompareQuery } from '@/queries/compare';
import { formatClock } from '@/utils/duration';
import { parseId } from '@/utils/params';
import { AnalysisDialog } from './components/AnalysisDialog';
import { LiveMetrics } from './components/LiveMetrics';
import { ModeBar } from './components/ModeBar';
import { EMPTY_LIVE_METRICS } from './emptyLiveMetrics';
import { getNextAttemptNo } from './nextAttemptNo';
import { useRecorder, type RecorderState } from './useRecorder';
import shared from './shared.module.css';
import styles from './RehearsalLivePage.module.css';

// TODO: 제안 상세(GET /api/proposals/{id})의 presentationMinutes로 바꾸기
const DEFAULT_LIMIT_SEC = 15 * 60;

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
  const progress = Math.min(1, recorder.elapsedSec / DEFAULT_LIMIT_SEC);
  const cannotUseDevice = status === 'denied' || status === 'unavailable';

  async function handleFinish() {
    const video = await recorder.stop();
    const videoSec = recorder.elapsedSec; // 녹화한 시간 = 영상 길이
    // 녹화한 영상을 올리고, 성공하면 분석 중 창을 띄움
    submit.mutate(
      {
        source: 'RECORDING',
        video,
        fileName: 'rehearsal.webm',
        timeline: createEmptyTimeline(),
      },
      { onSuccess: (attempt) => setAnalyzing({ attemptId: attempt.attemptId, videoSec }) },
    );
  }

  // TODO: 장치 확인에서 넘어오면 3초를 센 뒤 자동으로 녹화 시작 (지금은 '녹화 시작'을 눌러야 함)
  // TODO: 제한 시간을 넘으면 화면에 알리기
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

              <div className={styles.timeBox}>
                <p className={styles.time}>
                  <strong>{formatClock(recorder.elapsedSec)}</strong>
                  <span>/ {formatClock(DEFAULT_LIMIT_SEC)}</span>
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
                    {submit.isPending ? '올리는 중…' : '발표 끝내기'}
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  className={shared.primary}
                  disabled={status !== 'ready'}
                  onClick={recorder.start}
                >
                  녹화 시작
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
          onClose={() => setAnalyzing(null)}
        />
      )}
    </PageHero>
  );
}
