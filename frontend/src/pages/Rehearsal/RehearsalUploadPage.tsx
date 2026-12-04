// pages/Rehearsal/RehearsalUploadPage.tsx — 발표 리허설 · 영상 올리기 (찍어 둔 영상을 올려 분석, 피그마 v4 '영상 올리기')
import { useEffect, useRef, useState, type ChangeEvent, type DragEvent } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router';
import { MAX_VIDEO_BYTES, MAX_VIDEO_MIN } from '@/api/videos';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { startAnalysis } from '@/api/attempts';
import { queryKeys } from '@/api/queryKeys';
import { ExternalAiChoice, externalAiNotice } from './ExternalAiChoice';
import { PageHero } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { resumeWatching, stopWatching, watchAnalysis } from '@/lib/analysisWatch';
import { createTimeline, readVideoDurationSec } from '@/lib/media';
import { detectVideoFile } from '@/lib/visionDetect';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { paths } from '@/paths';
import {
  getAnalysisRestart,
  useAttemptsQuery,
  useRestartAnalysisMutation,
  useSubmitRehearsalMutation,
  type AnalysisRestart,
} from '@/queries/attempts';
import type { AttemptSummary, VideoSource } from '@/types/api';
import { formatDuration } from '@/utils/duration';
import skeleton from '@/styles/skeleton.module.css';
import { parseId } from '@/utils/params';
import {
  describeAttempt,
  describeFail,
  findAnalyzing,
  sortNewestFirst,
  STATUS_CHIP,
} from './attemptHistory';
import dialogStyles from '@/styles/dialog.module.css';
import { AnalysisDialog } from './components/AnalysisDialog';
import { ModeBar } from './components/ModeBar';
import { getNextAttemptNo } from './nextAttemptNo';
import shared from './shared.module.css';
import styles from './RehearsalUploadPage.module.css';

const ALLOWED_TYPES = ['video/mp4', 'video/quicktime']; // mp4 · mov
const HISTORY_BONE_WIDTHS = ['44%', '36%', '40%']; // 지난 리허설 회색 줄의 설명 글 길이

// 파일의 종류. 윈도우 일부 브라우저는 .mov의 file.type이 빈 글자로 와서, 그때는 확장자로 정함
function getVideoType(file: File): string {
  if (file.type !== '') return file.type;
  const name = file.name.toLowerCase();
  if (name.endsWith('.mp4')) return 'video/mp4';
  if (name.endsWith('.mov')) return 'video/quicktime';
  return '';
}
const MAX_VIDEO_GB = MAX_VIDEO_BYTES / 1024 ** 3;

// 올릴 수 있는 파일인지 확인. 문제가 있으면 안내 문구, 없으면 null
function validateVideo(file: File): string | null {
  if (file.size === 0) return '빈 파일은 올릴 수 없어요.';
  if (!ALLOWED_TYPES.includes(getVideoType(file))) return 'mp4 · mov 파일만 올릴 수 있어요.';
  if (file.size > MAX_VIDEO_BYTES) return `${MAX_VIDEO_GB}GB보다 큰 파일은 올릴 수 없어요.`;
  return null;
}

// 감지하는 동안 제목 아래에 보여 줄 글. 남은 시간은 지금까지 걸린 시간으로 어림한 값
function describeDetectLeft(leftSec: number | null): string {
  const note = '이 탭을 열어 둔 채로 기다려 주세요.';
  if (leftSec === null) return note;
  if (leftSec < 60) return `1분 안에 끝나요. ${note}`;
  return `약 ${formatDuration(Math.round(leftSec / 60) * 60)} 남았어요. ${note}`;
}

export function RehearsalUploadPage() {
  const params = useParams();
  const proposalId = parseId(params.proposalId);
  if (proposalId === null) return <NotFoundPage />;
  return <Upload key={proposalId} proposalId={proposalId} />;
}

function Upload({ proposalId }: { proposalId: number }) {
  const [externalAiConsent, setExternalAiConsent] = useState(false);
  const location = useLocation();
  const [confirmAttempt, setConfirmAttempt] = useState<AttemptSummary | null>(null);
  const consentDialog = useRef<HTMLDialogElement>(null);
  const cancelConsent = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (confirmAttempt) {
      consentDialog.current?.showModal();
      cancelConsent.current?.focus();
    }
  }, [confirmAttempt]);
  const [showSaved, setShowSaved] = useState(location.state?.savedRecording === true);
  const client = useQueryClient();
  const savedAnalysis = useMutation({
    mutationFn: (attempt: AttemptSummary) =>
      startAnalysis(proposalId, attempt.attemptId, attempt.savedVideoId!, null),
    onSuccess: (_result, attempt) => handleShowAnalysis(attempt),
    onSettled: () => client.invalidateQueries({ queryKey: queryKeys.attempts(proposalId) }),
  });
  const inputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();
  useEffect(() => {
    if (location.state?.savedRecording === true) {
      const nextState = { ...location.state };
      delete nextState.savedRecording;
      void navigate(
        { pathname: location.pathname, search: location.search, hash: location.hash },
        { replace: true, state: nextState },
      );
    }
  }, [location, navigate]);
  const [isDragging, setIsDragging] = useState(false); // 파일을 칸 위로 끌고 온 동안 true
  const [fileError, setFileError] = useState<string | null>(null);
  const submit = useSubmitRehearsalMutation(proposalId);
  const restart = useRestartAnalysisMutation(proposalId); // 영상은 올렸는데 분석 시작이 실패했을 때 시작만 다시
  const videoSecRef = useRef<number | null>(null); // 마지막으로 올린 영상 길이 — 다시 시작할 때 분석 중 창에 씀
  const { data: attempts, isPending: isAttemptsPending } = useAttemptsQuery(proposalId); // 회차 목록 (받기 전에는 undefined)
  const [uploadRatio, setUploadRatio] = useState(0); // 영상이 올라간 비율 0~1
  // 값이 있으면 분석 중 창을 띄움 (videoSec는 진행 막대의 기준 시간, source는 창을 닫은 뒤 종 알림에 넘길 올린 방식)
  const [analyzing, setAnalyzing] = useState<{
    attemptId: number;
    videoSec: number | null;
    source: VideoSource;
  } | null>(null);

  // 올리기 전에 브라우저에서 영상의 시선·몸짓을 감지하는 동안 값이 있음 (ratio 0~1, leftSec는 남은 시간 어림)
  const [detecting, setDetecting] = useState<{ ratio: number; leftSec: number | null } | null>(
    null,
  );
  const detectAbortRef = useRef<AbortController | null>(null);

  // 화면을 떠나면 감지만 그만두고(모델·영상을 붙잡고 계속 돌지 않게) 올리기·분석은 이어 감 — 시선·몸짓 없이 분석 (#320 승민 님)
  // 예전엔 감지가 끝난 뒤에 올려서 떠나면 올리지 않았지만, 이제 올리기가 먼저 시작돼서 떠난다고 다 올린 영상을 버리지 않음
  useEffect(() => () => detectAbortRef.current?.abort('skip'), []);

  const history = sortNewestFirst(attempts ?? []); // 최근 회차가 위로
  const isBusy =
    savedAnalysis.isPending || detecting !== null || submit.isPending || restart.isPending;
  const isUploading = submit.isPending && uploadRatio < 1; // 영상을 올리는 중 (감지는 같이 돌 수 있음)
  // 둘 중 하나만 오류를 가짐 (새로 올리거나 다시 시작할 때 다른 쪽을 비움)
  const failure = restart.error ?? submit.error;
  const restartInfo = getAnalysisRestart(failure); // 있으면 '분석 다시 시작' 버튼을 보여 줌

  // 다시 들어왔을 때(새로고침 등) 아직 분석 중인 회차가 있으면 이어서 지켜봄 → 끝나면 헤더의 알림(종)에 뜸
  // 지금 분석 중 창으로 보고 있는 회차는 뺌 — 창과 종 알림에 같은 회차가 두 번 나오지 않게 (창을 닫으면 그때 지켜봄)
  // 회차 목록을 다시 받을 때마다 돌지만, 사용자가 알림에서 ×로 지운 회차는 resumeWatching이 다시 올리지 않음
  const openAttemptId = analyzing?.attemptId ?? null;
  useEffect(() => {
    if (attempts === undefined) return;
    findAnalyzing(attempts)
      .filter((item) => item.attemptId !== openAttemptId)
      .forEach((item) => resumeWatching(proposalId, item.attemptId, item.videoSource));
  }, [attempts, proposalId, openAttemptId]);

  // 목록에서 '분석 보기'를 눌렀을 때: 그 회차의 분석 중 창을 다시 띄움
  function handleShowAnalysis(attempt: AttemptSummary) {
    stopWatching(attempt.attemptId); // 창으로 보는 동안에는 종 알림에서 뺌 (닫으면 다시 지켜봄)
    setAnalyzing({
      attemptId: attempt.attemptId,
      // 회차 목록의 durationSec은 분석이 끝나야 채워져서 분석 중인 회차는 늘 null
      // → 진행 막대가 영상 길이 대신 기본 길이로 어림함 (올린 직후의 창만 실제 길이를 앎)
      videoSec: attempt.durationSec,
      source: attempt.videoSource,
    });
  }

  async function handleFile(file: File) {
    if (isBusy) return; // 올리거나 다시 시작하는 중에 끌어다 놓은 파일은 받지 않음 (요청이 겹치지 않게)
    setShowSaved(false);
    const problem = validateVideo(file);
    setFileError(problem);
    if (problem !== null) return;
    const videoSec = await readVideoDurationSec(file);
    // 길이 상한을 넘으면 올리지 않음: 올려도 엔진이 분석 전에 실패시킴 (1GB 영상을 다 올린 뒤에야 알게 되지 않게)
    // 길이를 모르면(null) 그대로 올림 — 엔진이 다시 재서 판단
    if (videoSec !== null && videoSec > MAX_VIDEO_MIN * 60) {
      setFileError(
        `${MAX_VIDEO_MIN}분보다 긴 영상은 분석할 수 없어요. ${MAX_VIDEO_MIN}분 안으로 줄여서 올려 주세요.`,
      );
      return;
    }
    setUploadRatio(0);
    videoSecRef.current = videoSec;
    restart.reset(); // 지난번 '다시 시작' 실패 문장을 지움
    submit.reset(); // 지난번 올리기 실패 문장도 지움 (감지하는 동안 남아 있지 않게)

    // 영상 올리기와 시선·몸짓 감지를 같이 돌림 (12/3 인서 님: 감지가 끝날 때까지 올리기를 기다리지 않게)
    // 감지는 꼭 필요함 — 엔진은 영상에서 대신 감지하지 않아서 브라우저가 보내야 리포트에 나옴.
    // 분석 시작은 영상을 다 올리고 감지도 끝난 뒤 (submitRehearsal이 timeline을 기다림)
    // 못 했거나('건너뛰기', 화면을 떠남, 모델을 못 받음 등) null이면 감지 없이 분석
    const abort = new AbortController();
    detectAbortRef.current = abort;
    const startedAt = performance.now();
    setDetecting({ ratio: 0, leftSec: null });
    const timeline = detectVideoFile(file, {
      signal: abort.signal,
      onProgress: (ratio) => {
        const spentSec = (performance.now() - startedAt) / 1000;
        // 처음 몇 초는 모델을 올리는 시간이 섞여 어림이 크게 틀려서 조금 지난 뒤부터 보여 줌
        const leftSec = ratio >= 0.03 ? (spentSec / ratio) * (1 - ratio) : null;
        setDetecting({ ratio, leftSec });
      },
    }).then((frames) => {
      // 내 감지일 때만 지움 — 올리기가 바로 실패해 다른 파일을 고르면, 늦게 끝난 지난 감지가 새 감지 표시를 지우지 않게 (#320 승민 님)
      if (detectAbortRef.current === abort) {
        detectAbortRef.current = null;
        setDetecting(null);
      }
      return createTimeline(frames, null, { slideVideo: true });
    });
    // 올리기가 먼저 실패하면 아무도 timeline을 기다리지 않음 → 거절돼도 처리 안 된 오류로 남지 않게
    timeline.catch(() => undefined);
    // 고른 파일을 바로 올리고, 성공하면 분석 중 창을 띄움
    submit.mutate(
      {
        source: 'UPLOAD',
        externalAiConsent,
        video: file,
        fileName: file.name,
        contentType: getVideoType(file),
        timeline,
        onUploadProgress: setUploadRatio,
      },
      {
        onSuccess: (attempt) => {
          setExternalAiConsent(false);
          setShowSaved(!externalAiConsent);
          if (externalAiConsent)
            setAnalyzing({ attemptId: attempt.attemptId, videoSec, source: 'UPLOAD' });
        },
        // 올리기가 먼저 실패하면 감지도 그만둠
        onError: () => {
          detectAbortRef.current?.abort('failed');
          setDetecting(null);
        },
      },
    );
  }

  // '분석 다시 시작': 남겨 둔 회차·영상으로 분석 시작만 다시 (영상을 다시 올리지 않음)
  function handleRestart(info: AnalysisRestart) {
    submit.reset(); // 다시 시작이 실패하면 그 오류만 보이게
    restart.mutate(info, {
      onSuccess: (attempt) => {
        setExternalAiConsent(false);
        setShowSaved(info.storeOnly === true);
        if (info.storeOnly) return;
        setAnalyzing({
          attemptId: attempt.attemptId,
          videoSec: videoSecRef.current,
          source: 'UPLOAD',
        });
      },
    });
  }

  // '파일 고르기'로 골랐을 때
  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = ''; // 같은 파일을 다시 골라도 반응하도록 비움
    if (file !== undefined) handleFile(file);
  }

  // 칸에 끌어다 놓았을 때
  function handleDrop(event: DragEvent<HTMLFormElement>) {
    event.preventDefault(); // 안 막으면 브라우저가 영상을 새 탭으로 열어 버림
    setIsDragging(false);
    const file = event.dataTransfer.files[0];
    if (file !== undefined) handleFile(file);
  }

  return (
    <PageHero
      eyebrow={<ProposalSwitch proposalId={proposalId} />}
      title="발표 리허설"
      subtitle="실시간으로 발표하거나, 찍어 둔 영상을 올려 주세요."
    >
      <div className={styles.page}>
        <ModeBar
          proposalId={proposalId}
          mode="upload"
          attemptLabel="다음 회차"
          attemptNo={attempts === undefined ? null : getNextAttemptNo(attempts)}
        />

        {/* 실시간 발표 화면과 같은 자리 — 회차 줄 아래, 올리는 칸 밖 (12/4 인서 님) */}
        <ExternalAiChoice
          checked={externalAiConsent}
          disabled={isBusy}
          onChange={setExternalAiConsent}
        />

        <form
          className={`${styles.dropzone} ${isDragging ? styles.dragging : ''}`}
          onDragOver={(event) => {
            event.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
        >
          <span className={styles.icon} aria-hidden="true">
            ↑
          </span>
          <h2 className={styles.dropTitle}>
            {isUploading
              ? `영상을 올리고 있어요 ${Math.round(uploadRatio * 100)}%`
              : detecting !== null
                ? `영상에서 시선과 몸짓을 읽고 있어요 ${Math.round(detecting.ratio * 100)}%`
                : isBusy
                  ? '분석을 준비하고 있어요' // 다 올린 뒤에도 업로드 완료 → 분석 시작이 남음
                  : '발표 영상을 여기에 끌어다 놓으세요'}
          </h2>
          <p className={styles.dropText}>
            {isUploading && detecting !== null
              ? `시선과 몸짓도 같이 읽고 있어요 ${Math.round(detecting.ratio * 100)}%. 이 탭을 열어 둔 채로 기다려 주세요.`
              : detecting !== null
                ? describeDetectLeft(detecting.leftSec)
                : `mp4 · mov 파일을 올릴 수 있어요 (최대 ${MAX_VIDEO_GB}GB). 올릴 때마다 회차가 하나 늘어요.`}
          </p>

          {isUploading && (
            <span
              className={styles.uploadBar}
              role="progressbar"
              aria-label="영상 올리기 진행 상황"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round(uploadRatio * 100)}
            >
              <span className={styles.uploadFill} style={{ width: `${uploadRatio * 100}%` }} />
            </span>
          )}

          {/* 영상을 다 올렸는데 감지가 남았으면 감지 진행 막대 */}
          {!isUploading && detecting !== null && (
            <span
              className={styles.uploadBar}
              role="progressbar"
              aria-label="시선·몸짓 읽기 진행 상황"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round(detecting.ratio * 100)}
            >
              <span className={styles.uploadFill} style={{ width: `${detecting.ratio * 100}%` }} />
            </span>
          )}

          {fileError !== null && (
            <p className={shared.error} role="alert">
              {fileError}
            </p>
          )}
          {failure !== null && (
            <p className={shared.error} role="alert">
              {failure.message}
            </p>
          )}

          {showSaved && (
            <p role="status" className={shared.text}>
              영상을 저장했어요. 아래 지난 리허설에서 외부 AI 분석을 시작할 수 있어요.
            </p>
          )}
          {savedAnalysis.error && (
            <p role="alert" className={shared.error}>
              {savedAnalysis.error.message}
            </p>
          )}
          <div className={shared.actions}>
            {/* 영상은 다 올렸는데 감지가 오래 걸릴 때: 그만두고 바로 분석 (리포트에 시선·몸짓 지표는 빠짐) */}
            {!isUploading && detecting !== null && (
              <button
                type="button"
                className={shared.outline}
                onClick={() => detectAbortRef.current?.abort('skip')}
              >
                {externalAiConsent ? '건너뛰고 바로 분석' : '건너뛰고 바로 저장'}
              </button>
            )}
            {restartInfo !== null && (
              <button
                type="button"
                className={shared.primary}
                disabled={isBusy}
                onClick={() => handleRestart(restartInfo)}
              >
                {restartInfo.storeOnly ? '저장 다시 시도' : '분석 다시 시작'}
              </button>
            )}
            <button
              type="button"
              className={restartInfo !== null ? shared.outline : shared.primary}
              disabled={isBusy}
              onClick={() => inputRef.current?.click()}
            >
              파일 고르기
            </button>
            <button
              type="button"
              className={shared.outline}
              disabled={isBusy}
              onClick={() => navigate(paths.rehearsal(proposalId))}
            >
              실시간으로 발표하기
            </button>
          </div>

          <input
            ref={inputRef}
            type="file"
            accept={ALLOWED_TYPES.join(',')}
            hidden
            onChange={handleChange}
          />
        </form>

        <section className={styles.history}>
          <header className={styles.historyHead}>
            <h2 className={styles.historyTitle}>지난 리허설</h2>
            {isAttemptsPending ? (
              <span className={`${skeleton.bone} ${styles.boneCount}`} aria-hidden="true" />
            ) : (
              <span className={shared.text}>{history.length}회</span>
            )}
          </header>

          {/* 받는 중: 회차 줄 자리를 회색으로 ('아직 리허설이 없어요'가 잠깐 보이지 않게) */}
          {isAttemptsPending ? (
            <ul className={styles.list} role="status" aria-label="지난 리허설을 불러오고 있어요">
              {HISTORY_BONE_WIDTHS.map((width, key) => (
                <li key={key} className={styles.item} aria-hidden="true">
                  <span className={`${skeleton.bone} ${styles.boneNo}`} />
                  <span className={styles.when}>
                    <span className={`${skeleton.bone} ${styles.boneWhen}`} style={{ width }} />
                  </span>
                  <span className={`${skeleton.bone} ${styles.boneChip}`} />
                  <span className={`${skeleton.bone} ${styles.boneButton}`} />
                </li>
              ))}
            </ul>
          ) : history.length === 0 ? (
            <p className={shared.text}>아직 리허설이 없어요. 첫 영상을 올려 보세요.</p>
          ) : (
            <ul className={styles.list}>
              {history.map((attempt) => (
                <li key={attempt.attemptId} className={styles.item}>
                  <strong className={styles.no}>{attempt.attemptNo}회차</strong>
                  {/* 키워드 수는 회차 목록 응답에 없어서 뺌. 점수는 11/23 회의에서 빼기로 함 */}
                  <span className={styles.when}>
                    {describeAttempt(attempt)}
                    {/* 실패한 회차는 왜 실패했는지 한 줄 더 (다시 하려면 위 칸에 영상을 다시 올림) */}
                    {attempt.status === 'FAILED' && (
                      <span className={styles.fail}>
                        {describeFail(attempt.failReason, attempt.videoSource)}
                      </span>
                    )}
                  </span>
                  <span
                    className={`${shared.chip} ${shared[attempt.status === 'UPLOADING' && attempt.savedVideoId ? 'neutral' : STATUS_CHIP[attempt.status].tone]}`}
                  >
                    {attempt.status === 'UPLOADING' && attempt.savedVideoId
                      ? '저장 완료'
                      : STATUS_CHIP[attempt.status].text}
                  </span>
                  {/* 끝난 회차는 리포트로, 분석 중인 회차는 분석 중 창으로. 올리는 중·실패한 회차는 버튼 없음 (실패 이유는 위 설명 글에) */}
                  {attempt.savedVideoId && attempt.status === 'UPLOADING' && (
                    <button
                      type="button"
                      className={`${shared.outline} ${shared.small}`}
                      disabled={isBusy}
                      onClick={() => setConfirmAttempt(attempt)}
                    >
                      외부 AI 분석 시작
                    </button>
                  )}
                  {attempt.status === 'DONE' && (
                    <button
                      type="button"
                      className={`${shared.outline} ${shared.small}`}
                      onClick={() => navigate(paths.report(proposalId, attempt.attemptId))}
                    >
                      리포트 보기
                    </button>
                  )}
                  {attempt.status === 'ANALYZING' && (
                    <button
                      type="button"
                      className={`${shared.outline} ${shared.small}`}
                      onClick={() => handleShowAnalysis(attempt)}
                    >
                      분석 보기
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {confirmAttempt !== null && (
        <dialog
          ref={consentDialog}
          className={dialogStyles.dialog}
          aria-labelledby="saved-analysis-title"
          onClose={() => setConfirmAttempt(null)}
        >
          <h2 className={dialogStyles.title} id="saved-analysis-title">
            이 회차의 외부 AI 분석을 시작할까요?
          </h2>
          <p className={dialogStyles.text}>{externalAiNotice}</p>
          <p className={shared.text}>기기 지표가 없는 영상은 일부 지표가 생략돼요.</p>
          <div className={shared.actions}>
            <button
              ref={cancelConsent}
              type="button"
              className={shared.outline}
              onClick={() => consentDialog.current?.close()}
            >
              취소
            </button>
            <button
              type="button"
              className={shared.primary}
              onClick={() => {
                consentDialog.current?.close();
                savedAnalysis.mutate(confirmAttempt);
              }}
            >
              분석 시작
            </button>
          </div>
        </dialog>
      )}
      {analyzing !== null && (
        <AnalysisDialog
          proposalId={proposalId}
          attemptId={analyzing.attemptId}
          videoSec={analyzing.videoSec}
          source={analyzing.source}
          onClose={(stillAnalyzing) => {
            // 아직 분석 중인데 닫았으면 계속 지켜봄 — 끝나면 헤더의 알림(종)에 뜸
            if (stillAnalyzing) watchAnalysis(proposalId, analyzing.attemptId, analyzing.source);
            setAnalyzing(null);
          }}
        />
      )}
    </PageHero>
  );
}
