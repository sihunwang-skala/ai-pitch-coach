"""소리로 찾는 군말: 앞뒤 모두 짧은 멈춤이 있을 때만 센다 (#424, 12/4).

왜: 기준표 1.2부터 발표 전체에서 소리 검출을 하자, 앞이나 뒤 한쪽만 멈춘 소리(단어 안 늘어진 모음·말끝 여운)도 군말로 잡혀
    12/1 채점 녹화 6편이 13~45개(분당 3~7회)였다. 양쪽 멈춤으로 바꾸면 1~6개이고 사람이 표시한 군말(녹화03 157초·녹화05 167초)은 남는다.
방법: 소리 특징(높낮이·음색)을 고정한 가짜 음성으로 "변하지 않는 0.5초 소리" 하나를 만들고, 그 앞뒤의 멈춤만 바꿔 센다.
      #424 지원 님 리뷰의 기대값: 멈춤 없음·앞만·뒤만·양쪽·각각 90ms(멈춤 기준 100ms 미만) → 0/0/0/1/0
그리고 다시 채점(rescore)은 저장된 군말을 쓰므로, 새 규칙으로 잰 회차에만 비교 조건 +filler-iso가 붙는지 본다.
"""
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import audio as A, pipeline as P  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


N = 400            # 10ms 프레임 400개 = 4초
SEG = (200, 250)   # 2.0~2.5초: 높낮이·음색이 변하지 않는 소리(군말 후보)
rng = np.random.default_rng(0)


def run(pre, post):
    """후보 앞 pre프레임·뒤 post프레임을 멈춤(목소리 없음)으로 두고 군말 수를 센다."""
    voiced = np.ones(N, bool)
    a, b = SEG
    voiced[a - pre:a] = False
    voiced[b:b + post] = False
    f0 = 100 * 2 ** (rng.normal(0, 2, N) / 12)          # 평소엔 높낮이가 반음 단위로 흔들림
    f0[a:b] = 100.0                                     # 후보 구간은 높낮이 고정
    mf = rng.normal(0, 5, (13, N))                      # 평소엔 음색(MFCC)이 계속 변함
    mf[:, a:b] = 1.0                                    # 후보 구간은 음색 고정
    with patch.object(A.librosa, "pyin", lambda *x, **k: (f0, None, None)), \
            patch.object(A.librosa.feature, "mfcc", lambda *x, **k: mf):
        return len(A.filler_sounds(np.zeros(N * (A.SR // 100), np.float32), voiced, [], everywhere=True))


for name, pre, post, want in [("멈춤 없음", 0, 0, 0), ("앞만 멈춤", 15, 0, 0), ("뒤만 멈춤(말끝 여운)", 0, 15, 0),
                              ("앞뒤 모두 멈춤", 15, 15, 1), ("앞뒤 각각 90ms(기준 미만)", 9, 9, 0)]:
    check(f"소리 군말: {name}", run(pre, post), want)

# 비교 조건: 새 규칙으로 잰 회차만 +filler-iso, 기준표 번호는 그대로(화면은 "+" 앞이 1.4인지만 봄)
rub = P.rubric_for([], None)
check("새 규칙 회차 rubric_version", P.score_version(rub, filler_iso=True), f"{rub['version']}+filler-iso")
check("예전 회차 rubric_version", P.score_version(rub), str(rub["version"]))
check("score_conditions에 규칙 표시", P.score_conditions(rub, filler_iso=True)["filler_rule"], "isolated")

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
