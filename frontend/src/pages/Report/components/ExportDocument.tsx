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
import { type ExportContents, sceneLine, sceneProblems } from '../exportRules';
import { ReportSections } from '../ReportPage';
import styles from './ExportDocument.module.css';

interface ExportDocumentProps {
  proposalId: number;
  report: ReportView;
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
  videoSource,
  contents,
  compare,
  compareLoading,
  onReady,
}: ExportDocumentProps) {
  const docRef = useRef<HTMLDivElement>(null);
  const calledRef = useRef(false);
  const scenes = sceneProblems(report).slice(0, MAX_SCENES);
  const videoId = report.header.videoId;
  // 장면 그림: undefined = 자르는 중, 배열 = 끝 (못 자른 장면은 null → 글로만)
  const [frames, setFrames] = useState<(string | null)[] | undefined>(
    contents.scenes && videoId !== null ? undefined : [],
  );

  useEffect(() => {
    if (!contents.scenes || videoId === null) return;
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
  }, [contents.scenes, videoId, report]);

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

  const { header } = report;
  const today = toDateKey(new Date()); // 브라우저 날짜 (UTC로 만들면 한국 아침엔 하루 전이 나옴)
  const capturedAny = frames?.some((frame) => frame !== null) ?? false;

  return createPortal(
    <div className={styles.offscreen} aria-hidden="true">
      <div ref={docRef} className={styles.doc}>
        <header className={styles.head}>
          <p className={styles.eyebrow}>{header.proposalTitle}</p>
          <h1 className={styles.title}>{header.attemptNo}회차 리포트</h1>
          <p className={styles.meta}>
            {header.rehearsedAt !== null && `${formatKoreanDate(header.rehearsedAt)} 연습 · `}
            {formatKoreanDate(today)} 내보냄
          </p>
        </header>

        {contents.report && (
          <ReportSections
            proposalId={proposalId}
            report={report}
            videoSource={videoSource}
            video={null}
          />
        )}

        {contents.scenes && (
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
