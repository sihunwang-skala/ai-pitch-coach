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
      {"rubric": v, "context": ["apology"], "messages": True, "live": False, "exclude_restarts": False, "filler_rule": None})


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
        # 새 분석은 군말을 앞뒤 모두 멈춤 규칙으로 재서 +filler-iso가 붙는다(#424)
        check("④ 버전 문자(조건 없음)", rep["rubric_version"], v + "+filler-iso")
        check("④ score_conditions", rep["score_conditions"],
              {"rubric": v, "context": [], "messages": False, "live": False, "exclude_restarts": False, "filler_rule": "isolated"})
        rep2 = P.analyze(wav, {"exclude_restarts": True}, "시험", use_llm=False, log=lambda s: None)
        check("④ 엔진 화면 스위치로 켜면 켜짐", rep2["restarts"]["excluded"], True)
        check("④ '다시' 구간을 제외하면 비교 버전 분리", rep2["rubric_version"], v + "+exclude-restarts+filler-iso")
        check("④ 제외 조건 기록", rep2["score_conditions"]["exclude_restarts"], True)
finally:
    P.A.transcribe = real

# ⑤~⑩ 점수 계산 점검(12/3, 구현기록 218)
import numpy as np  # noqa: E402
from analysis import scoring as SC, audio as AU  # noqa: E402

# ⑤ 사사오입: 파이썬 round는 (1.0, 1.3) → 1.1, (1.0, 1.5) → 1.2로 내렸다
check("⑤ round1 x.x5는 올림", [SC.round1(x) for x in ((1.0 + 1.3) / 2, (1.0 + 1.5) / 2, (4.1 + 4.2) / 2, 4.45)], [1.2, 1.3, 4.2, 4.5])
two_item_rubric = dict(base, items={k: base["items"][k] for k in ("speech_rate", "delivery")}, total_min_items=None)  # 반올림 계산만 봄
its = {"speech_rate": {"score": 1.0}, "delivery": {"score": 1.3}}
check("⑤ 항목 평균을 먼저 반올림하지 않음", SC.total(its, two_item_rubric), 1.15)
check("⑤ 4.9와 5.0 평균", SC.total_100(SC.total({"speech_rate": {"score": 4.9}, "delivery": {"score": 5.0}}, two_item_rubric)), 99)

near = SC.score_items({"pause_ratio": .03001}, base)["delivery"]
part = next(p for p in near["parts"] if p["metric"] == "pause_ratio")
check("⑤ 3% 바로 밖은 반올림 뒤에도 구분", (part["value_text"], part["score"] < 5), ("3% 초과", True))
check("⑤ 아주 작은 양의 미소 비율", SC.fmt(base, "smile_ratio", .0002), "0.1% 미만")

# ⑥ 상황이 비중 합을 바꿔도(전달력 1.2) 같은 측정이면 총점에 들어가는 항목 수가 같다 — 0.5 기준은 비율로
m = {"filler_per_min": 3.0, "quiet_ratio": 0.1, "spm": 300, "fast_ratio": 0.0}
a, b = SC.score_items(m, base), SC.score_items(m, P.rubric_for(["request"], None))
check("⑥ 기본·결정 요청 모두 전달력 측정 불가(잰 비중 절반 미만)", (a["delivery"]["rule_score"], b["delivery"]["rule_score"]), (None, None))
check("⑥ coverage는 0~1 비율", all(0 <= it["coverage"] <= 1 for it in b.values()), True)
check("⑥ 총점 항목 수 같음", (SC.total_items(a, base), SC.total_items(b, P.rubric_for(["request"], None))),
      (["speech_rate"], ["speech_rate"]))


def words_at(tokens, t0, step=0.5):
    out, t = [], t0
    for x in tokens:
        out.append({"start": round(t, 2), "end": round(t + 0.4, 2), "word": x, "prob": 0.9})
        t += step
    return out


SR = AU.SR
tone = (0.3 * np.sin(2 * np.pi * 220 * np.arange(int(SR * 300)) / SR)).astype(np.float32)
body = "오늘 반복 문의를 줄이는 방법을 차례로 말씀드리겠습니다.".split() * 20
# ⑦ 대본에 없는 말버릇 낱말은 군말로만 — 말 속도 음절에 안 넣음("그러니까" 자리에 "음"이 있을 때와 속도가 같아야)
w1 = words_at(body[:10] + ["그러니까"] + body[10:40], 100.0)
w2 = words_at(body[:10] + ["음"] + body[10:40], 100.0)
m1, _, e1, _ = AU.analyze_audio(tone, w1, base, script="오늘 발표")
m2, _, e2, _ = AU.analyze_audio(tone, w2, base, script="오늘 발표")
check("⑦ 말버릇 낱말은 속도에서 빠짐(음과 같은 속도)", round(m1["spm"], 1), round(m2["spm"], 1))
check("⑦ 말버릇 낱말은 군말로 셈", (len(e1["fillers"]) >= 1, len(e2["fillers"]) >= 1), (True, True))

# ⑧ 분당 군말 분모 = 첫 말 ~ 마지막 말(앞 1초·뒤 1.5초 여유), 녹화 300초 전체가 아님
w3 = words_at(["음"] * 4 + body[:116], 100.0)  # 100초부터 60초 동안 말함
m3, _, e3, _ = AU.analyze_audio(tone, w3, base)
sw = e3["speech_window"]
check("⑧ 말한 구간", (sw["start"], round(sw["end"], 1)), (99.0, round(w3[-1]["end"] + 1.5, 1)))
check("⑧ 분당 군말 = 군말 ÷ 말한 구간(분)", round(m3["filler_per_min"], 2), round(len(e3["fillers"]) / ((sw["end"] - sw["start"]) / 60), 2))
check("⑧ 녹화 전체로 나눈 값보다 큼", m3["filler_per_min"] > len(e3["fillers"]) / 5.0, True)

# ⑨ 끝인사 뒤 쉼(pause_skip_contexts)은 구간 지적처럼 분당 멈춤에서도 뺌
ev = {"hesitations": [{"start": 10, "end": 12, "context": "pause"}, {"start": 50, "end": 52, "context": "end"}]}
check("⑨ 점수에 넣는 멈춤", [h["start"] for h in P.scored_hesitations(ev, base)], [10])
check("⑨ 분모 함수: speech_window 있으면 그 길이, 없으면 녹화 길이",
      (P.talk_seconds({"speech_window": {"start": 99.0, "end": 160.0}}, 300.0), P.talk_seconds({}, 300.0)), (61.0, 300.0))

# ⑩ analyze·rescore가 같은 입력: 대본이 비면 발표 건 스크립트, 형식이 잘못된 프레임은 뺌
check("⑩ 발표 건 스크립트로 채움", P.with_project_script({"script": " "}, {"script_text": "대본"})["script"], "대본")
check("⑩ timeline 대본이 있으면 그대로", P.with_project_script({"script": "내 대본"}, {"script_text": "대본"})["script"], "내 대본")
check("⑩ 형식이 잘못된 프레임 제외", len(P.valid_frames([{"t": 1.0}, {"t": "x"}, {"t": 2.0, "people": "많음"}, 3])), 1)

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
