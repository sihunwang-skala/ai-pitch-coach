// pages/Qa/qaDone.ts — '연습을 끝냈을 때' 창에 보여 줄 값을 만드는 계산
// 화면(QaDoneDialog)은 여기서 만든 값만 보여 줌

// 답변 하나에 평균 몇 초 걸렸는지
// totalAnswerSec: 답변한 시간을 모두 더한 값(초) / answeredCount: 끝낸 답변 수
export function getAverageAnswerSec(totalAnswerSec: number, answeredCount: number): number {
  if (answeredCount === 0) return 0;
  return Math.round(totalAnswerSec / answeredCount);
}

// 창의 제목과 그 아래 설명
export interface DoneText {
  title: string;
  description: string;
}

// answeredCount: 끝낸 답변 수 / isTimeUp: 연습 시간이 다 돼서 끝났는지
export function getDoneText(answeredCount: number, isTimeUp: boolean): DoneText {
  if (answeredCount === 0) {
    return {
      title: '답변 없이 연습을 끝냈어요',
      description: '답변이 없어서 분석할 내용이 없어요. 다시 연습해 보세요.',
    };
  }
  if (isTimeUp) {
    return {
      title: '연습 시간이 다 됐어요',
      description: `답변 ${answeredCount}개를 분석하는 중이에요. 끝나면 약한 질문을 알려 드려요.`,
    };
  }
  return {
    title: `질문 ${answeredCount}개에 답했어요`,
    description: '답변을 분석하는 중이에요. 끝나면 약한 질문을 알려 드려요.',
  };
}
