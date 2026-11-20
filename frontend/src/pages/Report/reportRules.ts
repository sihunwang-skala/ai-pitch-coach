// pages/Report/reportRules.ts — 발표 리포트에서 "무엇을 보여 줄지" 고르는 규칙
// 화면 모양(컴포넌트)과 나눠 둠: 규칙만 바꿔도 화면은 그대로, 나중에 테스트하기도 쉬움
import type { ReportAlert, ReportFocus, ReportItem, ReportView } from '@/types/api';

// 영상 옆 "문제 구간" 목록에 넣을 구간 (누르면 그 시각부터 재생)
// 고칠 점만 (제목이 "문제 구간"이라 잘한 점·판단 보류는 뺌), 눌러서 갈 시각이 있는 것만. 순서는 서버가 준 시작 시각 순
export function pickProblems(alerts: ReportAlert[]): ReportAlert[] {
  return alerts
    .filter((alert) => alert.type === 'improve')
    .filter((alert) => alert.startSec !== null);
}

// "먼저 고칠 것" 카드에 보여 줄 한 가지
export interface FirstFix {
  title: string; // 큰 글씨 한 줄 (예: '평균 발화 속도부터 고쳐 보세요')
  description: string | null; // 아래 설명 (예: '지금 400음절/분 · 기준 260~350음절/분')
  startSec: number | null; // 있으면 "그 장면 보기" 버튼으로 영상 이동
}

// 가장 고칠 지표(focus) 하나와 그 지표가 속한 항목
interface Candidate {
  item: ReportItem;
  focus: ReportFocus;
  score: number;
}

// 리포트 맨 위 "먼저 고칠 것" — null이면 카드를 안 보여 줌
// 규칙(임시): 항목마다 엔진이 골라 준 "가장 고칠 지표(focus)" 중 점수가 가장 낮은 것 하나.
// 핵심 키워드가 생기면(회의 안건 4) "빠진 키워드"가 1순위가 될 수 있음
export function pickFirstFix(report: ReportView): FirstFix | null {
  // 1. focus 점수가 가장 낮은 항목 찾기 (Java의 for문으로 최솟값 찾기와 같음)
  //    엔진은 측정 못 한 항목·이미 만점인 항목의 focus를 null로 줌 → 건너뜀
  //    점수가 같으면 앞 항목 (서버가 항목 순서를 고정해서 줌: 발화 속도 → 전달력 → 시선·안정감 …)
  let worst: Candidate | null = null;
  for (const item of report.items) {
    const focus = item.focus;
    if (focus === null || focus.score === null) continue;
    if (worst === null || focus.score < worst.score) {
      worst = { item, focus, score: focus.score };
    }
  }
  if (worst === null) return null; // 고칠 지표가 하나도 없음 → 카드 안 보여 줌

  // 2. 그 항목의 첫 번째 고칠 구간 → "그 장면 보기" 버튼이 갈 시각
  const { item, focus } = worst;
  const firstScene = report.alerts.find(
    (alert) => alert.item === item.key && alert.type === 'improve' && alert.startSec !== null,
  );

  // 3. 화면 글자 만들기 ('~부터'는 받침과 상관없이 자연스러워서 씀)
  const name = focus.label ?? item.label ?? '이 항목';
  const description = [
    focus.valueText === null ? null : `지금 ${focus.valueText}`,
    focus.target, // 예 '기준 260음절/분~350음절/분', '5% 이하면 만점'
  ]
    .filter((part) => part !== null)
    .join(' · ');

  return {
    title: `${name}부터 고쳐 보세요`,
    description: description === '' ? null : description,
    startSec: firstScene?.startSec ?? null, // 고칠 구간이 없으면 null → 버튼 안 보임
  };
}
