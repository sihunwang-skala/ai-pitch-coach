// pages/Report/ReportPage.tsx — 발표 리포트 (피그마 v4 '수정안 · 리포트 — 탭 1 발표 리포트')
// 1단계: 먼저 고칠 것 · 영상 다시 보기 + 문제 구간 · 요약 카드(발표 시간, 범위 밖 지표)
// 핵심 키워드·필수 항목·전달 지표 범위·슬라이드별 시간·AI 코치는 회의(안건 2·3·4·6) 뒤에 채움
import { useRef } from 'react';
import { useParams } from 'react-router';
import { Loading, PaneBody } from '@/components';
import { useReportQuery } from '@/queries/report';
import { parseId } from '@/utils/params';
import { FirstFixCard } from './components/FirstFixCard';
import { KpiCards } from './components/KpiCards';
import { VideoReview } from './components/VideoReview';
import { pickFirstFix, pickProblems } from './reportRules';
import styles from './ReportPage.module.css';

export function ReportPage() {
  const params = useParams();
  const proposalId = parseId(params.proposalId);
  const attemptId = parseId(params.attemptId);
  const { data: report, error, isPending } = useReportQuery(proposalId, attemptId);
  const videoRef = useRef<HTMLVideoElement>(null);

  // 영상을 그 시각으로 옮기고 재생. 영상이 화면 밖이면 보이게 스크롤
  function seek(sec: number) {
    const video = videoRef.current;
    if (video === null) return;
    video.currentTime = sec;
    video.scrollIntoView({ behavior: 'smooth', block: 'center' });
    void video.play().catch(() => undefined); // 브라우저가 자동 재생을 막아도 위치는 옮겨져 있음
  }

  // 주소가 잘못된 경우는 바깥 틀(RehearsalLayout)이 없는 화면으로 처리함
  if (proposalId === null || attemptId === null) return null;
  if (isPending) return <Loading />;
  // 분석 중(409 REPORT_NOT_READY)·실패(409 ATTEMPT_ANALYSIS_FAILED)도 서버 문구를 그대로 보여 줌
  if (error) return <p className={styles.error}>{error.message}</p>;

  const { header } = report;
  const firstFix = pickFirstFix(report);

  return (
    <PaneBody>
      <div className={styles.page}>
        <div>
          <h1 className={styles.title}>발표 리포트</h1>
          <p className={styles.sub}>
            {header.attemptNo}회차 · {header.proposalTitle}
          </p>
        </div>
        {firstFix !== null && (
          <FirstFixCard fix={firstFix} hasVideo={header.videoId !== null} onSeek={seek} />
        )}
        <VideoReview
          videoRef={videoRef}
          videoId={header.videoId}
          attemptNo={header.attemptNo}
          durationSec={header.durationSec}
          problems={pickProblems(report.alerts)}
          onSeek={seek}
        />
        <KpiCards header={header} metricRange={report.metricRange} />
      </div>
    </PaneBody>
  );
}
