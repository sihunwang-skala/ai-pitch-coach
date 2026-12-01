// src/utils/date.ts — 서버가 준 날짜 문자열을 화면 글자로 바꾸는 함수

const DAY_MS = 24 * 60 * 60 * 1000;

// '2026-11-28' 또는 '2026-11-05T14:20:00' → '11.28'
export function formatMonthDay(date: string): string {
  return date.slice(5, 10).replace('-', '.');
}

// '2026-11-28' → '11월 28일'
export function formatKoreanDate(date: string): string {
  return `${Number(date.slice(5, 7))}월 ${Number(date.slice(8, 10))}일`;
}

// '2026-11-05T14:20:00' → '14:20'
export function formatTime(dateTime: string): string {
  return dateTime.slice(11, 16);
}

// 오늘부터 그 날짜까지 남은 날 수. 오늘이면 0, 지났으면 음수
export function countDaysUntil(date: string, today: Date = new Date()): number {
  const target = new Date(
    Number(date.slice(0, 4)),
    Number(date.slice(5, 7)) - 1,
    Number(date.slice(8, 10)),
  );
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  return Math.round((target.getTime() - start.getTime()) / DAY_MS);
}

// 남은 날 수 → 'D-12' / 'D-day' / 'D+3'
export function formatDday(days: number): string {
  if (days === 0) return 'D-day';
  return days > 0 ? `D-${days}` : `D+${-days}`;
}

// Date → 'YYYY-MM-DD' (브라우저 날짜 = 한국 시간). toISOString은 UTC라 한국 00:00~08:59에 하루 전이 나옴
export function toDateKey(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${date.getFullYear()}-${month}-${day}`;
}
