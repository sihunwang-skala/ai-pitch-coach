// pages/Report/ReportPage.tsx — 발표 리포트 (피그마 v5 '리포트 — 탭 1 발표 리포트')
// 영상 다시 보기 + 문제 구간 + 장별 시간 · 말 빠르기 → 점수 영역 → 항목별 점수와 근거(펼치면 근거 카드 셋) → 다음 연습 배너
// "PDF로 저장" = 브라우저 인쇄 창(window.print)에서 PDF로 저장. 종이에 맞는 모양은 각 CSS의 @media print가 맡음
import { useRef, useState } from 'react';
import shared from '@/pages/Rehearsal/shared.module.css';
import { useParams } from 'react-router';
import { Loading, PaneBody } from '@/components';
import { isReportNotReady, useReportQuery } from '@/queries/report';
import type { ReportView } from '@/types/api';
import { formatKoreanDate } from '@/utils/date';
import { parseId } from '@/utils/params';
import { CoachChat } from './components/CoachChat';
import { ItemScores } from './components/ItemScores';
import { NextPracticeBanner } from './components/NextPracticeBanner';
import { ReportLoading } from './components/ReportLoading';
import { ScoreSummary } from './components/ScoreSummary';
import { VideoReview } from './components/VideoReview';
import { pickProblems, printTitle } from './reportRules';
import { usePrintTitle } from './usePrintTitle';
import styles from './ReportPage.module.css';

export function ReportPage() {
  const params = useParams();
  const proposalId = parseId(params.proposalId);
  const attemptId = parseId(params.attemptId);
  const { data: report, error, isPending } = useReportQuery(proposalId, attemptId);

  // 주소가 잘못된 경우는 바깥 틀(RehearsalLayout)이 없는 화면으로 처리함
  if (proposalId === null || attemptId === null) return null;
  if (isPending) return <Loading />;
  // 분석 중(409 REPORT_NOT_READY): 리포트 자리를 회색으로 두고 '리포트 만드는 중' — 끝나면 리포트를 다시 받아 바로 바뀜
  // key: 다른 회차로 넘어가면 지켜보던 회차(떠날 때 알림에 올림)도 새로 정함
  if (isReportNotReady(error)) {
    return (
      <PaneBody>
        <ReportLoading key={attemptId} proposalId={proposalId} attemptId={attemptId} />
      </PaneBody>
    );
  }
  // 실패(409 ATTEMPT_ANALYSIS_FAILED)·그 밖의 오류는 서버 문구를 그대로 보여 줌
  if (error) return <p className={styles.error}>{error.message}</p>;

  // key: 다른 회차로 넘어가도 같은 라우트라 화면이 그대로 남음 → 회차마다 새로 만들어
  // 영상 상태(다시 받은 횟수·돌아갈 위치·실패 안내)가 지난 회차에서 넘어오지 않게 함
  return <Report key={attemptId} proposalId={proposalId} report={report} />;
}

function Report({ proposalId, report }: { proposalId: number; report: ReportView }) {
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
  usePrintTitle(printTitle(header));

  return (
    <PaneBody>
      <div className={styles.page}>
        <div className={styles.head}>
          <div>
            <h1 className={styles.title}>발표 리포트</h1>
            <p className={styles.sub}>
              {header.attemptNo}회차 · {header.proposalTitle}
              {/* 종이에는 탭 줄의 회차 고르기(날짜)가 안 나와서 연습한 날을 붙임 */}
              {header.rehearsedAt !== null && (
                <span className={styles.printOnly}>
                  {' '}
                  · {formatKoreanDate(header.rehearsedAt)} 연습
                </span>
              )}
            </p>
          </div>
          <button
            type="button"
            className={`${shared.outline} ${styles.printButton}`}
            onClick={() => window.print()}
          >
            PDF로 저장
          </button>
        </div>
        <VideoReview
          videoRef={videoRef}
          videoId={header.videoId}
          failed={videoFailed}
          onFailedChange={setVideoFailed}
          header={header}
          problems={pickProblems(report.alerts)}
          slideTimeline={report.slideTimeline}
          onSeek={seek}
        />
        <ScoreSummary score={report.score} />
        <ItemScores
          items={report.items}
          score={report.score}
          evidence={report.evidence}
          canSeek={header.videoId !== null && !videoFailed}
          onSeek={seek}
        />
        <NextPracticeBanner proposalId={proposalId} report={report} />
      </div>
      {/* 리포트 오른쪽 아래에 붙는 대화창. 회차가 바뀌면 Report가 새로 만들어져서 대화도 비워짐 (위 key) */}
      <CoachChat
        proposalId={proposalId}
        attemptId={header.attemptId}
        canSeek={header.videoId !== null && !videoFailed}
        onSeek={seek}
      />
    </PaneBody>
  );
}
