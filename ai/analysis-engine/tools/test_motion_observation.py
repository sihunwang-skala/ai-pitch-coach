"""모션 최소 관측량·프레임 끊김·실시간 자막 대기 시간 시험 (구현기록 220, 12/3 지원 님 요청).

무엇
  ① 손이 안 보인 입력: 얼굴 만지기·손짓은 0이 아니라 측정 불가(None) / 손이 보이고 가만히 있으면 0
  ② 프레임이 14초 끊긴 입력: 끊긴 시간은 시선 이탈이 아니라 관찰 못 함(unobserved, reason frame_gap)
  ③ 얼굴이 3초 미만이면 시선·미소 비율을 내지 않음
  ④ GPU 받아 적기 대기: 실시간 자막 조각 15초, 전체 영상 120초, 12초 이하 4초
방법: 합성 프레임(0.1초 간격), Whisper·GPU 없이
실행: .venv/bin/python tools/test_motion_observation.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import audio as A, motion, pipeline, timeline as T  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


RUB = json.loads((ROOT / "rubric.json").read_text())


def frame(t, yaw=0.0, hands=True, face=True):
    f = {"t": round(t, 1), "pose": True, "ls": [0.4, 0.5], "rs": [0.6, 0.5], "nose": [0.5, 0.3],
         "lw": [0.38, 0.9], "rw": [0.62, 0.9], "lwVis": 0.9 if hands else 0.05, "rwVis": 0.9 if hands else 0.05}
    if face:
        f.update(face=True, yaw=yaw, pitch=0.0, smile=0.1)
    return f


def frames(t0, t1, **kw):
    return [frame(t0 + i / 10, **kw) for i in range(int(round((t1 - t0) * 10)))]


# ① 손이 안 보임 → 측정 불가, 손이 보이고 가만히 → 0
m, _, ev, warns = motion.analyze_motion(frames(0, 60, hands=False), RUB, 60.0)
check("① 손 안 보임: 얼굴 만지기·손짓 측정 불가", (m["face_touch_per_min"], m["gesture_ratio"], m["gesture_size"]), (None, None, None))
check("① 경고", any("측정 불가" in w for w in warns), True)
m, _, _, _ = motion.analyze_motion(frames(0, 60), RUB, 60.0)
check("① 손 보이고 가만히: 0", (m["face_touch_per_min"], m["gesture_ratio"]), (0.0, 0.0))

# ② 앞을 보다(0~60초) 옆을 봄(60~65) → 감지가 14초 끊김(65~79) → 다시 옆(79~84) → 앞(84~120)
fs = frames(0, 60) + frames(60, 65, yaw=45.0) + frames(79, 84, yaw=45.0) + frames(84, 120)
m, _, ev, warns = motion.analyze_motion(fs, RUB, 120.0)
spans = [(a["start"], a["end"]) for a in ev["gaze_away"]]
check("② 시선 이탈이 끊긴 14초를 넘지 않음", all(not (a < 66 and b > 78) for a, b in spans), True)
check("② 이탈 합계 10초 안팎(예전엔 24초)", round(sum(b - a for a, b in spans)), 10)
gap = [u for u in ev["unobserved"] if u.get("reason") == "frame_gap"]
check("② 끊긴 구간은 관찰 못 함", [(g["start"], g["end"]) for g in gap], [(64.9, 79.0)])
check("② 경고", any("끊긴 구간" in w for w in warns), True)

# ③ 얼굴 2초뿐 → 시선·미소 측정 불가
fs = frames(0, 2) + frames(2, 60, face=False)
m, _, _, _ = motion.analyze_motion(fs, RUB, 60.0)
check("③ 얼굴 3초 미만: 시선·미소 None", (m["gaze_front_ratio"], m["smile_ratio"]), (None, None))

# 표정 계수를 받지 못한 얼굴도 시선에는 쓸 수 있다.
fs = frames(0, 8)
for f in fs:
    del f["smile"]
rows = T.normalize({"frames": fs})["frames"]
m, se, _, _ = motion.analyze_motion(rows, RUB, 8.0)
check("시선만 관측", (len(rows), m["gaze_front_ratio"], m["smile_ratio"], se["smile"]), (80, 1.0, None, [None] * 8))
for f in rows[40:]:
    f["smile"] = 0.0
m, se, _, _ = motion.analyze_motion(rows, RUB, 8.0)
check("측정한 0과 결측 구분", (m["smile_ratio"], se["smile"]), (0.0, [None] * 4 + [0.0] * 4))
for f in rows[60:]:
    f["smile"] = .9
m, _, _, _ = motion.analyze_motion(rows, RUB, 8.0)
check("미소 분모는 유효 표정만", m["smile_ratio"], .5)
_, se, _, _ = motion.analyze_motion(frames(0, 4, hands=False) + frames(4, 8), RUB, 8.0)
check("손 없는 초와 정지한 초", se["gesture"], [None] * 4 + [0.0] * 4)

check("표정 계수 누락은 평균에서 제외", pipeline.face_summary([
    {"face": True, "fc": {"jawOpen": .1, "mouthSmileLeft": .8}},
    {"face": True, "fc": {"jawOpen": .3, "mouthSmileRight": 0}},
])["mean"], {"jawOpen": .2, "mouthSmileLeft": .8, "mouthSmileRight": 0})

# ④ 대기 시간
check("④ 실시간 30초 조각 15초", A.stt_timeout(30 * A.SR, live=True), A.LIVE_STT_TIMEOUT)
check("④ 전체 영상 120초", A.stt_timeout(600 * A.SR), A.FILE_STT_TIMEOUT)
check("④ 12초 이하 4초", (A.stt_timeout(10 * A.SR), A.stt_timeout(10 * A.SR, live=True)), (4.0, 4.0))
check("④ 기본값", (A.LIVE_STT_TIMEOUT, A.FILE_STT_TIMEOUT), (15.0, 120.0))

# ⑤~⑩ 몸·억양 지표 점검(12/3 독립 검토 뒤 재현, 구현기록 221)
import math  # noqa: E402
import numpy as np  # noqa: E402


def waving(n, vis_every=10, vis_n=2):
    """왼손목이 vis_n/vis_every만 보이고, 보일 때마다 크게 흔듦."""
    out = []
    for i in range(n):
        t, vis = i / 10, (i % vis_every) < vis_n
        f = frame(t, hands=False)
        f.update(lwVis=0.9 if vis else 0.05, lw=[0.38 + 0.15 * math.sin(t * 6), 0.45])
        out.append(f)
    return out


m, _, _, _ = motion.analyze_motion(waving(600, 10, 1), RUB, 60.0)  # 손목 보인 비율 0.05 < 0.15
check("⑤ 손 거의 안 보임: 손짓 크기도 측정 불가", (m["gesture_ratio"], m["gesture_size"]), (None, None))
m, _, _, _ = motion.analyze_motion(waving(600, 10, 4), RUB, 60.0)  # 40% 보이고 보일 때마다 손짓
check("⑥ 손짓 비율 분모 = 손목이 보인 프레임(보일 때 거의 늘 손짓)", m["gesture_ratio"] is not None and m["gesture_ratio"] > 0.6, True)

# ⑦ 얼굴 만지기 분모 = 손목이 보인 시간: 600초 중 상반신은 앞 60초, 그 안에서 3번 만짐
fs = []
for i in range(600):
    t = i / 10
    f = frame(t)
    if any(a <= t < a + 1.5 for a in (10, 30, 50)):
        f.update(lw=[0.5, 0.32])  # 손목이 코 바로 옆
    fs.append(f)
m, _, ev, _ = motion.analyze_motion(fs, RUB, 600.0)
check("⑦ 만진 횟수 3", len(ev["face_touches"]), 3)
check("⑦ 분당 = 3 ÷ 관찰 1분(예전 600초로 나눠 0.3)", round(m["face_touch_per_min"], 1), 3.0)

# ⑧ 70%를 아래(−20°)로 본 사람: 아래가 청중 방향으로 잡히지 않음
fs = [frame(i / 10) for i in range(600)]
for i, f in enumerate(fs):
    if i % 10 < 7:
        f["pitch"] = -20.0
m, _, ev, _ = motion.analyze_motion(fs, RUB, 60.0)
check("⑧ 아래쪽 보정 거부 → 시선 0.3", (round(m["gaze_front_ratio"], 2), ev["gaze_baseline"]), (0.3, None))

# ⑨ 감지 간격이 0.2초여도 흔들림 구간·값이 0.1초와 같게
def swaying(step):
    out = []
    for i in range(int(60 / step)):
        t = round(i * step, 2)
        f = frame(t)
        dx = 0.05 * math.sin(2 * math.pi * t / 3)
        f.update(ls=[0.4 + dx, 0.5], rs=[0.6 + dx, 0.5])
        out.append(f)
    return out


a, _, ea, _ = motion.analyze_motion(swaying(0.1), RUB, 60.0)
b, _, eb, _ = motion.analyze_motion(swaying(0.2), RUB, 60.0)
check("⑨ 흔들림 구간 수 같음(0.1초·0.2초)", (len(ea.get("sways", [])), len(eb.get("sways", []))), (len(ea.get("sways", [])),) * 2)
check("⑨ 흔들림 구간이 잡힘", len(eb.get("sways", [])) >= 1, True)
check("⑨ 흔들림 값 10% 안", abs(a["posture_sway"] - b["posture_sway"]) <= 0.1 * a["posture_sway"], True)

# ⑩ 억양: 프레임 5%가 두 배(옥타브 오류)로 잡혀도 반음 표준편차가 크게 안 뜀
rng = np.random.default_rng(0)
f0 = 200 * 2 ** (rng.normal(0, 2.0, 3000) / 12)
bad = f0.copy()
bad[rng.choice(3000, 150, replace=False)] *= 2
real_pt = A.pitch_track
try:
    words = [{"start": 0.5 + i * 0.5, "end": 0.9 + i * 0.5, "word": "말", "prob": 0.9} for i in range(110)]
    tone = np.zeros(A.SR * 60, dtype=np.float32)
    A.pitch_track = lambda audio, _f=f0: _f
    clean = A.analyze_audio(tone, words, RUB)[0]["pitch_std_st"]
    A.pitch_track = lambda audio, _f=bad: _f
    noisy = A.analyze_audio(tone, words, RUB)[0]["pitch_std_st"]
finally:
    A.pitch_track = real_pt
raw_std = float(np.std(12 * np.log2(bad / np.median(bad))))  # 거르기 전(예전 계산) 약 3.3반음
check("⑩ 옥타브 오류 5%: 거르기 전 3.3 → 2.5 아래(정상 2.0)", (round(clean, 1), noisy < 2.5, raw_std > 3.0), (2.0, True, True))

# 관측이 끊기면 마지막 관측 시각에서 근접 구간을 닫는다. 손 요약이 있어도 같은 규칙을 쓴다.
for summary in (None, [[0.5, 0.32, 1.8, 0.5, 0.3]]):
    near = frames(0, 3)
    for f in near:
        f["lw"] = [0.5, 0.32]
        if summary is not None:
            f["hd"] = summary
    _, _, ev, _ = motion.analyze_motion(near + frames(17, 20), RUB, 20.0)
    check("손 근접 구간은 마지막 관측 시각까지", [(a["start"], a["end"]) for a in ev["face_touches"]], [(0.0, 2.9)])
    check("손끝을 관찰한 경우만 tip", [a["kind"] for a in ev["face_touches"]], ["tip" if summary else "near"])

# 관측 사이의 공백을 쥔 손(마이크)의 시간에 더하지 않는다.
mic = frames(0, 1.5) + frames(25, 26.5)
for f in mic:
    f["hd"] = [[0.5, 0.4, 0.9, 0.5, 0.35]]
_, _, ev, _ = motion.analyze_motion(mic, RUB, 27.0)
check("각각 2초 미만의 쥔 손은 마이크 구간 아님", (ev["mic_holds"], ev["mic_session"]), ([], False))

# 카메라 영상은 이어지지만 상반신 감지가 끊기고, 다시 잡힌 뒤 위치만 바뀌어 있다.
left = frames(0, 4)
hidden = frames(4, 20)
for f in hidden:
    f["pose"] = False
right = frames(20, 24)
for f in right:
    f.update(ls=[0.6, 0.5], rs=[0.8, 0.5])
m, _, ev, _ = motion.analyze_motion(left + hidden + right, RUB, 24.0)
check("관찰 구간마다 가만히 있으면 흔들림 없음", (round(m["posture_sway"], 6), ev["sways"]), (0.0, []))

# 끊기기 전과 후에 각각 손을 가만히 둔 경우, 위치 차이가 손짓이 되지 않는다.
left = frames(0, 4)
right = frames(5.1, 9)
for group, x in ((left, 0.1), (right, 0.9)):
    for f in group:
        f["lw"] = [x, 0.55]
m, _, ev, _ = motion.analyze_motion(left + right, RUB, 9.0)
check("공백 양쪽 손목 위치 차이는 손짓 아님", (m["gesture_ratio"], m["gesture_size"], ev["gestures"]), (0.0, 0.0, []))

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
