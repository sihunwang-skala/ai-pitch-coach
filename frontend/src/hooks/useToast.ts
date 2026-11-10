// hooks/useToast.ts — 잠깐 떴다 사라지는 안내 문구의 상태 (화면에는 <Toast message={toast} />로 그림)
import { useCallback, useEffect, useState } from 'react';

const TOAST_MS = 2500; // 안내가 떠 있는 시간

export function useToast() {
  // 같은 문구를 다시 띄워도 시간이 새로 시작되도록 객체로 보관
  const [current, setCurrent] = useState<{ message: string } | null>(null);

  useEffect(() => {
    if (current === null) return;
    const timer = setTimeout(() => setCurrent(null), TOAST_MS);
    return () => clearTimeout(timer);
  }, [current]);

  const showToast = useCallback((message: string) => setCurrent({ message }), []);

  return { toast: current?.message ?? null, showToast };
}
