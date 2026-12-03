// pages/Report/ReportPage.tsx — 발표 리포트 (피그마 v3 '리포트 — 탭 1 발표 리포트')
// 종합 평가(탭: 말·시선·행동 / 전략별) → 영상 다시 보기 + 문제 구간 + 장별 시간 · 말 빠르기 → 점수 영역 → 항목별 점수와 근거(펼치면 근거 카드 셋) → 다음 연습 배너
// 제목·탭·회차 고르기·내보내기는 바깥 틀(RehearsalLayout)의 머리에 있음. 내보내기(PDF·그림·글자)는 ExportDialog
import { useRef, useState, type RefObject } from 'react';
import { useParams } from 'react-router';
import { useAttemptsQuery } from '@/queries/attempts';
import { useProposalQuery } from '@/queries/proposals';
import { isReportNotReady, useReportQuery } from '@/queries/report';
import type { ReportView, VideoSource } from '@/types/api';
import { useCoachTarget } from '@/layouts/coachTarget';
import { parseId } from '@/utils/params';
import { ItemScores } from './components/ItemScores';
import { NextPracticeBanner } from './components/NextPracticeBanner';
import { OverallVerdict } from './components/OverallVerdict';
import { ReportLoading, ReportSkeleton } from './components/ReportLoading';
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
  // 받는 동안: 도는 표시 대신 리포트 카드 자리를 회색으로 (피그마 '리포트 · 발표 리포트 (불러오는 중)'의 아래쪽)
  // 받고 나면 같은 자리에 카드가 들어와서 화면이 덜 흔들림. 회색 자리는 읽어 줄 글이 없어서 상태만 따로 알림
  if (isPending) {
    return (
      <div role="status" aria-label="발표 리포트를 불러오는 중이에요">
        <ReportSkeleton />
      </div>
    );
  }
  // 분석 중(409 REPORT_NOT_READY): 리포트 자리를 회색으로 두고 '리포트 만드는 중' — 끝나면 리포트를 다시 받아 바로 바뀜
  // key: 다른 회차로 넘어가면 지켜보던 회차(떠날 때 알림에 올림)도 새로 정함
  // 바깥 회색 칸(PaneBody)은 없음 — 리포트 머리(RehearsalLayout, #173) 아래에 카드를 바로 쌓음
  if (isReportNotReady(error)) {
    return <ReportLoading key={attemptId} proposalId={proposalId} attemptId={attemptId} />;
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
  const { data: attempts } = useAttemptsQuery(proposalId);
  const videoSource =
    attempts?.find((attempt) => attempt.attemptId === report.header.attemptId)?.videoSource ?? null;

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
  // 오른쪽 아래 AI 코치(헤더 틀이 띄움)의 근거를 이 회차로, 근거 인용을 누르면 이 영상이 그 시각부터 재생
  useCoachTarget(header.attemptId, header.attemptNo, header.videoId !== null && !videoFailed, seek);

  return (
    <>
      <ReportSections
        proposalId={proposalId}
        report={report}
        videoSource={videoSource}
        video={{ ref: videoRef, failed: videoFailed, onFailedChange: setVideoFailed, onSeek: seek }}
      />
    </>
  );
}

// 영상 칸을 움직이는 값. 내보내기(ExportDocument)에서는 null → 영상 칸 없이 문제 구간만
export interface ReportVideoControl {
  ref: RefObject<HTMLVideoElement | null>;
  failed: boolean;
  onFailedChange: (failed: boolean) => void;
  onSeek: (sec: number) => void;
}

// 리포트 본문: 종합 평가 → 영상 다시 보기 + 문제 구간 → 점수 → 항목별 점수와 근거 → 다음 연습 배너
// 화면(Report)과 내보내기(ExportDocument)가 같이 씀
export function ReportSections({
  proposalId,
  report,
  videoSource,
  video,
}: {
  proposalId: number;
  report: ReportView;
  videoSource: VideoSource | null; // 실시간 녹화·올린 영상 칩. 모르면 null
  video: ReportVideoControl | null;
}) {
  const { header } = report;
  const noop = () => undefined;
  const canSeek = video !== null && header.videoId !== null && !video.failed;
  // 종합 평가의 '전략별' 탭에 쓸 제안 전략. 받기 전·못 받으면 null (전략을 고르라는 문구)
  const { data: proposal } = useProposalQuery(proposalId);
  return (
    <div className={styles.page}>
      <OverallVerdict
        report={report}
        strategy={proposal?.presentationStrategy ?? null}
        printAll={video === null}
      />
      <VideoReview
        videoRef={video?.ref ?? null}
        videoId={video === null ? null : header.videoId}
        failed={video?.failed ?? false}
        onFailedChange={video?.onFailedChange ?? noop}
        header={header}
        videoSource={videoSource}
        problems={pickProblems(report.alerts)}
        slideTimeline={report.slideTimeline}
        onSeek={video?.onSeek ?? noop}
        showPlayer={video !== null}
      />
      <ScoreSummary score={report.score} />
      <ItemScores
        items={report.items}
        score={report.score}
        evidence={report.evidence}
        canSeek={canSeek}
        onSeek={video?.onSeek ?? noop}
      />
      <NextPracticeBanner proposalId={proposalId} report={report} />
    </div>
  );
}
