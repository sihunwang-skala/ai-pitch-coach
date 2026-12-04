export const coachDataNotice = (hasReport: boolean) =>
  hasReport
    ? '질문, 리포트 요약·전사 발췌와 발표 자료 일부를 외부 AI(OpenAI)에 보내요.'
    : '질문, 메시지, 대본·장표 일부와 RFP·제안서 발췌를 외부 AI(OpenAI)에 보내요.';

export const scriptDataNotice =
  '이 장의 대본·장표·표, 메시지와 관련 문서 발췌를 외부 AI(OpenAI)에 보내요.';
