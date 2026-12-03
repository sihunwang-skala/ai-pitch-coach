// pages/Report/components/ExportDocument.tsx — 내보낼 문서 (PDF로 인쇄하거나 PNG로 찍을 것)
// 화면에는 안 보이게 body 끝(화면 밖)에 그림. 인쇄할 때는 앱을 숨기고 이것만 보여 줌 (body[data-exporting='pdf'])
// 데이터·장면 그림·글꼴이 다 준비되면 onReady(문서 노드)를 한 번 부름
import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { videoDownloadUrl } from '@/api/videos';
import { captureFrames } from '@/lib/videoFrames';
import { MetricTable } from '@/pages/Compare/components/MetricTable';
import { ScoreChart } from '@/pages/Compare/components/ScoreChart';
import type { CompareView, ReportView, VideoSource } from '@/types/api';
import { formatKoreanDate, toDateKey } from '@/utils/date';
import {
  type ExportContents,
  localPracticedAt,
  type QaExport,
  sceneLine,
  sceneProblems,
} from '../exportRules';
import { ReportSections } from '../ReportPage';
import { QaExportSection } from './QaExportSection';
import styles from './ExportDocument.module.css';

interface ExportDocumentProps {
  proposalId: number;
  report: ReportView | null; // 발표 리포트·장면을 넣을 때만 (질의응답 리포트만 내보내면 null일 수 있음)
  qa: QaExport | null; // 질의응답 리포트를 넣을 때
  proposalTitle: string; // 발표 리포트가 없을 때 머리에 쓸 제안 이름
  videoSource: VideoSource | null;
  contents: ExportContents;
  compare: CompareView | null;
  compareLoading: boolean; // 회차 비교를 넣는데 아직 받는 중
  onReady: (node: HTMLElement) => void;
}

const MAX_SCENES = 6; // 장면은 문제 구간 앞에서부터 이만큼 (종이 한 장에 3×2)

export function ExportDocument({
  proposalId,
  report,
  qa,
  proposalTitle,
  videoSource,
  contents,
  compare,
  compareLoading,
  onReady,
}: ExportDocumentProps) {
  const docRef = useRef<HTMLDivElement>(null);
  const calledRef = useRef(false);
  // 장면은 발표 리포트가 있을 때만 (ExportDialog가 회차가 없으면 장면을 못 고르게 함)
  const wantsScenes = contents.scenes && report !== null;
  const scenes = report === null ? [] : sceneProblems(report).slice(0, MAX_SCENES);
  const videoId = report?.header.videoId ?? null;
  // 장면 그림: undefined = 자르는 중, 배열 = 끝 (못 자른 장면은 null → 글로만)
  const [frames, setFrames] = useState<(string | null)[] | undefined>(
    wantsScenes && videoId !== null ? undefined : [],
  );

  useEffect(() => {
    if (!wantsScenes || videoId === null) return;
    let alive = true;
    void captureFrames(
      videoDownloadUrl(videoId),
      scenes.map((scene) => scene.startSec ?? 0),
    ).then((result) => {
      if (alive) setFrames(result);
    });
    return () => {
      alive = false;
    };
    // 장면 목록은 리포트로 정해져서, 리포트·영상이 바뀔 때만 다시 자름
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wantsScenes, videoId, report]);

  const ready = frames !== undefined && !compareLoading;
  const onReadyRef = useRef(onReady);
  useEffect(() => {
    onReadyRef.current = onReady;
  }, [onReady]);

  // 다 준비되면 한 번만 부름. 글꼴과 그림이 그려진 다음 장면에서
  // (개발 모드의 StrictMode는 효과를 두 번 돌려서, 앞 것은 정리할 때 취소함)
  useEffect(() => {
    if (!ready) return;
    let cancelled = false;
    void document.fonts.ready.then(() =>
      requestAnimationFrame(() => {
        const node = docRef.current;
        if (cancelled || calledRef.current || node === null) return;
        calledRef.current = true;
        onReadyRef.current(node);
      }),
    );
    return () => {
      cancelled = true;
    };
  }, [ready]);

  const header = report?.header ?? null;
  // 머리: 발표 리포트를 넣으면 'N회차 리포트', 질의응답 리포트만이면 '질의응답 리포트'
  const withAttempt = header !== null && (contents.report || contents.scenes || contents.compare);
  const qaWhen = qa === null ? null : localPracticedAt(qa.practicedAt);
  const practicedOn = withAttempt ? header.rehearsedAt : qaWhen;
  const today = toDateKey(new Date()); // 브라우저 날짜 (UTC로 만들면 한국 아침엔 하루 전이 나옴)
  const capturedAny = frames?.some((frame) => frame !== null) ?? false;

  return createPortal(
    <div className={styles.offscreen} aria-hidden="true">
      <div ref={docRef} className={styles.doc}>
        <header className={styles.head}>
          <p className={styles.eyebrow}>{withAttempt ? header.proposalTitle : proposalTitle}</p>
          <h1 className={styles.title}>
            {withAttempt ? `${header.attemptNo}회차 리포트` : '질의응답 리포트'}
          </h1>
          <p className={styles.meta}>
            {practicedOn !== null && `${formatKoreanDate(practicedOn)} 연습 · `}
            {formatKoreanDate(today)} 내보냄
          </p>
        </header>

        {contents.report && report !== null && (
          <ReportSections
            proposalId={proposalId}
            report={report}
            videoSource={videoSource}
            video={null}
          />
        )}

        {contents.qa && qa !== null && <QaExportSection qa={qa} />}

        {wantsScenes && (
          <section className={styles.card}>
            <h2 className={styles.cardTitle}>발표 영상의 문제 구간 장면</h2>
            {scenes.length === 0 && <p className={styles.note}>짚을 구간이 없어요.</p>}
            {scenes.length > 0 && videoId !== null && frames !== undefined && !capturedAny && (
              <p className={styles.note}>영상에서 장면을 꺼내지 못해 시각과 내용만 넣었어요.</p>
            )}
            {videoId === null && scenes.length > 0 && (
              <p className={styles.note}>
                엔진에서 가져온 회차라 영상이 없어 시각과 내용만 넣었어요.
              </p>
            )}
            <ul className={styles.scenes}>
              {scenes.map((scene, index) => {
                const frame = frames?.[index] ?? null;
                return (
                  <li key={`${scene.startSec}-${index}`} className={styles.scene}>
                    {frame !== null && <img className={styles.frame} src={frame} alt="" />}
                    <p className={styles.sceneText}>{sceneLine(scene)}</p>
                  </li>
                );
              })}
            </ul>
          </section>
        )}

        {contents.compare && compare !== null && compare.attempts.length > 0 && (
          <section className={styles.card}>
            <h2 className={styles.cardTitle}>회차 비교</h2>
            <div className={styles.compare}>
              <MetricTable attempts={compare.attempts} metrics={compare.metrics} />
              <ScoreChart attempts={compare.attempts} onSelect={() => undefined} />
            </div>
          </section>
        )}
      </div>
    </div>,
    document.body,
  );
}
