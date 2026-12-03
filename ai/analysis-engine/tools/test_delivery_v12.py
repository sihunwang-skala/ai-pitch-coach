"""기준표 1.2 전달력 시험: 쉼 비율·모든 구간 소리 군말 (결정기록 50, 구현기록 222).

무엇
  ① 문장 중간 쉼 비율 = 말한 구간 안에서 문장이 안 끝났는데 0.5초 이상 빈 시간 ÷ 말한 구간, 숨·문장 끝 뒤 쉼은 안 셈
  ② 기준표 segments.filler_sound_all이 켜지면 filler_sounds를 모든 구간으로(everywhere=True) 부름, 꺼지면 예전처럼
  ③ 전달력 비중 합 1, 쉼 비율 0.11 이하 만점·0.2 이상 1점, 군말 3.0 이하 만점·7.0 이상 1점
방법: 사인파 소리 + 정해 둔 단어(Whisper 없이), filler_sounds는 대역
실행: .venv/bin/python tools/test_delivery_v12.py
"""
import copy
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import audio as A, scoring as S  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


RUB = json.loads((ROOT / "rubric.json").read_text())
tone = (0.3 * np.sin(2 * np.pi * 220 * np.arange(A.SR * 60) / A.SR)).astype(np.float32)


def words(gaps):
    """단어 0.4초씩, 사이 간격 목록대로."""
    out, t = [], 1.0
    for g in gaps + [0.2]:
        out.append({"start": round(t, 2), "end": round(t + 0.4, 2), "word": "발표", "prob": 0.9})
        t += 0.4 + g
    return out


# ① 간격 0.2초 × 10(숨, 안 셈) + 1.0초 × 2(문장 중간, 셈) → 2.0 ÷ (단어 13개 5.2초 + 간격 4.0초)
ws = words([0.2] * 10 + [1.0, 1.0])
m, _, _, _ = A.analyze_audio(tone, ws, RUB)
span = ws[-1]["end"] - ws[0]["start"]
check("① 문장 중간 쉼 비율", round(m["pause_ratio"], 3), round(2.0 / span, 3))
ws[10]["word"] = "발표입니다."  # 첫 1초 쉼 앞 단어가 문장 끝 → 그 쉼은 안 셈
m, _, _, _ = A.analyze_audio(tone, ws, RUB)
check("① 문장 끝 뒤 쉼은 안 셈", round(m["pause_ratio"], 3), round(1.0 / span, 3))
m, _, _, _ = A.analyze_audio(tone, words([0.2] * 12), RUB)
check("① 0.5초 미만 숨만 있으면 0", m["pause_ratio"], 0.0)

# ② 모든 구간 소리 군말 스위치
seen = []
real = A.filler_sounds
try:
    A.filler_sounds = lambda *a, everywhere=False, **k: seen.append(everywhere) or []
    A.analyze_audio(tone, words([0.2] * 12), RUB)
    off = copy.deepcopy(RUB)
    off["segments"].pop("filler_sound_all")
    A.analyze_audio(tone, words([0.2] * 12), off)
finally:
    A.filler_sounds = real
check("② 1.2는 모든 구간, 옛 기준표는 예전처럼", seen, [True, False])

# ③ 기준값
parts = {p["metric"]: p for p in RUB["items"]["delivery"]["parts"]}
check("③ 전달력 비중 합 1", round(sum(p["weight"] for p in parts.values()), 6), 1.0)
check("③ 문장 중간 쉼 0.03 → 5점, 0.08 → 1점", (S.part_score(0.03, parts["pause_ratio"]), S.part_score(0.08, parts["pause_ratio"])), (5.0, 1.0))
check("③ 군말 3.0 → 5점, 7.0 → 1점", (S.part_score(3.0, parts["filler_per_min"]), S.part_score(7.0, parts["filler_per_min"])), (5.0, 1.0))
check("③ 기준표 1.2", RUB["version"], "1.2")

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
