// src/utils/params.ts — 주소에서 읽은 값을 검사해서 바꾸는 함수

// 주소의 id 문자열을 숫자로 바꿈. 1 이상의 정수가 아니면 null (없는 화면으로 처리)
export function parseId(value: string | undefined): number | null {
  if (value === undefined || !/^[1-9]\d*$/.test(value)) return null;
  return Number(value);
}
