// pages/Landing/FeatureIcon.tsx — 기능 소개에 쓰는 작은 아이콘 (문서 · 글 줄 · 마이크). 원래 랜딩에서 쓰던 것 그대로

export type FeatureIconKind = 'doc' | 'lines' | 'mic';

// 기능 카드의 작은 아이콘 (문서 · 글 줄 · 마이크)
export function FeatureIcon({ kind }: { kind: FeatureIconKind }) {
  const common = {
    width: 20,
    height: 20,
    viewBox: '0 0 20 20',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.6,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
  };
  if (kind === 'doc') {
    return (
      <svg {...common}>
        <path d="M5 2.5h6.5L15 6v11.5H5z" />
        <path d="M11.5 2.5V6H15M7.5 10h5M7.5 13h5" />
      </svg>
    );
  }
  if (kind === 'lines') {
    return (
      <svg {...common}>
        <path d="M4 6h12M4 10h9M4 14h6" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <rect x="7.5" y="2.5" width="5" height="9" rx="2.5" />
      <path d="M4.5 9.5a5.5 5.5 0 0 0 11 0M10 15v2.5" />
    </svg>
  );
}
