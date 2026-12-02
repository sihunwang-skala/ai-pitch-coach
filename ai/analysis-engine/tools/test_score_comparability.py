"""점수 비교 조건 시험 (기준표 1.1, 구현기록 216, 12/3 점수·회차 비교 헛점 검토).

무엇
  ① score_version: 조건이 다르면 rubric_version 문자가 갈림(상황 → msg → live 순서), 조건이 같으면 같음
  ② merge_messages: 메시지가 있으면 S1 자리에 전달 비율 — 승민 님 3·4회차 사례(S1이 빠져 분모만 줄던 문제)
  ③ 메시지 판정이 없으면 구성 점수를 내지 않음 / 메시지가 없으면 예전과 같음
  ④ 전체 분석: '다시' 구간 빼기 기본 끔, 리포트에 score_conditions
방법: 실제 Whisper·LLM 없이(받아 적기 대역, 소리는 ffmpeg 사인파)
실행: .venv/bin/python tools/test_score_comparability.py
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


MSG = {"messages": [{"id": "m1", "text": "대기 시간을 3분 이내로 줄입니다"}]}
base = P.rubric_for([], None)
v = str(base["version"])

# ① 버전 문자
check("① 조건 없음", P.score_version(base), v)
check("① 메시지 있음", P.score_version(P.rubric_for([], MSG)), v + "+msg")
check("① 결정 요청 + 메시지 + 실시간", P.score_version(P.rubric_for(["request"], MSG), live=True), v + "+request+msg+live")
check("① 같은 조건이면 같은 문자", P.score_version(P.rubric_for([], MSG)) == P.score_version(P.rubric_for([], MSG)), True)
check("① score_conditions 칸", P.score_conditions(P.rubric_for(["apology"], MSG), live=False),
      {"rubric": v, "context": ["apology"], "messages": True, "live": False})


def struct(passes):
    """S2~S5 통과 여부 → judge_structure 모양(메시지가 있으면 S1은 이미 빠져 있음)."""
    checks = [{"id": f"S{i}", "label": f"체크 {i}", "pass": p, "quote": "", "rejected": ""} for i, p in zip(range(2, 6), passes)]
    return {"checks": checks, "rate": sum(passes) / len(passes)}


def msgs(got, n):
    return {"checks": [{"id": f"m{i}", "pass": i < got} for i in range(n)], "delivered": got, "total": n}


# ② 승민 님 3·4회차: 3회차(메시지 없음) S1~S5 = 미·미·통·미·미 → 1/5 = 20점
r_msg = P.rubric_for([], MSG)
w = []
third = 1 / 5
# 4회차와 같은 S2~S5(미·통·미·미)에 메시지 3개 0개 전달 → 예전 1/4(25점), 이제 (1 + 0) / 5 = 20점: 메시지를 넣었다고 오르지 않음
s4 = P.merge_messages(struct([False, True, False, False]), msgs(0, 3), r_msg, w)
check("② S1 빠짐만으로는 안 오름(0/3 전달)", round(s4["rate"], 3), round(third, 3))
check("② S1 자리 체크 맨 앞·method messages", (s4["checks"][0]["id"], s4["checks"][0]["method"], s4["checks"][0]["share"]), ("S1", "messages", 0.0))
# 4회차 실제(S2 통과·S3 통과) + 0/3 → (2 + 0) / 5 = 40점 (예전 2/4 = 50점)
s4b = P.merge_messages(struct([True, True, False, False]), msgs(0, 3), r_msg, w)
check("② 4회차 실제: 2/5 = 0.4", round(s4b["rate"], 3), 0.4)
s_all = P.merge_messages(struct([True, True, False, False]), msgs(3, 3), r_msg, w)
check("② 다 전달하면 S1 통과·(2+1)/5", (s_all["checks"][0]["pass"], round(s_all["rate"], 3)), (True, 0.6))
s_part = P.merge_messages(struct([True, True, False, False]), msgs(2, 3), r_msg, w)
check("② 3개 중 2개 → S1은 0.667만큼", (s_part["checks"][0]["pass"], round(s_part["rate"], 3)), (False, round((2 + 2 / 3) / 5, 3)))

# ③ 메시지 판정이 없으면 구성 점수 없음 / 메시지 없는 발표 건이면 그대로
w = []
check("③ 메시지 판정 실패 → None", P.merge_messages(struct([True, True, True, True]), None, r_msg, w), None)
check("③ 경고 남김", any("구성 점수를 내지 않음" in x for x in w), True)
plain = struct([True, False, True, False])
check("③ 메시지 없는 기준표는 그대로", P.merge_messages(plain, None, base, []) is plain, True)

# ④ 전체 분석(받아 적기 대역): '다시' 구간 빼기 기본 끔, score_conditions·버전 문자
real = P.A.transcribe
try:
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d) / "a.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=70", str(wav)], check=True)
        ws, t = [], 0.5
        for i in range(10):
            for j, x in enumerate("오늘 반복 문의를 줄이는 방법을 차례로 말씀드리겠습니다".split()):
                ws.append({"start": round(t, 2), "end": round(t + 0.35, 2), "word": x + ("." if j == 5 else ""), "prob": 0.9})
                t += 0.6
            t += 1.0
        P.A.transcribe = lambda *a, **k: [dict(x) for x in ws]
        rep = P.analyze(wav, {}, "시험", use_llm=False, log=lambda s: None)
        check("④ '다시' 빼기 기본 끔", rep["restarts"]["excluded"], False)
        check("④ 버전 문자(조건 없음)", rep["rubric_version"], v)
        check("④ score_conditions", rep["score_conditions"], {"rubric": v, "context": [], "messages": False, "live": False})
        rep2 = P.analyze(wav, {"exclude_restarts": True}, "시험", use_llm=False, log=lambda s: None)
        check("④ 엔진 화면 스위치로 켜면 켜짐", rep2["restarts"]["excluded"], True)
finally:
    P.A.transcribe = real

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
