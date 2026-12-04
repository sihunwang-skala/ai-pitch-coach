"""기준표 1.2 전달력 시험: 쉼 비율·모든 구간 소리 군말 (결정기록 50, 구현기록 222).

무엇
  ① 문장 중간 쉼 비율은 단어 사이의 실제 무음만 집계하며, 숨·문장 끝 뒤 쉼은 제외
  ② 기준표 1.2의 소리 군말 탐지·집계는 발표 구간 안에서만, 옛 기준표는 받아 적은 군말이 있는 창에서만
  ③ 전달력 비중 합 1, 쉼 비율 0.03 이하 만점·0.08 이상 1점, 군말 3.0 이하 만점·7.0 이상 1점
방법: 합성 음성과 정해 둔 전사 단어로 Whisper 없이 검증
실행: .venv/bin/python tools/test_delivery_v12.py
"""
import copy
import json
import sys
from pathlib import Path

import numpy as np
from scipy.signal import chirp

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


def sound(seconds, first_hz, last_hz):
    t = np.arange(round(seconds * A.SR)) / A.SR
    return (0.2 * chirp(t, first_hz, seconds, last_hz) * np.minimum(1, np.minimum(t, seconds - t) * 80)).astype(np.float32)


def write_sound(audio, time, samples):
    i = round(time * A.SR)
    audio[i:i + len(samples)] = samples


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

# 같은 단어 시각에 발화가 이어지는 경우와 실제로 쉬는 경우를 따로 검증한다.
ws = [{"start": 1.0, "end": 3.0, "word": "이어서", "prob": 0.9},
      {"start": 4.0, "end": 6.0, "word": "발표합니다.", "prob": 0.9}]
continuous = np.zeros(7 * A.SR, dtype=np.float32)
write_sound(continuous, 1.0, sound(5.0, 150, 270))
paused = continuous.copy()
paused[3 * A.SR:4 * A.SR] = 0
metrics_continuous, _, _, _ = A.analyze_audio(continuous, ws, RUB)
metrics_paused, _, _, _ = A.analyze_audio(paused, ws, RUB)
check("① 단어 타임스탬프 틈에 소리가 이어지면 쉼이 아님", metrics_continuous["pause_ratio"], 0.0)
check("① 같은 위치에서 실제로 쉬면 쉼으로 셈", 0.18 < metrics_paused["pause_ratio"] <= 0.2, True)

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

# 같은 발표 앞뒤에만 군말처럼 들리는 소리를 더해도, 실제 탐지의 결과와 절대 시각은 같아야 한다.
clean = np.zeros(64 * A.SR, dtype=np.float32)
ws = []
for i in range(28):
    t = 7.0 + i * 0.85
    write_sound(clean, t, sound(0.65, 100 + i % 4 * 20, 300 - i % 3 * 45))
    ws.append({"start": t, "end": t + 0.65, "word": "발표합니다", "prob": 0.9})
filler = sound(0.64, 220, 220)
write_sound(clean, 31.0, filler)  # 마지막 단어 뒤 1.5초 여유 안
with_noise = clean.copy()
for t in (2, 6.2, 40, 43, 46, 49, 52, 55, 58, 61):
    write_sound(with_noise, t, filler * 4)
metrics_clean, _, events_clean, _ = A.analyze_audio(clean, ws, RUB, start=7.0)
metrics_noise, _, events_noise, _ = A.analyze_audio(with_noise, ws, RUB, start=7.0)
check("② 첫 단어 앞 여유에서도 준비 구간 제외", events_noise["speech_window"]["start"], 7.0)
check("② 발표 구간 안의 군말은 녹화 시각으로 남김",
      any(f["source"] == "sound" and 30.95 <= f["t"] <= 31.1 for f in events_clean["fillers"]), True)
check("② 발표 전후 소리는 군말 후보와 분당 횟수에 영향 없음",
      (events_noise["fillers"], metrics_noise["filler_per_min"]), (events_clean["fillers"], metrics_clean["filler_per_min"]))

# ③ 기준값
parts = {p["metric"]: p for p in RUB["items"]["delivery"]["parts"]}
check("③ 전달력 비중 합 1", round(sum(p["weight"] for p in parts.values()), 6), 1.0)
check("③ 문장 중간 쉼 0.03 → 5점, 0.08 → 1점", (S.part_score(0.03, parts["pause_ratio"]), S.part_score(0.08, parts["pause_ratio"])), (5.0, 1.0))
check("③ 군말 3.0 → 5점, 7.0 → 1점", (S.part_score(3.0, parts["filler_per_min"]), S.part_score(7.0, parts["filler_per_min"])), (5.0, 1.0))
check("③ 기준표 1.4.1", RUB["version"], "1.4.1")

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
