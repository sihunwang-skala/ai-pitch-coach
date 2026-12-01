// layouts/coachTarget.ts — 리포트 화면이 오른쪽 아래 AI 코치(CoachLauncher)에게 근거 회차를 알려 주는 통로
import { createContext, useContext, useEffect, useRef } from 'react';

// 리포트 화면이 알려 주는 것: 보고 있는 회차와 영상 옮기기
export interface CoachTarget {
  attemptId: number;
  attemptNo: number;
  canSeek: boolean;
  onSeek: (sec: number) => void;
}

export const SetCoachTargetContext = createContext<(target: CoachTarget | null) => void>(
  () => undefined,
);

// 리포트 화면에서 부름 — 이 화면에 있는 동안 코치의 근거를 이 회차로 (떠나면 다시 마지막 회차로)
// onSeek는 그릴 때마다 새 함수라 ref로 들고 있고, 회차·영상 여부가 바뀔 때만 알림
export function useCoachTarget(
  attemptId: number,
  attemptNo: number,
  canSeek: boolean,
  onSeek: (sec: number) => void,
) {
  const setTarget = useContext(SetCoachTargetContext);
  const seekRef = useRef(onSeek);
  useEffect(() => {
    seekRef.current = onSeek;
  }, [onSeek]);
  useEffect(() => {
    setTarget({ attemptId, attemptNo, canSeek, onSeek: (sec) => seekRef.current(sec) });
    return () => setTarget(null);
  }, [setTarget, attemptId, attemptNo, canSeek]);
}
