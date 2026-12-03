"""구간 지적의 quote(그 구간에 말하던 문장) 시험 (scoring.attach_quotes, 12/3 시훈 님 #300 요청).

무엇
  ① 겹치는 문장: 10초 말 속도 창에 걸친 문장들을 시간순으로 잇는다
  ② 문장 사이 멈춤(겹치는 문장 없음): 멈추기 직전 문장 / 앞에 없으면 바로 뒤 문장 / 5초 넘게 떨어지면 null
  ③ 200자 넘으면 낱말 경계에서 자르고 "…" / start 없는 지적은 null / 빈 문장은 건너뜀
  ④ 전체 분석(받아 적기 대역): findings·findings_raw 모두 quote 칸이 있고, 있는 값은 전사 문장에서 온 것
방법: 실제 Whisper·LLM 없이 — 받아 적기를 정해진 단어로 바꾸고 소리는 ffmpeg 사인파
실행: .venv/bin/python tools/test_finding_quote.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import pipeline as P, scoring  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


S = [{"start": 0.0, "end": 4.0, "text": "안녕하십니까 한빛시 민원 안내 서비스를 말씀드리겠습니다."},
     {"start": 4.5, "end": 9.0, "text": "기본 단계에 35퍼센트를 배정했습니다."},
     {"start": 11.0, "end": 15.0, "text": "하루 평균 1200통의 전화가 들어옵니다."},
     {"start": 30.0, "end": 33.0, "text": "감사합니다."}]

f = scoring.attach_quotes([{"code": "SLOW_SPEECH", "start": 3.0, "end": 13.0}], S)[0]
check("① 10초 창에 걸친 세 문장", f["quote"], " ".join(x["text"] for x in S[:3]))
f = scoring.attach_quotes([{"code": "FILLER", "start": 5.0, "end": 5.4}], S)[0]
check("① 군말 한 점 → 그 문장", f["quote"], S[1]["text"])
f = scoring.attach_quotes([{"code": "MID_PAUSE", "start": 9.0, "end": 11.0}], S)[0]
check("② 문장 사이 멈춤 → 직전 문장", f["quote"], S[1]["text"])
f = scoring.attach_quotes([{"code": "LONG_SILENCE", "start": 25.0, "end": 29.5}], [S[3]])[0]
check("② 앞 문장 없음 → 바로 뒤 문장", f["quote"], S[3]["text"])
f = scoring.attach_quotes([{"code": "LONG_SILENCE", "start": 21.0, "end": 24.0}], S)[0]
check("② 5초 넘게 떨어짐 → null", f["quote"], None)
long = [{"start": 0, "end": 60, "text": "가나다 " * 100}]
q = scoring.attach_quotes([{"code": "FAST_SPEECH", "start": 1, "end": 11}], long)[0]["quote"]
check("③ 200자 넘으면 자르고 …", (len(q) <= scoring.QUOTE_MAX + 1, q.endswith("…"), q[-2] != " "), (True, True, True))
check("③ start 없으면 null", scoring.attach_quotes([{"code": "X", "start": None}], S)[0]["quote"], None)
check("③ 빈 문장은 건너뜀", scoring.attach_quotes([{"code": "FILLER", "start": 1, "end": 2}],
                                                 [{"start": 0, "end": 3, "text": "  "}])[0]["quote"], None)


def words_of(lines, gap=0.25):
    out = []
    for t0, text in lines:
        t = t0
        toks = text.split()
        for i, w in enumerate(toks):
            out.append({"start": round(t, 2), "end": round(t + 0.35, 2), "word": w + ("." if i == len(toks) - 1 else ""),
                        "probability": 0.9})
            t += 0.35 + gap
    return out


# 빠르게 말하다(간격 0.05) 길게 멈추는 발표 → 말 속도·멈춤 지적이 생기게
LINES = [(i * 9.0 + (6 if i == 4 else 0), "오늘 한빛시 민원 안내 서비스의 반복 문의를 줄이는 방법을 차례로 말씀드리겠습니다 하루 평균 천이백 통")
         for i in range(10)]
real = P.A.transcribe
try:
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d) / "q.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=100", str(wav)], check=True)
        ws = words_of(LINES, gap=0.05)
        P.A.transcribe = lambda *a, _w=ws, **k: [dict(x) for x in _w]
        rep = P.analyze(wav, {}, "시험", use_llm=False, log=lambda s: None)
        allf = rep["findings"] + rep["findings_raw"]
        check("④ 지적이 하나 이상", len(allf) > 0, True)
        check("④ 모든 지적에 quote 칸", all("quote" in x for x in allf), True)
        texts = " ".join(s["text"] for s in rep["transcript"])
        check("④ quote는 전사 문장에서 옴", all(x["quote"] is None or x["quote"].rstrip("…").split(" ")[0] in texts for x in allf), True)
        print("  예:", [(x["code"], (x["quote"] or "")[:30]) for x in rep["findings"][:3]])
finally:
    P.A.transcribe = real

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
