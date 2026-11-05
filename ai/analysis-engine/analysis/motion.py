"""모션 쪽 측정: 브라우저 MediaPipe가 보낸 10Hz 타임라인에서 규칙으로 지표를 계산한다.

프레임 형식 (web/js/detect.js와 같음, 좌표는 화면 대비 0~1)
  t, face, yaw, pitch, smile, pose, nose, ls, rs (어깨), lw, rw (손목), lwVis, rwVis
"""
import math

import numpy as np


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def gaze_front(f, r):
    """r에 _base(기준 방향)가 있으면 그 차이로, 없으면 카메라 정면(0°) 기준으로 판정한다."""
    by, bp = r.get("_base", (0.0, 0.0))
    pitch_tol = r.get("gaze_baseline_pitch_deg", r["gaze_pitch_deg"]) if "_base" in r else r["gaze_pitch_deg"]
    return f.get("face") and abs(f["yaw"] - by) < r["gaze_yaw_deg"] and abs(f["pitch"] - bp) < pitch_tol


def gaze_baseline(face, r, warnings):
    """카메라가 눈높이·정면이 아니면 청중을 봐도 각도가 한쪽으로 치우친다 (실영상 테스트: pitch 중앙값 20~26°).
    발표자 얼굴 방향의 중앙값을 '청중 방향'으로 본다. 발표 대부분은 청중을 본다는 가정이라,
    보정 폭이 gaze_baseline_max_deg를 넘으면(대본만 계속 본 경우 등) 보정하지 않는다 (구현기록 28)."""
    if not r.get("gaze_baseline") or len(face) < 50:
        return None
    by = float(np.median([f["yaw"] for f in face]))
    bp = float(np.median([f["pitch"] for f in face]))
    lim = r.get("gaze_baseline_max_deg", 30)
    if abs(by) > lim or abs(bp) > lim:
        warnings.append(f"얼굴 방향이 카메라에서 크게 벗어나 있음(좌우 {by:.0f}°, 위아래 {bp:.0f}°): 보정하지 않고 카메라 정면 기준으로 시선을 쟀음")
        return None
    if max(abs(by), abs(bp)) >= 10:
        warnings.append(f"카메라가 눈높이·정면에서 벗어나 있어(좌우 {by:.0f}°, 위아래 {bp:.0f}°) 발표자가 주로 본 방향을 청중 방향으로 보고 시선을 쟀음")
    return round(by, 1), round(bp, 1)


def analyze_motion(frames, rules, duration):
    r = rules["motion_rules"]
    m, series, events = {}, {}, {}
    if not frames:
        return {k: None for k in ("gaze_front_ratio", "gesture_ratio", "gesture_size",
                                  "face_touch_per_min", "posture_sway", "smile_ratio")}, {}, {}, ["모션 데이터 없음"]
    warnings = []
    minutes = max(duration, 1) / 60

    face = [f for f in frames if f.get("face")]
    if len(face) < 0.5 * len(frames):
        warnings.append(f"얼굴이 보인 시간이 {len(face) / len(frames):.0%}뿐이라 시선·표정 지표 신뢰도가 낮음")
    base = gaze_baseline(face, r, warnings)
    if base is not None:
        r = {**r, "_base": base}
    events["gaze_baseline"] = {"yaw": base[0], "pitch": base[1]} if base else None
    m["gaze_front_ratio"] = (sum(bool(gaze_front(f, r)) for f in face) / len(face)) if face else None
    m["smile_ratio"] = (sum(f["smile"] > r["smile_threshold"] for f in face) / len(face)) if face else None

    pose = [f for f in frames if f.get("pose") and f.get("ls") and f.get("rs")]
    gestures, touches = [], []
    active = [False] * len(pose)  # 상반신 프레임이 적어 손짓을 못 재도 그래프용 길이는 맞춘다
    if len(pose) >= 20:
        sw = np.median([_dist(f["ls"], f["rs"]) for f in pose]) or 0.2
        mid_x = np.array([(f["ls"][0] + f["rs"][0]) / 2 for f in pose])
        # 5초(50프레임) 창별 흔들림의 평균: 천천히 자리 옮기는 것보다 좌우로 흔드는 것을 잡는다
        sways = [np.std(mid_x[i:i + 50]) for i in range(0, max(len(mid_x) - 50, 1), 10)]
        m["posture_sway"] = float(np.mean(sways) / sw)

        # 손목 속도(어깨너비/초)를 0.5초 평균 내서, 기준을 넘는 프레임을 '손짓 중'으로 본다
        vis_thr = r["wrist_visibility"]
        active = [False] * len(pose)
        visible = 0
        for side in ("lw", "rw"):
            speeds = [0.0] * len(pose)
            for i in range(1, len(pose)):
                f, prev = pose[i], pose[i - 1]
                ok = f.get(side + "Vis", 0) >= vis_thr and prev.get(side + "Vis", 0) >= vis_thr
                visible += f.get(side + "Vis", 0) >= vis_thr
                if ok and f["t"] > prev["t"]:
                    speeds[i] = _dist(f[side], prev[side]) / sw / (f["t"] - prev["t"])
            for i in range(len(pose)):
                if np.mean(speeds[max(0, i - 2):i + 3]) > r["gesture_speed"]:
                    active[i] = True
        m["gesture_ratio"] = sum(active) / len(pose)
        # 쉬었다가(0.5초+) 다시 움직이기 시작한 시점을 손짓 한 번으로 센다
        last_on = -9
        for i, f in enumerate(pose):
            if active[i] and (i == 0 or not active[i - 1]):
                if f["t"] - last_on >= r["gesture_min_gap_sec"]:
                    # 크기: 이후 1.5초 동안 손목이 시작점에서 가장 멀리 간 거리 (두 시점 모두 보이는 손만)
                    seg = [g for g in pose if f["t"] <= g["t"] <= f["t"] + 1.5]
                    size = max((_dist(g[sd], f[sd]) for g in seg for sd in ("lw", "rw")
                                if g.get(sd + "Vis", 0) >= vis_thr and f.get(sd + "Vis", 0) >= vis_thr),
                               default=0) / sw
                    gestures.append({"t": f["t"], "size": round(size, 2)})
            if active[i]:
                last_on = f["t"]
        m["gesture_size"] = float(np.mean([g["size"] for g in gestures])) if gestures else None
        if visible < 0.15 * 2 * len(pose):
            warnings.append("손이 화면에 거의 안 보임: 제스처는 '손이 안 보임'으로 해석")

        start = None
        for f in pose:
            near = any(f.get(s + "Vis", 0) >= r["wrist_visibility"] and f.get("nose")
                       and _dist(f[s], f["nose"]) / sw < r["face_touch_dist"] for s in ("lw", "rw"))
            if near and start is None:
                start = f["t"]
            elif not near and start is not None:
                if f["t"] - start >= 0.5:
                    touches.append({"start": start, "end": f["t"]})
                start = None
        m["face_touch_per_min"] = len(touches) / minutes
    else:
        warnings.append("상반신이 거의 감지되지 않아 자세·제스처 지표를 계산하지 못함")
        for k in ("posture_sway", "gesture_ratio", "gesture_size", "face_touch_per_min"):
            m[k] = None

    # 1초 간격 그래프용
    n = int(math.ceil(duration))
    buckets = [[] for _ in range(n)]
    for f in frames:
        i = int(f["t"])
        if 0 <= i < n:
            buckets[i].append(f)
    series["gaze"] = [round(sum(bool(gaze_front(f, r)) for f in b if f.get("face")) / max(sum(1 for f in b if f.get("face")), 1), 2)
                      if any(f.get("face") for f in b) else None for b in buckets]
    series["smile"] = [round(float(np.mean([f["smile"] for f in b if f.get("face")])), 2)
                       if any(f.get("face") for f in b) else None for b in buckets]
    act = [[] for _ in range(n)]
    for i, f in enumerate(pose):
        if 0 <= int(f["t"]) < n:
            act[int(f["t"])].append(active[i])
    series["gesture"] = [round(sum(a) / len(a), 2) if a else None for a in act]

    # 시선이 벗어난 구간 (1초 이상 연속). 얼굴이 안 잡힌 프레임은 "벗어남"이 아니라 "관찰 못 함"이다:
    # 얼굴이 없으면 그 구간을 끊고, 따로 unobserved 구간으로 모은다 (구현기록 27, 녹화 가이드 C-6)
    def runs(pred):
        out, s0 = [], None
        for f in frames:
            on = pred(f)
            if on and s0 is None:
                s0 = f["t"]
            elif not on and s0 is not None:
                if f["t"] - s0 >= 1:
                    out.append({"start": s0, "end": f["t"]})
                s0 = None
        if s0 is not None and frames[-1]["t"] - s0 >= 1:
            out.append({"start": s0, "end": frames[-1]["t"]})
        return out

    away = runs(lambda f: bool(f.get("face")) and not gaze_front(f, r))
    unobserved = runs(lambda f: not f.get("face"))
    lost = sum(u["end"] - u["start"] for u in unobserved)
    if unobserved and len(face) >= 0.5 * len(frames):
        warnings.append(f"얼굴이 안 보인 구간 {len(unobserved)}곳(합계 {lost:.0f}초)은 시선·표정 판단에서 뺐음 (보류)")
    events.update({"gestures": gestures, "face_touches": touches, "gaze_away": away, "unobserved": unobserved})
    return m, series, events, warnings
