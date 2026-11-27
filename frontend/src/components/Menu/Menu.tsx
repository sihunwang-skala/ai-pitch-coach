// components/Menu/Menu.tsx — 버튼을 누르면 아래로 열리는 드롭다운 메뉴 (바깥 클릭·Esc로 닫힘)
import { useEffect, useRef, useState, type MouseEvent, type ReactNode } from 'react';
import styles from './Menu.module.css';

interface MenuProps {
  label: ReactNode; // 버튼 안에 보이는 내용
  triggerClassName: string; // 버튼 모양은 쓰는 쪽에서 정함
  triggerLabel?: string; // 버튼 안의 글만으로 뜻을 알기 어려울 때 읽어 줄 이름 (예: '나' 동그라미)
  panelClassName?: string; // 열리는 메뉴의 모양을 덧입힐 때
  children: ReactNode; // MenuItem 목록
  align?: 'left' | 'right'; // 메뉴가 버튼의 어느 쪽 끝에 맞춰 열리는지
  size?: 'default' | 'wide'; // wide = 두 줄짜리 항목이 들어가는 넓은 메뉴 (제안 바꾸기)
}

export function Menu({
  label,
  triggerClassName,
  triggerLabel,
  panelClassName = '',
  children,
  align = 'right',
  size = 'default',
}: MenuProps) {
  const [isOpen, setIsOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isOpen) return;

    function handlePointerDown(event: PointerEvent) {
      if (event.target instanceof Node && !rootRef.current?.contains(event.target)) {
        setIsOpen(false);
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') setIsOpen(false);
    }

    document.addEventListener('pointerdown', handlePointerDown);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [isOpen]);

  // 항목을 눌렀을 때만 닫음 (이름·이메일 같은 설명 줄을 눌러도 닫히지 않게)
  function handlePanelClick(event: MouseEvent<HTMLDivElement>) {
    if (event.target instanceof Element && event.target.closest('[role="menuitem"]')) {
      setIsOpen(false);
    }
  }

  return (
    <div className={styles.root} ref={rootRef}>
      <button
        type="button"
        className={`${styles.trigger} ${triggerClassName}`}
        aria-label={triggerLabel}
        aria-haspopup="menu"
        aria-expanded={isOpen}
        onClick={() => setIsOpen((prev) => !prev)}
      >
        {label}
      </button>
      {isOpen && (
        <div
          className={`${styles.panel} ${styles[align]} ${size === 'wide' ? styles.wide : ''} ${panelClassName}`}
          role="menu"
          onClick={handlePanelClick}
        >
          {children}
        </div>
      )}
    </div>
  );
}
