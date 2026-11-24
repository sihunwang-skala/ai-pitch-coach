// pages/Report/ReportPage.tsx — 발표 리포트 (피그마 v4 '수정안 · 리포트 — 탭 1 발표 리포트')
// 1단계: 먼저 고칠 것 · 영상 다시 보기 + 문제 구간 · 요약 카드(발표 시간, 범위 밖 지표) · 전달 지표 표
// 핵심 키워드·필수 항목·전달 지표 범위·슬라이드별 시간·AI 코치는 회의(안건 2·3·4·6) 뒤에 채움
import { useRef, useState } from 'react';
import { useParams } from 'react-router';
import { Loading, PaneBody } from '@/components';
import { useReportQuery } from '@/queries/report';
import type { ReportView } from '@/types/api';
import { parseId } from '@/utils/params';
import { FirstFixCard } from './components/FirstFixCard';
import { KpiCards } from './components/KpiCards';
import { MetricTable } from './components/MetricTable';
import { VideoReview } from './components/VideoReview';
import { pickFirstFix, pickProblems } from './reportRules';
import styles from './ReportPage.module.css';

export function ReportPage() {
  const params = useParams();
  const proposalId = parseId(params.proposalId);
  const attemptId = parseId(params.attemptId);
  const { data: report, error, isPending } = useReportQuery(proposalId, attemptId);

  // 주소가 잘못된 경우는 바깥 틀(RehearsalLayout)이 없는 화면으로 처리함
  if (proposalId === null || attemptId === null) return null;
  if (isPending) return <Loading />;
  // 분석 중(409 REPORT_NOT_READY)·실패(409 ATTEMPT_ANALYSIS_FAILED)도 서버 문구를 그대로 보여 줌
  if (error) return <p className={styles.error}>{error.message}</p>;

  // key: 다른 회차로 넘어가도 같은 라우트라 화면이 그대로 남음 → 회차마다 새로 만들어
  // 영상 상태(다시 받은 횟수·돌아갈 위치·실패 안내)가 지난 회차에서 넘어오지 않게 함
  return <Report key={attemptId} report={report} />;
}

function Report({ report }: { report: ReportView }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [videoFailed, setVideoFailed] = useState(false); // 영상을 끝내 못 불러와 안내 문구를 보여 주는 중

  // 영상을 그 시각으로 옮기고 재생. 영상이 화면 밖이면 보이게 스크롤
  function seek(sec: number) {
    const video = videoRef.current;
    if (video === null) return;
    video.currentTime = sec;
    video.scrollIntoView({ behavior: 'smooth', block: 'center' });
    void video.play().catch(() => undefined); // 브라우저가 자동 재생을 막아도 위치는 옮겨져 있음
  }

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
          <FirstFixCard
            fix={firstFix}
            hasVideo={header.videoId !== null && !videoFailed}
            onSeek={seek}
          />
        )}
        <VideoReview
          videoRef={videoRef}
          videoId={header.videoId}
          failed={videoFailed}
          onFailedChange={setVideoFailed}
          attemptNo={header.attemptNo}
          durationSec={header.durationSec}
          problems={pickProblems(report.alerts)}
          onSeek={seek}
        />
        <KpiCards header={header} metricRange={report.metricRange} />
        <MetricTable metrics={report.metricRange.metrics} />
      </div>
    </PaneBody>
  );
}
