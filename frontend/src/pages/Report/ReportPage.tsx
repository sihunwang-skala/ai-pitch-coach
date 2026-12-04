// pages/Report/ReportPage.tsx — 발표 리포트 (피그마 v3 '리포트 — 탭 1 발표 리포트')
// 이번 발표 점수 + 고칠 것(W-F2) → 영상 다시 보기 + 문제 구간 + 장별 시간 · 말 빠르기 → 접힌 상세(유형별 기준 · 메시지별 결과 · 근거 카드 · 항목별 점수) → 다음 연습 배너
// 카드·상세의 '이 문장 다시 말하기'는 같은 messageId로 PracticeDialog를 엶
// 제목·탭·회차 고르기·내보내기는 바깥 틀(RehearsalLayout)의 머리에 있음. 내보내기(PDF·그림·글자)는 ExportDialog
import { useRef, useState, type RefObject } from 'react';
import { useParams } from 'react-router';
import { useAttemptsQuery } from '@/queries/attempts';
import { isReportNotReady, useReportQuery } from '@/queries/report';
import type { ReportView, VideoSource } from '@/types/api';
import { useCoachTarget } from '@/layouts/coachTarget';
import { parseId } from '@/utils/params';
import { CoachingCards } from './components/CoachingCards';
import { NextPracticeBanner } from './components/NextPracticeBanner';
import { PracticeDialog } from './components/PracticeDialog';
import { ReportDetail, StrategyChecks } from './components/ReportDetail';
import { ReportLoading, ReportSkeleton } from './components/ReportLoading';
import { VideoReview } from './components/VideoReview';
import { messageRows } from './coachingRules';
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
  const [practiceMessageId, setPracticeMessageId] = useState<string | null>(null); // 다시 말하기 창을 연 메시지
  const { data: attempts } = useAttemptsQuery(proposalId);
  const videoSource =
    attempts?.find((attempt) => attempt.attemptId === report.header.attemptId)?.videoSource ?? null;

  // 영상을 그 시각으로 옮기고 재생. 영상이 화면 밖이면 보이게 스크롤
  // 이미 다 보이면 화면을 움직이지 않음 — 영상 바로 아래 장 칸을 눌렀는데 화면이 위로 튀어 윗부분이 잘려 보였음 (12/4 QA 12번)
  function seek(sec: number) {
    const video = videoRef.current;
    if (video === null) return;
    video.currentTime = sec;
    if (!isFullyVisible(video)) video.scrollIntoView({ behavior: 'smooth', block: 'center' });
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
        onPractice={setPracticeMessageId}
      />
      {practiceMessageId !== null && (
        <PracticeDialog
          proposalId={proposalId}
          report={report}
          messageId={practiceMessageId}
          messageText={
            messageRows(report).find((row) => row.messageId === practiceMessageId)?.text ?? null
          }
          onClose={() => setPracticeMessageId(null)}
        />
      )}
    </>
  );
}

// 요소가 화면(창) 안에 다 보이는지
function isFullyVisible(element: HTMLElement): boolean {
  const rect = element.getBoundingClientRect();
  return rect.top >= 0 && rect.bottom <= window.innerHeight;
}

// 영상 칸을 움직이는 값. 내보내기(ExportDocument)에서는 null → 영상 칸 없이 문제 구간만
export interface ReportVideoControl {
  ref: RefObject<HTMLVideoElement | null>;
  failed: boolean;
  onFailedChange: (failed: boolean) => void;
  onSeek: (sec: number) => void;
}

// 리포트 본문: 고칠 것 세 장 → 영상 다시 보기 + 문제 구간 → 접힌 상세 → 다음 연습 배너
// 화면(Report)과 내보내기(ExportDocument)가 같이 씀 — 내보내기는 상세를 펼친 채로, 다시 말하기 버튼 없이
export function ReportSections({
  proposalId,
  report,
  videoSource,
  video,
  onPractice = null,
}: {
  proposalId: number;
  report: ReportView;
  videoSource: VideoSource | null; // 실시간 녹화·올린 영상 칩. 모르면 null
  video: ReportVideoControl | null;
  onPractice?: ((messageId: string) => void) | null;
}) {
  const { header } = report;
  const noop = () => undefined;
  const canSeek = video !== null && header.videoId !== null && !video.failed;
  const onSeek = video?.onSeek ?? noop;
  return (
    <div className={styles.page}>
      <CoachingCards report={report} canSeek={canSeek} onSeek={onSeek} onPractice={onPractice} />
      <VideoReview
        videoRef={video?.ref ?? null}
        videoId={video === null ? null : header.videoId}
        failed={video?.failed ?? false}
        onFailedChange={video?.onFailedChange ?? noop}
        header={header}
        videoSource={videoSource}
        problems={pickProblems(report.alerts)}
        slideTimeline={report.slideTimeline}
        onSeek={onSeek}
        showPlayer={video !== null}
      />
      {/* 유형별 핵심 결과는 첫 화면에 (#409 W-F2), 펼치면 공통 기준이 이어서 (12/4 인서 님) */}
      <StrategyChecks
        report={report}
        canSeek={canSeek}
        onSeek={onSeek}
        defaultOpen={video === null}
      />
      <ReportDetail
        report={report}
        canSeek={canSeek}
        onSeek={onSeek}
        onPractice={onPractice}
        defaultOpen={video === null}
      />
      <NextPracticeBanner proposalId={proposalId} report={report} />
    </div>
  );
}
