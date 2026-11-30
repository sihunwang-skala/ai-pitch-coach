"""리포트 timing(단계별 시간) 시험 — #121 리뷰(지원) 반영, 구현기록 123.

무엇:
  ① StageTimer: 단계마다 직접 재고 반올림은 한 번만 — 앞 단계 반올림이 다음 단계 값을 바꾸지 않는지
  ② analyze 전체: total에 리포트를 묶은 뒤 도는 말버릇(habits)·청중 인상(impressions)까지 들어가는지,
     단계 합 ≤ total인지, judge·llm 칸이 LLM을 쓸 때만 생기는지
방법: 실제 LLM·Whisper 없이. 시계를 가짜(pipeline._now)로 바꾸고, 받아 적기·AI 판정·코칭·말버릇·인상을 대역으로 바꿔
      대역마다 정해진 초만큼 시계를 앞으로 민다(나머지 실제 계산은 시계를 안 움직임 → 0.0초).
      소리는 ffmpeg로 만든 3초 사인파(실제 소리 지표 계산을 거침)
실행: .venv/bin/python tools/test_stage_timing.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import pipeline as P  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


clock = [0.0]
real_now = P._now
P._now = lambda: clock[0]


def advance(sec):
    clock[0] += sec


# ── ① 반올림은 한 번만: stt 0.04초, audio 0.04초
# 예전 방식(audio = round(누적 0.08 − round(stt 0.04) = 0.0)) → 0.1로 부풀었다. 직접 재면 0.0
t = P.StageTimer()
t.start("stt"); advance(0.04); t.stop("stt")
t.start("audio"); advance(0.04); t.stop("audio")
r = t.result()
check("stt 0.04초 → 0.0", r["stt"], 0.0)
check("audio 0.04초 → 0.0 (앞 단계 반올림과 무관)", r["audio"], 0.0)
check("total 0.08초 → 0.1 (누적을 한 번 반올림)", r["total"], 0.1)
# 같은 이름을 두 번 재면 더한다
t.start("stt"); advance(1.0); t.stop("stt")
check("같은 단계 두 번은 합", t.result()["stt"], 1.0)

# ── ② analyze 전체 (대역 + 가짜 시계)
STEPS = {"stt": 5.0, "judge": 3.0, "llm": 2.0, "habits": 1.0, "impressions": 0.5}
WORDS = [{"start": 0.2 + i * 0.4, "end": 0.5 + i * 0.4, "word": w, "prob": 0.9}
         for i, w in enumerate("안녕하세요 오늘 발표를 시작하겠습니다 감사합니다".split())]
orig = (P.A.transcribe, P.judge_all, P.llm.coach, P.habits.find, P.impressions.make)


def fake_transcribe(*a, **k):
    advance(STEPS["stt"])
    return [dict(w) for w in WORDS]


def fake_judge(*a, **k):
    advance(STEPS["judge"])
    return None, None, None


def fake_coach(*a, **k):
    advance(STEPS["llm"])
    return {"summary": "", "questions": [], "number_check": [], "expert_followup": [], "model": "가짜"}


def fake_habits(*a, **k):
    advance(STEPS["habits"])
    return {}


def fake_impressions(*a, **k):
    advance(STEPS["impressions"])  # 리포트를 묶은 뒤, timing을 채우기 직전에 도는 단계
    return []


try:
    P.A.transcribe, P.judge_all, P.llm.coach = fake_transcribe, fake_judge, fake_coach
    P.habits.find, P.impressions.make = fake_habits, fake_impressions
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d) / "tone.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=3", str(wav)], check=True)

        clock[0] = 100.0
        rep = P.analyze(wav, {}, "시험", use_llm=True, log=lambda s: None)
        tm = rep["timing"]
        print("  LLM 켬:", tm)
        check("stt = 받아 적기 대역 5초", tm["stt"], 5.0)
        check("judge = AI 판정 대역 3초", tm["judge"], 3.0)
        check("llm = 코칭 대역 2초", tm["llm"], 2.0)
        check("habits = 말버릇 대역 1초", tm["habits"], 1.0)
        check("시계를 안 미는 실제 계산은 0초(audio·motion·script)", (tm["audio"], tm["motion"], tm["script"]), (0.0, 0.0, 0.0))
        check("total = 모든 대역 합 11.5초(말버릇·인상 포함)", tm["total"], sum(STEPS.values()))
        check("단계 합 ≤ total", sum(v for k, v in tm.items() if k != "total") <= tm["total"], True)

        clock[0] = 200.0
        rep = P.analyze(wav, {}, "시험", use_llm=False, log=lambda s: None)
        tm = rep["timing"]
        print("  LLM 끔:", tm)
        check("LLM 끄면 judge 칸 없음", "judge" in tm, False)
        check("LLM 끄면 llm 칸 없음", "llm" in tm, False)
        check("LLM 끄면 total = 받아 적기 + 말버릇 + 인상 6.5초", tm["total"], 6.5)
finally:
    P.A.transcribe, P.judge_all, P.llm.coach, P.habits.find, P.impressions.make = orig
    P._now = real_now

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
