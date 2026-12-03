// pages/ProposalHome/homeRules.ts — 제안 홈에서 "무엇을 어떻게 보여 줄지" (서버는 숫자만 줌)
// 화면(ProposalHomePage)과 나눠 둠: 문구·배지 규칙만 바꿔도 화면은 그대로
import { paths } from '@/paths';
import type { AttemptSummary, HomeTodoTarget, ProposalHomeView } from '@/types/api';
import { formatDday, toDateKey } from '@/utils/date';

export interface HomeStep {
  label: string;
  note: string | null; // 단계 이름 옆 한 줄. 처음 들어왔을 때는 이름만 (피그마 v3 '처음 들어왔을 때')
  state: 'done' | 'current' | 'todo';
  path: string; // 누르면 가는 화면
}

// 할 일 버튼 → 갈 화면
export function todoPath(target: HomeTodoTarget, proposalId: number): string {
  if (target === 'DOCUMENTS') return paths.documents(proposalId);
  if (target === 'REHEARSAL') return paths.rehearsal(proposalId);
  return paths.qa(proposalId);
}

// 발표일이 지났는지. 발표 당일까지는 준비 중 (내 제안의 '지난 발표'와 같은 기준). 발표일을 안 정했으면 false
export function isPresentationOver(daysLeft: number | null): boolean {
  return daysLeft !== null && daysLeft < 0;
}

// 히어로 제목: '제안 발표 D-5' · 발표일이 지났으면 '발표가 끝났어요' (D+6처럼 지난 날을 세지 않음)
export function homeTitle(daysLeft: number | null): string {
  if (daysLeft === null) return '제안 발표 준비';
  if (isPresentationOver(daysLeft)) return '발표가 끝났어요';
  return `제안 발표 ${formatDday(daysLeft)}`;
}

// 히어로 아래 한 줄. 발표가 끝났으면 더 다듬자는 말 대신 결과를 돌아보자는 말
export function homeSummary(home: ProposalHomeView, isOver = false): string {
  const count = home.attempts.length;
  if (isOver) {
    return count === 0
      ? '연습 기록 없이 발표를 마쳤어요.'
      : `${countWord(count)} 연습했어요. 리포트에서 연습 결과를 돌아봐요.`;
  }
  if (count === 0) {
    return home.analyzing
      ? '첫 리허설을 분석하고 있어요. 끝나면 무엇을 고칠지 알려 드려요.'
      : '자료 올리기부터 질의응답 연습까지, 아래 순서대로 준비해 보세요.';
  }
  return `${countWord(count)} 연습했어요. 아래 순서대로 한 번만 더 다듬어 보세요.`;
}

// 1 → '한 번', 2 → '두 번' … 10까지는 우리말, 그 위는 숫자 (피그마 "두 번 연습했어요")
const COUNT_WORDS = ['한', '두', '세', '네', '다섯', '여섯', '일곱', '여덟', '아홉', '열'];

export function countWord(count: number): string {
  return count >= 1 && count <= COUNT_WORDS.length ? `${COUNT_WORDS[count - 1]} 번` : `${count}번`;
}

// 질의응답 리포트를 받아 저장해 둬야 하는지 — 리허설을 했는데(질의응답을 할 수 있음) 아직 저장된 질의응답 리포트가 없을 때
// (질의응답을 마치고 리포트를 안 열고 홈으로 왔으면 서버에 리포트가 없음 → 홈에서 한 번 받아 둠, useQaReportSync)
export function needsQaSync(home: ProposalHomeView | undefined): boolean {
  return home !== undefined && !home.qaPracticed && home.attempts.length > 0;
}

// 이어서 할 일 한 줄 (화면이 바로 쓰는 모양: 누르면 갈 주소까지)
export interface HomeTodoItem {
  title: string;
  text: string;
  action: string;
  path: string;
}

// 이어서 할 일. 평소에는 서버가 고른 것 + 한 바퀴를 다 돌았으면 회차 비교·다음 회차 리허설(최대 3개),
// 발표가 끝났으면 리허설·연습을 권하지 않고 '리포트 보기' 하나
// (끝난 회차가 2개부터 회차 비교, 1개면 비교할 게 없으니 그 회차 리포트로)
export function homeTodoItems(
  home: ProposalHomeView,
  proposalId: number,
  isOver: boolean,
): HomeTodoItem[] {
  if (isOver) {
    const [only, ...rest] = home.attempts;
    if (only === undefined) return [];
    return [
      {
        title: '연습 결과 돌아보기',
        text:
          rest.length === 0
            ? '리허설 리포트로 연습한 결과를 다시 볼 수 있어요.'
            : '회차 비교로 연습하며 나아진 점을 다시 볼 수 있어요.',
        action: '리포트 보기',
        path:
          rest.length === 0 ? paths.report(proposalId, only.attemptId) : paths.compare(proposalId),
      },
    ];
  }
  const items = home.todos.map((todo) => ({
    title: todo.title,
    text: todo.text,
    action: todo.action,
    path: todoPath(todo.target, proposalId),
  }));
  return [...items, ...afterCycleItems(home, proposalId)].slice(0, MAX_TODO_ITEMS);
}

const MAX_TODO_ITEMS = 3; // 서버가 고르는 할 일과 같은 최대 개수

// 한 바퀴(리허설 → 질의응답)를 다 돈 뒤에도 할 일이 비지 않게 (12/4 인서 님: 회차 비교 보기 · 다음 회차 연습 둘 다)
// 서버는 덜 한 단계만 권해서, 다 하고 나면 목록이 비었음. 리허설 할 일이 이미 있으면 다음 회차 연습은 겹쳐서 뺌
function afterCycleItems(home: ProposalHomeView, proposalId: number): HomeTodoItem[] {
  const latest = home.attempts.at(-1);
  if (latest === undefined || !home.qaPracticed) return [];
  const review: HomeTodoItem =
    home.attempts.length >= 2
      ? {
          title: '회차 비교 보기',
          text: '회차 비교로 연습하며 나아진 점을 다시 볼 수 있어요.',
          action: '회차 비교 보기',
          path: paths.compare(proposalId),
        }
      : {
          title: '연습 결과 돌아보기',
          text: '리허설 리포트로 연습한 결과를 다시 볼 수 있어요.',
          action: '리포트 보기',
          path: paths.report(proposalId, latest.attemptId),
        };
  const hasRehearsal = home.todos.some((todo) => todo.target === 'REHEARSAL');
  const next: HomeTodoItem[] = hasRehearsal
    ? []
    : [
        {
          title: '다음 회차 리허설 하기', // 홈의 attempts는 완료 회차만이라 번호를 붙이면 실패·분석 중 회차만큼 틀림 (#368 지원 님)
          text: '지난 리포트에서 고칠 점을 다시 연습해 봐요.',
          action: '리허설 시작',
          path: paths.rehearsal(proposalId),
        },
      ];
  return [review, ...next];
}

// 4단계: ① 자료 올리기 ② 발표 스크립트(선택) ③ 발표 리허설 ④ 질의응답 연습
// 지금 단계(current) = 꼭 해야 하는 단계(①·③) 중 아직 안 한 첫 단계, 둘 다 했으면 ④. 스크립트는 선택이라 지금 단계가 되지 않음
// 한 줄 설명은 끝낸 단계나, 한 번이라도 연습한 뒤에만 붙임 (처음 들어왔을 때는 이름만)
export function homeSteps(home: ProposalHomeView, proposalId: number): HomeStep[] {
  const latest = home.attempts.at(-1);
  const slidesDone = home.slidesUploaded;
  const rehearsalDone = latest !== undefined;
  const current = !slidesDone ? 0 : !rehearsalDone ? 2 : 3;
  const state = (index: number, done: boolean): HomeStep['state'] =>
    done ? 'done' : index === current ? 'current' : 'todo';
  const showNotes = rehearsalDone || home.analyzing;

  return [
    {
      label: '자료 올리기',
      note: !slidesDone
        ? null
        : home.slidePageCount
          ? `발표 자료 ${home.slidePageCount}장`
          : '발표 자료 올림',
      state: state(0, slidesDone),
      path: paths.documents(proposalId),
    },
    {
      label: '발표 스크립트',
      note: showNotes ? '선택' : null,
      // 발표 대본을 올렸으면 완료. 선택 단계라 지금 단계(current)는 되지 않음
      state: home.scriptImported ? 'done' : 'todo',
      path: paths.script(proposalId),
    },
    {
      label: '발표 리허설',
      note: home.analyzing ? '분석 중' : latest ? `${latest.attemptNo}회차 분석 완료` : null,
      state: state(2, rehearsalDone),
      path: paths.rehearsal(proposalId),
    },
    {
      label: '질의응답 연습',
      note: home.qaPracticed ? '연습했어요' : rehearsalDone ? '연습할 수 있어요' : null,
      state: state(3, home.qaPracticed), // 질의응답 리포트가 있으면 완료
      path: paths.qa(proposalId),
    },
  ];
}

// 단계 사이 선: 지금 단계(또는 끝낸 마지막 단계)까지는 진하게, 그 뒤는 옅게 (피그마 v3 ol.stepper의 line)
export function stepLineReached(steps: HomeStep[], lineIndex: number): boolean {
  const reached = steps.reduce((last, step, index) => (step.state === 'todo' ? last : index), 0);
  return lineIndex < reached;
}

// 처음 들어왔을 때 4단계 안내 카드 (피그마 v3 section.card.guide)
export interface HomeGuide {
  lines: [string, string];
  action: string;
  path: string;
}

export function homeGuides(proposalId: number): HomeGuide[] {
  return [
    {
      lines: ['PPT를 올리면 AI가 꼭 말할 핵심 문장을 추천해요.', '빼거나 더해서 정리해 두세요.'],
      action: '자료 올리기',
      path: paths.documents(proposalId),
    },
    {
      lines: [
        'PPT 발표자 노트를 장표마다 초안으로 가져와요.',
        '내 말투로 고치면 리허설 때 기준이 돼요.',
      ],
      action: '스크립트 보기',
      path: paths.script(proposalId),
    },
    {
      lines: [
        '카메라로 바로 발표하거나 찍어 둔 영상을 올려요.',
        '분석이 끝나면 리포트로 넘어가요.',
      ],
      action: '리허설 하기',
      path: paths.rehearsal(proposalId),
    },
    {
      lines: [
        'AI 평가위원이 음성으로 묻고, 바로 음성으로 답해요.',
        '꼭 받고 싶은 질문은 미리 추가해요.',
      ],
      action: '연습 하기',
      path: paths.qa(proposalId),
    },
  ];
}

// 발표 팁 띠 — 4초마다 다음 팁 (피그마 v3 '발표 팁 카드')
export const HOME_TIPS = [
  '문장 끝마다 반 박자 쉬어 보세요. 말이 빨라지는 걸 막고, 듣는 사람이 따라올 틈이 생겨요.',
  '숫자를 말한 뒤에는 잠깐 멈춰 보세요. 중요한 숫자일수록 여운이 있어야 기억에 남아요.',
  '슬라이드를 넘기기 전에 청중을 한 번 바라보세요. 화면보다 사람을 볼 때 신뢰가 생겨요.',
];
export const TIP_INTERVAL_MS = 4000;

// 최근 연습 — 분석이 끝난 회차 중 최근 3개를 회차 순으로 (피그마 v3 section.card.recent)
const MAX_RECENT = 3;

export function recentAttempts(attempts: AttemptSummary[]): AttemptSummary[] {
  return attempts
    .filter((attempt) => attempt.status === 'DONE')
    .sort((a, b) => a.attemptNo - b.attemptNo)
    .slice(-MAX_RECENT);
}

// ── 발표까지 달력 (피그마 v3 section.card.calendar) ──

export interface CalendarDay {
  day: number | null; // 그 달 날짜. 앞뒤 빈칸은 null
  practiced: boolean; // 분석이 끝난 리허설을 한 날
  today: boolean;
  presentation: boolean; // 발표하는 날
}

export interface HomeCalendar {
  title: string; // '발표까지 12일'
  monthLabel: string; // '2026년 11월'
  weeks: CalendarDay[][];
  streak: number; // 오늘(또는 어제)까지 이어서 연습한 날 수
}

function calendarTitle(daysLeft: number | null): string {
  if (daysLeft === null) return '발표 달력';
  if (daysLeft === 0) return '오늘 발표해요';
  return daysLeft > 0 ? `발표까지 ${daysLeft}일` : '발표가 끝났어요';
}

// 오늘이 있는 달을 그림 (발표가 끝났으면 발표일이 있는 달 — 지난 발표일이 달력에 보이게). 연습한 날은 회차의 연습 시각(rehearsedAt) 날짜
// 연속 연습: 오늘부터 하루씩 거꾸로 세되, 오늘 아직 안 했으면 어제부터 셈 (오늘 아침에 끊긴 것으로 보지 않게)
export function homeCalendar(
  presentationDate: string | null,
  daysLeft: number | null,
  attempts: AttemptSummary[],
  today: Date = new Date(),
): HomeCalendar {
  const practicedKeys = new Set(
    attempts
      .filter((attempt) => attempt.status === 'DONE' && attempt.rehearsedAt !== null)
      .map((attempt) => (attempt.rehearsedAt ?? '').slice(0, 10)),
  );
  const shown =
    presentationDate !== null && isPresentationOver(daysLeft)
      ? new Date(Number(presentationDate.slice(0, 4)), Number(presentationDate.slice(5, 7)) - 1, 1)
      : today;
  const year = shown.getFullYear();
  const month = shown.getMonth();
  const todayKey = toDateKey(today);
  const firstWeekday = new Date(year, month, 1).getDay();
  const lastDay = new Date(year, month + 1, 0).getDate();

  const cells: CalendarDay[] = [];
  for (let i = 0; i < firstWeekday; i++) {
    cells.push({ day: null, practiced: false, today: false, presentation: false });
  }
  for (let day = 1; day <= lastDay; day++) {
    const key = toDateKey(new Date(year, month, day));
    cells.push({
      day,
      practiced: practicedKeys.has(key),
      today: key === todayKey,
      presentation: key === presentationDate,
    });
  }
  while (cells.length % 7 !== 0) {
    cells.push({ day: null, practiced: false, today: false, presentation: false });
  }
  const weeks: CalendarDay[][] = [];
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7));

  const cursor = new Date(year, month, today.getDate());
  if (!practicedKeys.has(todayKey)) cursor.setDate(cursor.getDate() - 1);
  let streak = 0;
  while (practicedKeys.has(toDateKey(cursor))) {
    streak += 1;
    cursor.setDate(cursor.getDate() - 1);
  }

  return {
    title: calendarTitle(daysLeft),
    monthLabel: `${year}년 ${month + 1}월`,
    weeks,
    streak,
  };
}
