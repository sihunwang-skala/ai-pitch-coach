// components/Tabs/Tabs.tsx — 콘텐츠 영역 안의 밑줄 탭 (발표 리포트·꼬리질문 리포트·회차 비교 등)
import styles from './Tabs.module.css';

export interface TabItem {
  value: string;
  label: string;
  disabled?: boolean;
  title?: string; // 마우스를 올리면 보이는 설명 (꺼진 탭의 이유 등)
}

interface TabsProps {
  items: TabItem[];
  value: string; // 선택된 탭의 value
  onChange: (value: string) => void;
  tone?: 'light' | 'dark'; // dark = 짙은 배경(리포트 머리) 위의 흰 글자 탭 (피그마 v3 div.tabbar)
}

export function Tabs({ items, value, onChange, tone = 'light' }: TabsProps) {
  return (
    <div className={`${styles.tabs} ${tone === 'dark' ? styles.dark : ''}`} role="tablist">
      {items.map((item) => {
        const isSelected = item.value === value;
        return (
          <button
            key={item.value}
            type="button"
            role="tab"
            aria-selected={isSelected}
            className={`${styles.tab} ${isSelected ? styles.selected : ''}`}
            disabled={item.disabled}
            title={item.title}
            onClick={() => onChange(item.value)}
          >
            {item.label}
          </button>
        );
      })}
    </div>
  );
}
