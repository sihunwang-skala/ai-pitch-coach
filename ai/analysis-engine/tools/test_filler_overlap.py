"""소리 군말이 받아 적은 군말과 겹치면 같은 것으로 보는지(audio.same_filler) 시험.

판정: 구간이 조금이라도(±0.3초) 겹치면 같은 군말, 떨어져 있으면 다른 군말. 예전 규칙(시작 시각만)이 놓친 경우를 포함.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import audio as A  # noqa: E402

bad = []
um = {"t": 22.28, "end": 22.5}
for name, (t0, t1), want in [("일찍 시작해 '음'까지 이어진 소리(예전에 두 번 셈)", (21.85, 22.4), True),
                             ("'음' 안에서 시작한 소리", (22.3, 22.6), True),
                             ("'음' 끝나고 0.2초 뒤 소리", (22.7, 23.0), True),
                             ("1초 떨어진 소리", (23.5, 23.9), False),
                             ("앞쪽 1초 떨어진 소리", (20.5, 21.0), False)]:
    got = A.same_filler(t0, t1, um)
    print(("✓" if got == want else "✗"), name, "→", got)
    if got != want:
        bad.append(name)
print("실패:", bad or "없음")
sys.exit(1 if bad else 0)
