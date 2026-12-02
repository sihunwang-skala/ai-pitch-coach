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

from analysis import audio as A, motion  # noqa: E402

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

# ④ 대기 시간
check("④ 실시간 30초 조각 15초", A.stt_timeout(30 * A.SR, live=True), A.LIVE_STT_TIMEOUT)
check("④ 전체 영상 120초", A.stt_timeout(600 * A.SR), A.FILE_STT_TIMEOUT)
check("④ 12초 이하 4초", (A.stt_timeout(10 * A.SR), A.stt_timeout(10 * A.SR, live=True)), (4.0, 4.0))
check("④ 기본값", (A.LIVE_STT_TIMEOUT, A.FILE_STT_TIMEOUT), (15.0, 120.0))

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
