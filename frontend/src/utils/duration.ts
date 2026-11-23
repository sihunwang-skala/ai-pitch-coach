// src/utils/duration.ts — 초를 화면에 보여 줄 시간 글자로 바꾸는 함수

// 초 → '분:초' 두 자리씩 (예: 418 → '06:58', 900 → '15:00')
export function formatClock(totalSec: number): string {
  const minutes = Math.floor(totalSec / 60);
  const seconds = totalSec % 60;
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
}

// 초 → '1분 20초' (0분이면 '20초', 딱 맞으면 '3분')
export function formatDuration(totalSec: number): string {
  const minutes = Math.floor(totalSec / 60);
  const seconds = totalSec % 60;
  if (minutes === 0) return `${seconds}초`;
  if (seconds === 0) return `${minutes}분`;
  return `${minutes}분 ${seconds}초`;
}
