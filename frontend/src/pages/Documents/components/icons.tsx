// pages/Documents/components/icons.tsx — 자료 올리기 카드들이 같이 쓰는 작은 아이콘

// 위 화살표가 받침 위로 나가는 모양 (피그마 icon.upload)
export function UploadIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true">
      <path
        d="M7 9.5V1.5M3.5 5L7 1.5 10.5 5M1.5 9.5v3h11v-3"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function CloseIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden="true">
      <path
        d="M3.5 3.5l7 7M10.5 3.5l-7 7"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}
