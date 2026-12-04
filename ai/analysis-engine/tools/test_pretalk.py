"""발표 시작 전 점검 대화 빼기 + 총점 보류 시험 (analysis/pretalk.py, 12/2 지원 님 요청, 구현기록 204).

무엇
  ① 문장 판정: 점검 말(마이크·권한·설정)은 점검, 발표 시작 말(안녕하십니까·말씀드리겠습니다)이 있으면 점검 낱말이 있어도 발표
  ② split: 맨 앞 점검 문장만 빼고, 발표 중간의 점검 말은 그대로 / 점검으로 시작하지 않으면 예전과 같음
  ③ 전체 분석(받아 적기 대역): 회차 13 같은 39초 점검 대화 → 총점·100점 null, score_hold, 경고 / 충분히 발표한 녹화 → 예전처럼 총점
방법: 실제 Whisper·LLM 없이 — 받아 적기를 정해진 단어로 바꾸고, 소리는 ffmpeg 사인파
실행: .venv/bin/python tools/test_pretalk.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import pipeline as P, pretalk, rules  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


def words_of(lines, gap=0.25):
    """[(시작초, 문장)] → 단어 목록(단어마다 0.35초, 문장 끝에 마침표)."""
    out = []
    for t0, text in lines:
        t = t0
        toks = text.split()
        for i, w in enumerate(toks):
            out.append({"start": round(t, 2), "end": round(t + 0.35, 2), "word": w + ("." if i == len(toks) - 1 else ""),
                        "probability": 0.9})
            t += 0.35 + gap
    return out


# ① 문장 판정
check("① 마이크 점검은 점검", pretalk.is_setup("마이크가 안 켜진 거 아니에요?"), True)
check("① 권한 설정 불평은 점검", pretalk.is_setup("마이크 권한 설정 다 되어 있는데 왜 안 되냐?"), True)
check("① 맞장구만은 점검", pretalk.is_setup("네."), True)
check("① 발표 시작 말이 있으면 발표", pretalk.is_setup("안녕하십니까, 보안 설정 방안을 말씀드리겠습니다."), False)
check("① 보통 발표 문장은 발표", pretalk.is_setup("하루 평균 1200통의 전화가 들어옵니다."), False)

# ② split
S13 = [{"start": 0.5, "end": 3.0, "text": "마이크가 안 켜진 거 아니에요?"},
       {"start": 4.0, "end": 8.0, "text": "마이크 권한 설정 다 되어 있는데 왜 안 되냐?"},
       {"start": 9.0, "end": 9.5, "text": "네."},
       {"start": 12.0, "end": 20.0, "text": "안녕하십니까 실시간 발표를"}]
start, pre = pretalk.split(S13)
check("② 앞 점검 3문장을 빼고 발표 시작 12초", (start, len(pre)), (12.0, 3))
check("② 첫 문장이 발표면 예전과 같음", pretalk.split(S13[3:]), (None, []))
mid = [S13[3], {"start": 25, "end": 27, "text": "마이크 잘 들리시나요?"}]
check("② 발표 중간 점검 말은 그대로", pretalk.split(mid), (None, []))
check("② 전부 점검이면 시작 = 마지막 끝", pretalk.split(S13[:2]), (8.0, S13[:2]))
check("② drop_before", [w["start"] for w in pretalk.drop_before([{"start": 1}, {"start": 12}], 12.0)], [12])
check("③ hold 29초 → 보류", (pretalk.hold(29.0) or {}).get("message"), "평가할 발표 발화가 부족해요")
check("③ hold 30초 → 없음", pretalk.hold(30.0), None)

# ③ 전체 분석 (받아 적기 대역)
SETUP_13 = [(0.5, "마이크가 안 켜진 거 아니에요?"), (4.0, "마이크 권한 설정 다 되어 있는데 왜 안 되냐?"),
            (9.0, "설정 다시 눌러 볼게요"), (14.0, "소리 안 들리면 말해 줘"), (20.0, "카메라 켜진 거 맞죠?"),
            (34.0, "실시간 발표를")]
TALK = [(i * 6.0, "오늘 한빛시 민원 안내 서비스의 반복 문의를 줄이는 방법을 차례로 말씀드리겠습니다") for i in range(12)]
real_transcribe = P.A.transcribe
try:
    with tempfile.TemporaryDirectory() as d:
        for name, lines, secs in (("회차13", SETUP_13, 39.1), ("충분한 발표", [(0.5, "마이크 됐나요?")] + [(t + 4, x) for t, x in TALK], 80.0)):
            wav = Path(d) / f"{len(lines)}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=220:duration={secs}", str(wav)],
                           check=True)
            ws = words_of(lines)
            P.A.transcribe = lambda *a, _w=ws, **k: [dict(x) for x in _w]
            rep = P.analyze(wav, {}, "시험", use_llm=False, log=lambda s: None)
            if name == "회차13":
                check("③ 회차 13: 총점 null", (rep["total"], rep["total_100"]), (None, None))
                check("③ 회차 13: score_hold 안내", (rep["score_hold"] or {}).get("message"), "평가할 발표 발화가 부족해요")
                check("③ 회차 13: 점검 5문장 뺌", len(rep["pre_talk"]["sentences"]), 5)
                check("③ 회차 13: 경고에 측정 보류", any("측정 보류" in w for w in rep["warnings"]), True)
            else:
                check("③ 음성만 제공: 종합점수 보류", (rep["total"], rep["total_100"]), (None, None))
                check("③ 충분한 발표: 결측만 보류", rep["score_hold"]["reason"], "incomplete_items")
                check("③ 충분한 발표: 앞 점검 1문장만 뺌", len(rep["pre_talk"]["sentences"]), 1)
                check("③ 충분한 발표: 전사에 점검 말 없음", any("마이크" in s["text"] for s in rep["transcript"]), False)
finally:
    P.A.transcribe = real_transcribe

# ④ #236 지원 님 리뷰 P1: 첫 인사 없는 기술 발표 첫 문장은 빼지 않음(주제 낱말만으로는 점검 아님)
TECH = [{"start": 0.5, "end": 5, "text": "권한 관리는 역할별로 나누고 외부 접속은 이중 인증으로 보호합니다"},
        {"start": 6, "end": 11, "text": "보안 설정은 관리자 승인 뒤에만 바뀌며 실시간으로 이력을 남깁니다"},
        {"start": 12, "end": 15, "text": "월간 감사 보고서를 제출합니다"}]
check("④ 기술 발표 첫 문장들 그대로", pretalk.split(TECH), (None, []))
check("④ 테스트 결과 설명도 발표", pretalk.is_setup("부하 테스트 결과 초당 500건을 처리했습니다"), False)
check("④ 장치 말은 점검", pretalk.is_setup("카메라 켜진 거 맞죠?"), True)

# ⑤ #236 리뷰 P2: 제한 시간은 점검 뺀 발표 길이로, 위치는 영상 시각
rc2 = rules.check_time({"time_limit_min": 1}, 70.0, start=16.0)
check("⑤ 70초 영상·앞 16초 점검·제한 1분 → 54초 발표, 넘김 없음", (rc2["status"] != "걸림" and rc2["over_sec"], rc2["duration"]), (0.0, 54.0))
rc2b = rules.check_time({"time_limit_min": 1}, 100.0, start=16.0)
check("⑤ 넘기면 위치는 영상 시각(16+60=76초)·넘긴 초 24", (rc2b["items"][0]["t"], rc2b["over_sec"]), (76.0, 24.0))
check("⑤ start 없으면 예전과 같음", rules.check_time({"time_limit_min": 1}, 70.0)["over_sec"], 10.0)

# ⑥ #236 리뷰 2차 P1: 장치가 제안 내용인 문장은 남기고, 점검 의도가 분명한 문장만 뺌 (두 방향)
DEV_TALK = [{"start": 0.5, "end": 5, "text": "카메라는 교실마다 두 대씩 설치하고 영상은 내부 서버에만 보관합니다"},
            {"start": 6, "end": 10, "text": "마이크는 강단과 학생 좌석의 음성을 각각 수집합니다"}]
check("⑥ 장치가 주제인 발표 문장은 그대로", pretalk.split(DEV_TALK), (None, []))
check("⑥ 장치 점검 물음은 뺌", pretalk.is_setup("마이크 괜찮아요?"), True)
check("⑥ 점검 말투는 뺌", pretalk.is_setup("카메라 켜진 거 맞죠"), True)
check("⑥ 점검 뒤 장치 발표 문장부터 발표", pretalk.split([{"start": 0, "end": 2, "text": "마이크 들리세요?"}] + DEV_TALK)[0], 0.5)
check("⑥ 격식체 평서문은 점검 낱말이 있어도 발표", pretalk.is_setup("화면 공유는 관리자 승인 뒤에만 켜집니다"), False)

# ⑦ #236 리뷰 3차 P1: 정중한(격식체) 점검 대화만 있는 41초 → 보류 / 장비 사양·조건 설명은 발표
POLITE = ["지금 마이크 소리가 안 들립니다", "이어폰과 스피커 연결이 모두 끊겼습니다",
          "카메라가 계속 꺼져 있고 왼쪽 목록에도 장치가 보이지 않습니다", "마이크 권한을 다시 허용했습니다",
          "다시 마이크를 연결했는데 소리가 작습니다", "화면 공유가 안 보입니다", "스피커 연결이 안 됩니다", "카메라 인식이 안 됩니다"]
check("⑦ 정중한 장치 상태 문장은 점검", [pretalk.is_setup(x) for x in POLITE[:3]], [True, True, True])
check("⑦ 장비 사양은 발표", pretalk.is_setup("카메라는 교실마다 두 대씩 설치하고 영상은 내부 서버에만 보관합니다"), False)
check("⑦ 조건 설명은 발표", pretalk.is_setup("카메라가 꺼져 있어도 녹화는 서버에서 계속됩니다"), False)
real_t = P.A.transcribe
try:
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d) / "polite.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=41", str(wav)], check=True)
        ws = words_of([(i * 5.0 + 0.5, x) for i, x in enumerate(POLITE)])
        P.A.transcribe = lambda *a, _w=ws, **k: [dict(x) for x in _w]
        rep = P.analyze(wav, {}, "시험", use_llm=False, log=lambda s: None)
        check("⑦ 정중한 점검 8문장 41초 → 총점 보류", (rep["total_100"], (rep["score_hold"] or {}).get("reason")), (None, "short_speech"))
        check("⑦ 8문장 모두 점검으로 뺌", len(rep["pre_talk"]["sentences"]), 8)
finally:
    P.A.transcribe = real_t

# ⑧ 12/2 이어받음(구현기록 208): 멈춤·어두움·다시 해 보기 같은 녹화 점검 말 / 반대로 장치 없는 문장·조건 설명은 발표
MORE = ["녹화 버튼을 눌렀는데 화면이 멈춰 있습니다", "지금 카메라 화면이 어둡게 나옵니다", "다시 연결해 보겠습니다",
        "소리가 작게 들어가는 것 같습니다", "잠시만 기다려 주세요"]
check("⑧ 녹화 점검 말은 점검", [pretalk.is_setup(x) for x in MORE], [True] * len(MORE))
KEEP = ["시스템이 멈춰 있는 시간을 하루 10분 이내로 줄입니다", "카메라 화면은 어둡게 나와도 자동으로 보정합니다",
        "장애가 나면 다시 연결해 보는 대신 예비 서버로 넘깁니다", "확인 절차를 세 단계로 나눕니다"]
check("⑧ 장치 없는 문장·조건 설명은 발표", [pretalk.is_setup(x) for x in KEEP], [False] * len(KEEP))
seq = [{"start": i * 4.0, "end": i * 4.0 + 3.5, "text": t} for i, t in enumerate(POLITE[:4] + MORE[:3] + ["안녕하십니까 제안을 시작하겠습니다"])]
check("⑧ 점검 7문장 뒤 인사부터 발표", (pretalk.split(seq)[0], len(pretalk.split(seq)[1])), (28.0, 7))

# ⑨ 지원 님 재리뷰 4(구현기록 210): 고객 문제·제안 근거인 첫 문장은 장치+상태 낱말이 있어도 발표(녹화 장치 단서가 없거나 설명 말이 있음)
CASE = [{"start": 0.0, "end": 4.5, "text": "기존 CCTV 카메라는 노후화로 야간 화면이 어둡게 나옵니다."},
        {"start": 5.0, "end": 9.0, "text": "이 문제를 해결하기 위해 저조도에 강한 장비를 도입합니다."}]
check("⑨ 제안 근거 첫 문장은 그대로(두 문장 모두 발표)", pretalk.split(CASE), (None, []))
check("⑨ 단서 없는 장치 상태 평서문은 발표", [pretalk.is_setup(x) for x in ("카메라 화면이 어둡게 나옵니다", "교실 마이크가 꺼져 있습니다")], [False, False])
check("⑨ 녹화 단서가 있으면 점검", [pretalk.is_setup(x) for x in ("지금 카메라 화면이 어둡게 나옵니다", "제 마이크가 꺼져 있습니다")], [True, True])

# ⑩ 지원 님 재리뷰 5(구현기록 212): 발표의 시연 예고·인용은 다시 해 보기 규칙에 안 걸림 / 장치 점검 재시도만 뺌
DEMO_FIRST = [{"start": 0.0, "end": 4.0, "text": "먼저 시범 운영의 이중화 절차를 테스트해 보겠습니다."},
              {"start": 5.0, "end": 9.0, "text": "장애가 나면 예비 서버가 바로 이어받습니다."}]
check("⑩ 시연 예고 첫 문장은 발표", pretalk.split(DEMO_FIRST), (None, []))
check("⑩ 시연·확인 문장은 발표", [pretalk.is_setup(x) for x in ("이제 실제 화면으로 시연해 보겠습니다", "응답 속도를 확인해 보겠습니다",
                                                       "보안 절차를 다시 시작해 보는 과정을 보여 드리겠습니다")], [False, False, False])
check("⑩ 장치 점검 재시도는 점검", [pretalk.is_setup(x) for x in ("마이크 테스트 중입니다", "소리 확인해 보겠습니다", "다시 연결해 보겠습니다",
                                                         "잠시만 기다려 주세요")], [True, True, True, True])

# ⑪ 지원 님 재리뷰 6(구현기록 213): 발표 속 인용 "잠시만 기다려 주세요"는 발표 / 단독 "잠시만 기다려 주세요."는 점검
for q in ("상담 봇은 ‘잠시만 기다려 주세요’라고 안내합니다.", "상담 봇은 잠시만 기다려 주세요라고 안내합니다."):
    check("⑪ 인용 첫 문장은 발표: " + q[:12], pretalk.split([{"start": 0.0, "end": 4.0, "text": q},
                                                        {"start": 5.0, "end": 9.0, "text": "그 사이 근거 문서를 찾아 상담사에게 넘깁니다."}]), (None, []))
check("⑪ 단독 기다림 말은 점검", [pretalk.is_setup(x) for x in ("잠시만 기다려 주세요.", "네, 잠시만 기다려 주세요")], [True, True])

# ⑫ 지원 님 재리뷰 7 P1(구현기록 215): 조건 설명으로 시작한 정상 발표는 첫 문장을 빼지 않음 / 조건 없는 점검 물음·"말해 줘"는 계속 뺌
COND = "마이크가 안 들리면 발언권을 다음 참가자에게 넘겨요."
check("⑫ 조건 설명 첫 문장은 발표", pretalk.is_setup(COND), False)
check("⑫ 조건 첫 문장 split 그대로", pretalk.split([{"start": 0.0, "end": 4.0, "text": COND},
                                                {"start": 5.0, "end": 9.0, "text": "발언 순서는 화면 오른쪽에 표시됩니다."}]), (None, []))
check("⑫ 실제 점검 물음은 계속 뺌", [pretalk.is_setup(x) for x in ("마이크 안 들리나요?", "소리 안 들리면 말해 줘", "제 마이크 안 들리세요?")],
      [True, True, True])

# ⑬ 지원 님 재리뷰 7 P2(구현기록 215): 발표 시작(20초) 앞 준비 구간의 소리 군말만 0건 ↔ 10건으로 바꿔도 점수·지적이 같음
PRE = [(0.5, "마이크 됐나요?"), (6.0, "카메라 켜진 거 맞죠?")] + [(t + 20.0, x) for t, x in TALK]
real_fs = P.A.filler_sounds
try:
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d) / "pre.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=95", str(wav)], check=True)
        ws = [dict(x, prob=0.9) for x in words_of(PRE)]  # 명료도도 재지게(전달력 점수가 나오게)
        P.A.transcribe = lambda *a, **k: [dict(x) for x in ws]
        out = {}
        for n in (0, 10):
            fake = [{"t": 1.0 + i * 1.5, "end": 1.4 + i * 1.5, "word": "(음·어 소리)", "source": "sound"} for i in range(n)]
            P.A.filler_sounds = lambda *a, _f=fake, **k: [dict(x) for x in _f]
            rep = P.analyze(wav, {}, "시험", use_llm=False, log=lambda s: None)
            out[n] = rep
        a, b = out[0], out[10]
        check("⑬ 발표 시작 20초", a["pre_talk"]["end"], 20.0)
        check("⑬ 분당 군말 같음", (a["metrics"]["filler_per_min"]["value"], b["metrics"]["filler_per_min"]["value"]),
              (a["metrics"]["filler_per_min"]["value"],) * 2)
        check("⑬ 전달력·총점 같음", (b["items"]["delivery"]["score"], b["total_100"]), (a["items"]["delivery"]["score"], a["total_100"]))
        check("⑬ 구간 지적 같음", [(f["code"], f["start"]) for f in b["findings"]], [(f["code"], f["start"]) for f in a["findings"]])
        check("⑬ 군말 사건은 발표 구간만(영상 시각 그대로)", all(f["t"] >= 20.0 for f in b["events"]["fillers"]), True)
finally:
    P.A.transcribe = real_transcribe
    P.A.filler_sounds = real_fs

# ⑭ 준비 구간의 음량만 바뀌어도 발표 구간의 목소리 감지 기준과 채점은 그대로여야 한다.
def sine(seconds, amplitude):
    samples = np.arange(seconds * P.A.SR)
    return (amplitude * np.sin(samples * (2 * np.pi * 220 / P.A.SR))).astype(np.float32)


real_pitch_track = P.A.pitch_track
try:
    with tempfile.TemporaryDirectory() as d:
        talk = np.concatenate([sine(7, 0.004), np.zeros(2 * P.A.SR, dtype=np.float32)] * 3 + [sine(7, 0.004)])
        ws = words_of([(0.5, "마이크 됐나요?")]) + [
            {"word": "발표합니다" + ("." if i % 5 == 4 else ""), "start": 20.0 + i, "end": 20.4 + i, "prob": 0.9}
            for i in range(33)
        ]
        P.A.transcribe = lambda *a, **k: [dict(x) for x in ws]
        P.A.pitch_track = lambda audio: np.full(len(audio) // 320, np.nan)  # 높낮이 모델과 무관하게 음량 기준만 검증
        reports = []
        for name, prep in (("quiet", np.zeros(20 * P.A.SR, dtype=np.float32)), ("loud", sine(20, 0.9))):
            wav = Path(d) / f"{name}.wav"
            sf.write(wav, np.concatenate((prep, talk)), P.A.SR, subtype="FLOAT")
            reports.append(P.analyze(wav, {"exclude_restarts": False}, "시험", use_llm=False, log=lambda s: None))
        quiet, loud = reports
        check("⑭ 발표 시작 20초, 녹화 시각 유지", (loud["pre_talk"]["end"], loud["words"][0]["start"]), (20.0, 20.0))
        check("⑭ 분당 횟수 집계 구간도 준비 구간을 제외", loud["events"]["speech_window"]["start"], 20.0)
        for name in ("spm", "hesitation_per_min", "quiet_ratio", "trailing_drop_db"):
            check(f"⑭ 준비 음량과 무관한 {name}", loud["metrics"][name]["value"], quiet["metrics"][name]["value"])
        for key in ("speech_rate", "delivery"):
            value = quiet["items"][key]["score_100"]
            check(f"⑭ 준비 음량과 무관한 {key} 점수", (loud["items"][key]["score_100"], isinstance(value, int)), (value, True))
        check("⑭ 영상 없는 두 회차 모두 종합점수 보류", (loud["total_100"], quiet["total_100"]), (None, None))
        check("⑭ 점검 대화 필터를 적용한 점수는 1.0과 다른 버전", loud["rubric_version"] != "1.0", True)
finally:
    P.A.transcribe = real_transcribe
    P.A.pitch_track = real_pitch_track

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
