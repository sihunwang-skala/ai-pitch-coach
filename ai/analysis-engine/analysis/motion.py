"""모션 쪽 측정: 브라우저 MediaPipe가 보낸 10Hz 타임라인에서 규칙으로 지표를 계산한다.

모델은 "점 찍기(감지)"만 하고, 이 파일의 규칙 코드가 그 점으로 시선·손짓·흔들림·얼굴 만지기·미소를 판정한다.
기준값은 모두 rubric.json의 motion_rules에 있다(이 파일에는 숫자를 직접 쓰지 않는 것이 원칙, 예외는 각 함수 설명에 적음).

프레임 형식 (web/js/vision/vision.worker.js가 만듦, 좌표는 화면 대비 0~1)
  t, face, yaw, pitch, smile, pose, nose, ls, rs (어깨), lw, rw (손목), lwVis, rwVis
  - t: 영상 시작부터 초, face/pose: 얼굴·상반신을 찾았는지(True/False)
  - yaw/pitch: 얼굴 방향 각도(°, 좌우/위아래), smile: 입꼬리 수치(0~1)
  - nose/ls/rs/lw/rw: (x, y) 좌표, lwVis/rwVis: 손목이 보이는 정도(0~1)

관련 기록: 구현기록 27(얼굴 안 보임 → 판단 보류), 구현기록 28·결정기록 11(시선 기준 방향 보정, 기준표 v0.5)
"""
import math

import numpy as np


def _dist(a, b):
    """두 점 (x, y) 사이의 거리(화면 비율 단위)."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


def gaze_front(f, r):
    """한 프레임에서 발표자가 청중(앞)을 보고 있는지 판정한다.

    입력: f = 프레임 하나, r = motion_rules (gaze_baseline에서 정한 _base가 들어 있을 수 있음)
    출력: 앞을 보면 참, 아니면 거짓. 얼굴이 없으면 거짓처럼 보이는 값(None/False) — 호출하는 쪽이
          얼굴 있는 프레임만 넘기거나 face를 따로 확인한다.
    방법: r에 _base(기준 방향)가 있으면 그 방향과의 차이로, 없으면 카메라 정면(0°) 기준으로 판정한다.
    기준값:
      - gaze_yaw_deg 20°(좌우): [처음 정한 값] 근거 기록 없음(v0.1부터)
      - gaze_pitch_deg 18°(위아래, 카메라 정면 기준일 때): [처음 정한 값] 근거 기록 없음
      - gaze_baseline_pitch_deg 15°(위아래, 기준 방향으로 보정했을 때): [실영상] 기준표 v0.5 (구현기록 28)
    """
    by, bp = r.get("_base", (0.0, 0.0))
    pitch_tol = r.get("gaze_baseline_pitch_deg", r["gaze_pitch_deg"]) if "_base" in r else r["gaze_pitch_deg"]
    return f.get("face") and abs(f["yaw"] - by) < r["gaze_yaw_deg"] and abs(f["pitch"] - bp) < pitch_tol


def gaze_baseline(face, r, warnings):
    """발표자가 주로 본 방향(얼굴 각도의 중앙값)을 '청중 방향'으로 잡는다.

    왜: 카메라가 눈높이·정면이 아니면 청중을 봐도 각도가 한쪽으로 치우친다 (실영상 테스트: 임승민 영상 pitch 중앙값 20~26°
        → 카메라 정면 기준으로는 정상 구간 시선 오탐 68개, 보정 후 0개. 결정기록 11).
    가정: 발표 대부분은 청중을 본다. 그래서 보정 폭이 gaze_baseline_max_deg를 넘으면(대본만 계속 본 경우 등)
          보정하지 않는다 — 대본만 본 사람이 통과하는 것을 막기 위해 (구현기록 28).
    입력: face = 얼굴이 잡힌 프레임 목록, r = motion_rules, warnings = 경고 문장을 덧붙일 목록(직접 바뀜)
    출력: (yaw 중앙값, pitch 중앙값) 소수 1자리, 또는 보정하지 않으면 None
    기준값:
      - gaze_baseline_max_deg 30°: [실영상] 기준표 v0.5 (구현기록 28)
      - 얼굴 프레임 50개(5초) 미만이면 보정 안 함: 근거 기록 없음(중앙값이 흔들리지 않을 최소 양으로 정한 값)
      - 10° 이상 보정하면 리포트에 경고: 근거 기록 없음
    """
    if not r.get("gaze_baseline") or len(face) < 50:
        return None
    by = float(np.median([f["yaw"] for f in face]))
    bp = float(np.median([f["pitch"] for f in face]))
    lim = r.get("gaze_baseline_max_deg", 30)
    # 아래쪽 보정은 MAX_DOWN_BASELINE_DEG까지만(구현기록 221): 절반 넘게 대본을 내려다본 사람은 중앙값이 "아래"가 되어
    # 아래가 청중 방향으로 잡혔다 — pitch 70%가 −20°면 시선 0.30이 0.70으로 나옴. 카메라가 높아 정면이 아래로 보이는 경우는 15°까지 보정
    if abs(by) > lim or abs(bp) > lim or bp < -MAX_DOWN_BASELINE_DEG:
        warnings.append(f"얼굴 방향이 카메라에서 크게 벗어나 있음(좌우 {by:.0f}°, 위아래 {bp:.0f}°): 보정하지 않고 카메라 정면 기준으로 시선을 쟀음")
        return None
    if max(abs(by), abs(bp)) >= 10:
        warnings.append(f"카메라가 눈높이·정면에서 벗어나 있어(좌우 {by:.0f}°, 위아래 {bp:.0f}°) 발표자가 주로 본 방향을 청중 방향으로 보고 시선을 쟀음")
    return round(by, 1), round(bp, 1)


SMOOTH_POINTS = ("nose", "ls", "rs", "lw", "rw")  # 시간 평활할 점(x, y)
SMOOTH_VALUES = ("yaw", "pitch")                  # 시간 평활할 값


def smooth_frames(frames, win, keys=SMOOTH_POINTS + SMOOTH_VALUES):
    """0.1초 감지값의 떨림을 줄인다: 점 좌표·얼굴 각도를 앞뒤 win장면의 가운데 맞춘 중앙값으로 바꾼 사본 목록 (구현기록 76).

    왜: 손을 가만히 둔 장면(정답 초안 "resting")에서도 손목 점이 떨려, 장면 사이 이동의 8.1%가 손짓 속도 기준(0.6 어깨너비/초)을
        넘었다. 얼굴 각도도 장면마다 보통 0.6~0.9°, 상위 1%는 5~10° 튄다. 리포트는 녹화가 끝난 뒤 계산하므로
        앞뒤를 다 보는 가운데 맞춤 필터를 써서 늦어짐(지연)이 없다(실시간 알림 쪽은 앞만 볼 수 있어 다른 방법이 필요)
    방법: 값이 있는 장면끼리만, 0.3초 넘게 끊기면 거기서 나눠(다른 구간 값이 섞이지 않게) 각 칸을 따로 중앙값.
          중앙값은 평균과 달리 한 장면만 튄 값(감지 실수)을 그대로 버린다. 원본 frames는 바꾸지 않는다
    입력: frames(0.1초 장면 목록), win(홀수 장면 수, 1 이하이면 그대로), keys(평활할 칸)
    지금 쓰는 곳: 손짓(손목 lw·rw)만. 정답 초안 대비 손짓은 좋아지고(창 7: 초안 구간 안 61 → 72%, 손 내린 구간 손짓 65 → 55,
          초안 구간 잡은 수 60 → 61), 시선은 그대로(92.6%), 얼굴 만지기는 나빠져서(맞음 74 → 65% — 0.5초가 안 되던 짧은
          접근이 평활 뒤 0.5초를 넘어 늘어남) 손짓에만 쓴다
    """
    if not win or win <= 1:
        return frames
    half = win // 2
    out = [dict(f) for f in frames]
    for key in keys:
        idx = [i for i, f in enumerate(frames) if f.get(key) is not None and (key not in SMOOTH_VALUES or f.get("face"))]
        runs, cur = [], []
        for i in idx:  # 0.3초 넘게 끊기면 다른 구간
            if cur and frames[i]["t"] - frames[cur[-1]]["t"] > 0.3:
                runs.append(cur); cur = []
            cur.append(i)
        if cur:
            runs.append(cur)
        for run in runs:
            vals = np.array([frames[i][key] for i in run], dtype=float)
            for j, i in enumerate(run):
                seg = vals[max(0, j - half):j + half + 1]
                m = np.median(seg, axis=0)
                out[i][key] = [round(float(m[0]), 4), round(float(m[1]), 4)] if key in SMOOTH_POINTS else round(float(m), 1)
    return out


def head_drops(frames, r):
    """고개를 숙였는지(아래를 봄) 상반신 점으로 판정한 프레임 집합(id)을 돌려준다.

    왜: 휴대폰·대본을 내려다볼 때 얼굴 각도(pitch)는 기준에서 9°만 내려가거나(영상 6) 얼굴 감지가 끊겨(영상 2)
        시선 이탈로 안 잡혔다. 상반신 감지는 그때도 이어지고, 고개를 숙이면 코가 어깨선 쪽으로 내려온다.
    방법: 높이 = (어깨 중심 y − 코 y) / 그 프레임 어깨너비. 영상 전체 중앙값을 평소 높이로 보고,
          그보다 head_drop_down 넘게 낮으면 아래를 본 것. 화면 좌표라 카메라 거리와 상관없다.
    가정: 발표 대부분은 고개를 들고 있다(gaze_baseline과 같은 가정).
    기준값:
      - head_drop_down 0.15(어깨너비 단위): [정답 초안] 영상 9개 Claude 초안 기준 정면 오탐 0.56%, 아래 잡음 95.1%
        (0.10이면 1.16%·96.3%, 0.20이면 0.44%·92.0%). 초안은 사람 확인 전 (구현기록 63, docs/정답초안_1117.md)
      - head_drop_max_tilt 0.3(어깨 높이 차 / 어깨너비): 몸을 옆으로 기울이면(화면 밖으로 나감) 코가 어깨 중심보다
        내려와 숙임처럼 보여서, 이보다 기울면 판정하지 않는다(→ 얼굴이 없으면 그대로 "보류"). [정답 초안] 기울기 중앙값
        아래 봄 0.045 · 화면 밖 1.12, 0.3이면 아래 98.2% 남고 화면 밖 6.4%만 남음
      - 어깨너비 0.02 미만(옆으로 돌아 어깨가 겹침)·높이 값 50개 미만이면 판정 안 함: 근거 기록 없음(설계값)
    """
    thr = r.get("head_drop_down")
    if thr is None:
        return set()
    tilt = r.get("head_drop_max_tilt", 0.3)
    h = {}
    for f in frames:
        if f.get("pose") and f.get("nose") and f.get("ls") and f.get("rs"):
            w = abs(f["ls"][0] - f["rs"][0])
            if w >= 0.02 and abs(f["ls"][1] - f["rs"][1]) / w < tilt:
                h[id(f)] = ((f["ls"][1] + f["rs"][1]) / 2 - f["nose"][1]) / w
    if len(h) < 50:
        return set()
    base = float(np.median(list(h.values())))
    return {k for k, v in h.items() if v - base < -thr}


def _observation_spans(frames):
    """시각순 프레임에서 긴 관찰 공백으로 분리된 [시작, 끝) 인덱스."""
    start = 0
    for i in range(1, len(frames)):
        if frames[i]["t"] - frames[i - 1]["t"] > FRAME_GAP_SEC:
            yield start, i
            start = i
    if frames:
        yield start, len(frames)


def _runs(fs, flag, min_sec, *, close_final=True):
    """참인 연속 구간. 관찰이 끊기면 마지막 관찰 시각에서 끝낸다."""
    out = []
    for first, stop in _observation_spans(fs):
        start = None
        for f in fs[first:stop]:
            on = flag(f)
            if on and start is None:
                start = f["t"]
            elif not on and start is not None:
                if f["t"] - start >= min_sec:
                    out.append({"start": start, "end": f["t"]})
                start = None
        end = fs[stop - 1]["t"]
        if start is not None and (close_final or stop < len(fs)) and end - start >= min_sec:
            out.append({"start": start, "end": end})
    return out


def face_touch_events(pose, r):
    """얼굴 만지기·마이크 든 손 (구현기록 180, 실험 179). 장면에 손 요약 hd가 있을 때만 — 없으면 None(예전 손목 규칙).

    왜: 손목-코 거리(face_touch_dist)만 보던 예전 규칙은 마이크를 입 앞에 든 손(녹화05 '틀림' 3곳)과
        시작 박수(녹화04 '틀림')를 만지기로 셌다(12/1 사람 채점 FACE_TOUCH 정밀도 3/7).
    방법(장면마다, 거리는 그 장면 어깨너비 sw 단위):
      - 손끝 만지기: 쥔 손이 아니고(쥔 정도 > fist_ratio) 코에 가장 가까운 손끝이 코에서 face_tip_dist 안
      - 손 모델이 놓친 손: 손목이 코에서 face_touch_dist(0.8) 안인데 그 손목 hand_wrist_match 안에 찾은 손이 없으면
        예전 손목 규칙으로 대신
      - 두 손목이 함께 얼굴 앞(two_hand_face_sw 안)이면 박수·두 손 모으기로 보고 그 장면은 만지기 아님
      - 마이크: 쥔 손(쥔 정도 ≤ fist_ratio)의 중심(손목·손끝 가운데)이 코 아래 ~ 어깨 아래 0.3sw, 코에서 좌우 0.8sw 안에
        mic_hold_sec 넘게 머묾. 합이 mic_session_sec 넘으면 '마이크를 든 발표' → 손이 늘 입 근처라 코보다 위(눈·이마)를
        만질 때만 만지기로 센다
      - 0.5초 넘게 이어져야 한 번 (예전과 같음)
    기준값은 모두 [설계값] — 12/1 채점자 1명의 2단계 답 8곳에 맞춰 고른 값이라 다른 채점자로 다시 확인할 것(구현기록 179)
    출력: (touches[{start,end,kind: tip 손끝이 닿음 | near 손목만 가까움}], mic_holds[{start,end}], mic_session bool)
    """
    if r.get("face_tip_dist") is None or not any("hd" in f for f in pose):
        return None
    vis = r["wrist_visibility"]

    def state(f):
        nose, ls, rs = f.get("nose"), f["ls"], f["rs"]
        if not nose:
            return False, False, False, False
        sw = _dist(ls, rs) or 0.01
        sh_y = (ls[1] + rs[1]) / 2
        hd = f.get("hd") or []
        mic = touch = high = tip = False   # tip = 손끝이 닿은 것을 봄(관측). 손목만 가까우면 '얼굴 근처에 머묾'
        for wx, wy, fist, tx, ty in hd:
            cx, cy = (wx + tx) / 2, (wy + ty) / 2
            if fist <= r["fist_ratio"]:
                if nose[1] < cy < sh_y + 0.3 * sw and abs(cx - nose[0]) < 0.8 * sw:
                    mic = True
            elif _dist((tx, ty), nose) / sw < r["face_tip_dist"]:
                touch = tip = True
                high = high or ty < nose[1]
        # 두 손이 함께 얼굴 앞(두 손목 다 two_hand_face_sw 안)이면 박수·두 손 모으기 — 손끝이 닿아도 만지기로 안 센다
        #   (녹화02 312초 끝 박수: 두 손목 0.74~0.98 어깨너비, 손끝은 코에 닿음 → 예전·첫 새 규칙 모두 만지기로 셌다)
        both = all(f.get(s + "Vis", 0) >= vis and f.get(s) and _dist(f[s], nose) / sw < r["two_hand_face_sw"] for s in ("lw", "rw"))
        if both:
            return mic, False, False, False
        near = [s for s in ("lw", "rw") if f.get(s + "Vis", 0) >= vis and f.get(s) and _dist(f[s], nose) / sw < r["face_touch_dist"]]
        if len(near) == 1 and not any(_dist((wx, wy), f[near[0]]) / sw < r["hand_wrist_match"] for wx, wy, *_ in hd):
            touch = True
            high = high or f[near[0]][1] < nose[1]
        return mic, touch, high, tip

    st = {id(f): state(f) for f in pose}
    mic_holds = _runs(pose, lambda f: st[id(f)][0], r["mic_hold_sec"])
    session = sum(m["end"] - m["start"] for m in mic_holds) >= r["mic_session_sec"]
    touches = _runs(pose, lambda f: st[id(f)][2 if session else 1], 0.5)
    # 관측 단계(구현기록 181, 12/1 리뷰: 관측과 해석 구분): 구간 안에 손끝이 얼굴에 닿은 장면이 있으면 kind "tip"(만짐을 봄),
    # 손 모델이 손을 못 찾아 손목만 가까웠으면 "near"(얼굴 근처에 머묾 — 닿았는지는 모름). 리포트 문구가 둘을 나눈다
    for tc in touches:
        tc["kind"] = "tip" if any(st[id(f)][3] for f in pose if tc["start"] <= f["t"] < tc["end"]) else "near"
    return touches, mic_holds, session


def slide_events(pose, r):
    """슬라이드 쪽 보기·가리키기 (구현기록 180, 실험 179). 장면에 몸 방향 tw가 있을 때만 — 없으면 None.

    왜: 슬라이드를 잠깐 보며 가리키고 청중으로 돌아오는 것은 좋은 발표 동작인데, 예전에는 몸 흔들림·시선 이탈로만 잡혔다
        (사용자 12/1 채점 의견). 무엇을 가리켜야 하는지(발표 악보)는 다음 단계 — 여기서는 '언제 봤고 언제 가리켰나'만.
    방법:
      - 가리키기(장면): 한 손목이 슬라이드 쪽 어깨 바깥으로 point_out_sw 넘게 나가고 엉덩이(hy)보다 위. 두 팔을 다 벌리면 설명 손짓이라 뺌.
        팔꿈치가 펴졌는지는 안 본다 — 녹화05 실제 가리키기가 팔꿈치 84~98°(굽힌 채)였다
      - 슬라이드 쪽: 가리키기 장면이 더 많은 쪽(촬영 1127 6편 모두 영상 화면과 일치)
      - 슬라이드 쪽 보기: 몸 방향 tw가 영상 중앙값에서 slide_turn_deg 넘게 돈 구간(1초 이상). 얼굴을 못 찾을 만큼 돌아도 몸 점으로 안다.
        slide_ref_max_sec 안이면 '참조'(보고 돌아옴), 넘으면 '오래 봄'(슬라이드 보며 말함)
      - 도는 방향의 부호: 크게 돈 장면들의 중앙 부호(한 영상 안에서 화면은 한쪽에만 있다는 가정)
    기준값은 모두 [설계값], 가리키기 정답은 아직 없다(구현기록 179 확인 안 한 것).
    출력: {"side": "left"|"right", "points": [{start,end}], "looks": [{start,end,kind}] (몸이 돌고 얼굴도 정면이 아님 — 슬라이드를 봄),
          "turns": [{start,end,kind}] (몸만 돎 — 가리키고 돌아오기 순서용)}.
          kind = "ref"(slide_ref_max_sec 안) | "long" | "partial"(짧은 몸 돌림 뒤 정면 복귀 관찰 못 함)
    """
    turn_deg = r.get("slide_turn_deg")
    if turn_deg is None or not any("tw" in f for f in pose):
        return None
    vis = r["wrist_visibility"]

    def pointing(f, side):
        if f.get("hy") is None:
            return False
        ls, rs = f["ls"], f["rs"]
        sw = _dist(ls, rs) or 0.01
        near_edge = max(ls[0], rs[0]) if side > 0 else min(ls[0], rs[0])
        far_edge = min(ls[0], rs[0]) if side > 0 else max(ls[0], rs[0])
        ws = [f[s] for s in ("lw", "rw") if f.get(s) and f.get(s + "Vis", 0) >= vis]
        out = any((w[0] - near_edge) * side > r["point_out_sw"] * sw and w[1] < f["hy"] for w in ws)
        wide = any((far_edge - w[0]) * side > r["point_out_sw"] * sw for w in ws)
        return out and not wide

    cnt = {1: sum(pointing(f, 1) for f in pose), -1: sum(pointing(f, -1) for f in pose)}
    side = 1 if cnt[1] >= cnt[-1] else -1
    tw = [f["tw"] for f in pose if f.get("tw") is not None]
    if not tw:
        return None
    base = float(np.median(tw))
    big = [x - base for x in tw if abs(x - base) >= turn_deg]
    sgn = float(np.sign(np.median(big))) if big else 1.0
    # 몸은 돌아 있어도 얼굴이 청중(정면) 쪽이면 슬라이드를 보는 것이 아니다(구현기록 183: 녹화05 181초 — 몸은 비스듬, 얼굴은 카메라).
    # 얼굴을 못 찾은 장면(슬라이드 쪽으로 크게 돌면 흔함)은 몸 방향만으로 본다
    looks = _runs(pose, lambda f: f.get("tw") is not None and (f["tw"] - base) * sgn >= turn_deg
                  and not (f.get("face") and f.get("yaw") is not None and gaze_front(f, r)), 1.0)
    # turns = 몸만 돈 구간(얼굴 방향 안 봄). "가리키고 돌아왔다"(SLIDE_REF)의 순서는 몸이 돌았다 정면으로 돌아오는 것으로 본다 —
    # 얼굴을 청중에 둔 채 몸만 돌려 가리키는 것(녹화02 264초)도 좋은 동작이라, 얼굴로 거른 looks로는 그 돌림이 잘려 칭찬을 못 했다
    turns = _runs(pose, lambda f: f.get("tw") is not None and (f["tw"] - base) * sgn >= turn_deg, 1.0)
    for lk in looks + turns:
        lk["kind"] = "ref" if lk["end"] - lk["start"] <= r["slide_ref_max_sec"] else "long"
    # 감지 끊김이나 몸 방향 누락으로 닫힌 구간은 정면으로 돌아왔다고 판단하지 않는다.
    facing_front = {f["t"] for f in pose if f.get("tw") is not None and abs(f["tw"] - base) < turn_deg}
    for turn in turns:
        if turn["kind"] == "ref" and turn["end"] not in facing_front:
            turn["kind"] = "partial"
    points = _runs(pose, lambda f: pointing(f, side), 0.5)
    return {"side": "right" if side > 0 else "left", "points": points, "looks": looks, "turns": turns}


# 최소 관측량·프레임 끊김 (12/3 지원 님, 구현기록 220) [설계값]
# 왜: 손이 안 보인 합성 입력에서 얼굴 만지기 0회·손짓 0%가 나왔고(못 본 것을 "안 함"으로), 프레임이 14초 끊긴 입력에서는
#     끊기기 전·후 프레임이 둘 다 "벗어남"이라 그 빈 14초 전체가 시선 이탈로 잡혔다.
MIN_OBS_SEC = 3.0     # 시선·미소를 낼 최소 관찰 시간(초). 프레임 수는 감지 간격으로 바꿔 쓴다(0.1초면 30장, 0.2초면 15장)
MAX_DOWN_BASELINE_DEG = 15.0  # 청중 방향 보정을 아래쪽으로 할 수 있는 최대 각도 [설계값, 구현기록 221]
MIN_HAND_SHARE = 0.15  # 손목이 보인 비율(양손 합 ÷ 2×상반신 프레임)이 이보다 낮으면 손짓·얼굴 만지기 측정 불가(예전 경고 기준과 같은 값)
FRAME_GAP_SEC = 1.0   # 이웃 프레임 사이가 이보다 길면 끊김 — 그 사이는 관찰 못 함(감지 간격 0.1초의 10배)


def frame_step(frames):
    """감지 간격(초) = 이웃 프레임 시각 차의 중앙값(1초 넘는 끊김 제외). 프레임이 적으면 0.1 (구현기록 221).
    왜: 프레임 수로 정한 기준(5초 창 50장 등)이 0.1초 간격을 가정해, 0.2초 간격이면 흔들림 구간이 아예 안 잡히고 흔들림 값은 두 배가 됐다."""
    d = [b["t"] - a["t"] for a, b in zip(frames, frames[1:]) if 0 < b["t"] - a["t"] <= FRAME_GAP_SEC]
    return float(np.median(d)) if d else 0.1


def observed_seconds(frames, keep):
    """keep(프레임)이 참인 프레임이 차지한 시간(초): 다음 프레임까지의 간격을 더하되 끊김(FRAME_GAP_SEC 초과)은 감지 간격만큼."""
    step = frame_step(frames)
    total = 0.0
    for a, b in zip(frames, frames[1:] + [None]):
        if keep(a):
            d = (b["t"] - a["t"]) if b is not None else step
            total += d if 0 < d <= FRAME_GAP_SEC else step
    return total


def frame_gaps(frames, gap=FRAME_GAP_SEC):
    """프레임이 gap초 넘게 끊긴 구간 [{start, end, reason: "frame_gap"}] (시각순 프레임 가정)."""
    return [{"start": a["t"], "end": b["t"], "reason": "frame_gap"}
            for a, b in zip(frames, frames[1:]) if b["t"] - a["t"] > gap]


def _posture_sway(pose, spans, step, sw, rules):
    """관측 구간마다 5초 창과 흔들림 이벤트를 계산한다."""
    times = np.array([f["t"] for f in pose])
    centers = np.array([(f["ls"][0] + f["rs"][0]) / 2 for f in pose])
    values, events = [], []
    threshold = rules.get("sway_segment_std")
    for first, stop in spans:
        pt, mid_x = times[first:stop], centers[first:stop]
        observed = pt[-1] - pt[0] + step
        if observed < 2.0 - 1e-6:
            continue  # 상반신을 연속으로 충분히 보지 못한 구간
        # 5초 이상 관찰한 구간에서는 1초 간격의 5초 창만 쓴다. 짧으면 그 관측 구간을 한 번 쓴다.
        starts = pt[0] + np.arange(max(0, math.floor(observed - 5.0 + 1e-6)) + 1)
        left = np.searchsorted(pt, starts - 1e-6)
        right = np.searchsorted(pt, starts + 5.0 - 1e-6)
        values.extend(float(mid_x[a:b].std()) for a, b in zip(left, right) if b > a)
        if threshold is None:
            continue
        on = []
        centers_t = np.arange(math.floor(pt[0]) + 0.5, pt[-1], 1.0)
        left = np.searchsorted(pt, centers_t - 2.5)
        right = np.searchsorted(pt, centers_t + 2.5)
        for c, a, b in zip(centers_t, left, right):
            v = float(mid_x[a:b].std() / sw) if b - a >= 3.0 / step - 1e-6 else 0.0
            on.append((c, v) if v > threshold else None)
        run = []
        for value in on + [None]:
            if value is not None:
                run.append(value)
                continue
            if len(run) >= rules.get("sway_min_sec", 6):
                begin = max(float(pt[0]), run[0][0] - 0.5)
                end = min(float(pt[-1]), run[-1][0] + 0.5)
                event = {"start": begin, "end": end, "value": round(max(v for _, v in run), 3)}
                if rules.get("sway_swing_sw") is not None:
                    xs = mid_x[(pt >= begin) & (pt <= end)]
                    k = max(1, int(round(0.25 / step)))
                    sm = [float(np.median(xs[max(0, i - k):i + k + 1])) for i in range(len(xs))]
                    mu, side, flips = float(np.mean(sm)) if sm else 0, 0, 0
                    for x in sm:
                        displacement = (x - mu) / sw
                        cur = 1 if displacement > rules["sway_swing_sw"] else -1 if displacement < -rules["sway_swing_sw"] else 0
                        if cur and cur != side:
                            flips += 1 if side else 0
                            side = cur
                    event["swings"] = (flips + 1) // 2
                events.append(event)
            run = []
    return (float(np.mean(values) / sw) if values else None), events


def wrist_visible(frame, side, threshold):
    return bool(frame.get(side)) and (frame.get(side + "Vis") or 0) >= threshold


def analyze_motion(frames, rules, duration, start=0.0):
    """영상 감지 결과(프레임 목록)로 몸·얼굴 지표, 1초 그래프, 사건 목록, 경고를 만든다.

    입력:
      frames = 0.1초마다 하나씩인 프레임 목록(형식은 파일 맨 위 설명)
      rules = rubric.json 전체(여기서는 motion_rules만 씀)
      duration = 녹화 길이(초), start = 발표 시작 시각(초, 녹화 앞 점검 대화를 뺀 뒤 — 그 앞 프레임은 세지 않음)
    출력: (지표, 그래프, 사건, 경고) 4개
      지표 m: gaze_front_ratio(청중 응시 비율 0~1), smile_ratio(미소 비율 0~1),
              posture_sway(몸 흔들림, 어깨너비 대비), gesture_ratio(손짓 중인 시간 비율 0~1),
              gesture_size(손짓 크기 평균, 어깨너비 배수), face_touch_per_min(분당 얼굴 만지기)
              — 잴 수 없으면 None(0점이 아니라 "측정 불가")
      그래프 series: gaze, smile, gesture — 1초마다 값 하나(얼굴·몸이 없던 초는 None)
      사건 events: gaze_baseline(보정한 기준 방향), gestures[{t, size}], face_touches[{start, end}], sways[{start, end, value}](몸 흔들린 구간, 기준표 0.8),
                   gaze_away[{start, end}](시선 벗어남), unobserved[{start, end}](얼굴 안 보임 = 판단 보류)
                   others_visible[{start, end}](다른 사람이 보임, people 칸이 있는 timeline만)
      경고 warnings: 리포트에 그대로 보이는 문장 목록
    기준값(rubric.json motion_rules):
      - wrist_visibility 0.5(손목이 보인다고 볼 정도): [처음 정한 값] 근거 기록 없음
      - gesture_speed 0.6(어깨너비/초, 이보다 빠르면 손짓 중): [처음 정한 값] 근거 기록 없음
      - gesture_min_gap_sec 0.6초(이만큼 쉬었다 움직이면 새 손짓 한 번): [처음 정한 값] 근거 기록 없음
      - gesture_min_raise(손목이 어깨 아래 1.2 어깨너비보다 이만큼 위일 때만 손짓): [정답 초안] 구현기록 64. 1.2는 근거 기록 없음(설계값, 앉은 자세의 명치~배꼽 높이)
      - face_touch_dist 0.8(손목-코 거리, 어깨너비 배수): [정답 초안] 구현기록 65 — 0.35(처음 정한 값)는 만짐을 거의 못 잡음.
        기준별 초안(확신 높음·중간 20개) 잡음 / 엔진 것 중 맞음: 0.35 5%·25%, 0.6 65%·80%, 0.7 85%·77%, 0.8 90%·74%, 0.9 95%·62%
      - gesture_skip_face_touch_sec 0.5초(얼굴 만지기 구간 앞뒤로 이만큼까지 손짓으로 안 셈): 근거 기록 없음(설계값), 효과는 구현기록 65
      - smile_threshold 0.3(입꼬리 수치): [처음 정한 값] 근거 기록 없음
      - sway_segment_std 0.08(5초 창 어깨 중심 x 표준편차 ÷ 어깨너비): [정답 초안] 구현기록 66
      - sway_min_sec 6초(이만큼 이어져야 흔들림): [정답 초안] 3·5초면 슬라이드를 가리키려 몸을 한 번 돌린 것(영상 7)과
        몸을 기울여 화면 밖으로 나간 순간(영상 2·6, 이미 "판단 보류"로 알림)까지 걸림. 6초면 계속 흔든 영상 9 110~170초만 (구현기록 66)
      - 코드 속 숫자: 얼굴이 50% 미만이면 경고, 상반신 프레임 20개 미만이면 자세·손짓 측정 불가,
        흔들림 5초 창(50프레임)·1초 간격, 손목 속도 0.5초(5프레임) 평균, 손짓 크기는 시작 뒤 1.5초,
        얼굴 만지기는 0.5초 이상, 손목이 보인 비율 15% 미만이면 경고, 시선 벗어남·보류 구간은 1초 이상
        — 모두 근거 기록 없음(설계값). 감지 간격(0.1초)을 바꾸면 프레임 수 기준이 같이 바뀐다(결정기록 9).
    관련 기록: 구현기록 27, 28 / 결정기록 9, 11
    """
    r = rules["motion_rules"]
    m, series, events = {}, {}, {}
    # start = 발표 시작 시각(pretalk). 그 앞 프레임(점검하며 화면을 본 시간)은 지표·사건에서 뺀다. 그래프 길이·시각은 원래 좌표 그대로
    # (#236 재리뷰 7 P2, 구현기록 215)
    start = max(0.0, float(start or 0.0))
    if start > 0:
        frames = [f for f in frames if f["t"] >= start - 1e-6]
    # ── 0) 감지 결과가 아예 없으면(카메라 없이 음성만) 모든 지표를 "측정 불가"로
    if not frames:
        return {k: None for k in ("gaze_front_ratio", "gesture_ratio", "gesture_size",
                                  "face_touch_per_min", "posture_sway", "smile_ratio")}, {}, {}, ["모션 데이터 없음"]
    warnings = []

    # ── 1) 얼굴: 시선(청중 응시 비율)과 미소 비율. 얼굴이 잡힌 프레임만 센다
    face = [f for f in frames if f.get("face")]
    if len(face) < 0.5 * len(frames):
        warnings.append(f"얼굴이 보인 시간이 {len(face) / len(frames):.0%}뿐이라 시선·표정 지표 신뢰도가 낮음")
    base = gaze_baseline(face, r, warnings)  # 카메라 높이 보정용 '청중 방향'
    if base is not None:
        r = {**r, "_base": base}  # 원본 기준표는 건드리지 않고 사본에 기준 방향을 넣는다
    events["gaze_baseline"] = {"yaw": base[0], "pitch": base[1]} if base else None
    # 고개 숙임은 얼굴 각도와 따로 상반신으로 판정한다. 얼굴이 안 잡혀도 숙인 것이 보이면 "관찰함 + 앞을 안 봄"
    down = head_drops(frames, r)
    seen = lambda f: bool(f.get("face")) or id(f) in down  # noqa: E731 — 시선을 판정할 수 있는 프레임
    front = lambda f: bool(gaze_front(f, r)) and id(f) not in down  # noqa: E731
    looked = [f for f in frames if seen(f)]
    # 최소 관측량(구현기록 220): 3초도 못 본 것으로 비율을 내지 않는다
    step = frame_step(frames)
    min_obs = MIN_OBS_SEC / step  # 감지 간격에 맞춘 최소 프레임 수(구현기록 221)
    m["gaze_front_ratio"] = (sum(front(f) for f in looked) / len(looked)) if len(looked) >= min_obs else None
    smiles = [f["smile"] for f in face if f.get("smile") is not None]
    m["smile_ratio"] = sum(v > r["smile_threshold"] for v in smiles) / len(smiles) if len(smiles) >= min_obs else None

    # ── 2) 상반신: 어깨 둘 다 잡힌 프레임만. 모든 거리는 어깨너비(sw)로 나눠서 카메라 거리와 상관없게 한다
    pose = [f for f in frames if f.get("pose") and f.get("ls") and f.get("rs")]
    gestures, touches = [], []
    active = [False] * len(pose)  # 상반신 프레임이 적어 손짓을 못 재도 그래프용 길이는 맞춘다
    if len(pose) >= 20:
        sw = np.median([_dist(f["ls"], f["rs"]) for f in pose]) or 0.2
        # 손이 보였나(구현기록 220): 손목이 보인 비율이 낮으면 얼굴 만지기·손짓은 "0"이 아니라 측정 불가. 예전엔 경고만 하고 0회·0%를 냈다
        wrist_seen = sum(wrist_visible(f, sd, r["wrist_visibility"]) for f in pose for sd in ("lw", "rw"))
        hands_seen = wrist_seen >= MIN_HAND_SHARE * 2 * len(pose)
        # 몸이 안 보였거나 프레임이 끊긴 구간 양쪽의 위치를 한 창에 섞지 않는다.
        pose_spans = list(_observation_spans(pose))
        m["posture_sway"], sway_runs = _posture_sway(pose, pose_spans, step, sw, r)
        if r.get("sway_segment_std") is not None:
            events["sways"] = sway_runs

        # ── 2-2) 얼굴 만지기: 손목이 코 가까이(face_touch_dist) 0.5초 이상 머문 구간
        # 손짓보다 먼저 센다 — 얼굴을 만지는 동안의 손 움직임을 손짓에서 빼려고(아래 2-3, 구현기록 65)
        # face_touch_dist 0.35 → 0.8(기준표 0.8, 구현기록 65): 얼굴에 닿는 건 손가락이고 손목은 그 아래라,
        #   정답 초안의 얼굴 만지기 장면에서 손목-코 거리 중앙값이 0.64(10~90%: 0.42~1.11)였다. 0.35로는 만짐 장면의 3.6%만 잡혔다
        # 손 요약(hd)이 있으면 손끝·마이크로 판정(구현기록 180, face_touch_events), 없으면 아래 예전 손목 규칙
        ft = face_touch_events(pose, r)
        if ft is not None:
            touches, mic_holds, mic_session = ft
            events["mic_holds"] = mic_holds
            events["mic_session"] = mic_session
            if mic_session:
                warnings.append(f"마이크를 든 발표로 보여(쥔 손이 입 아래에 {sum(x['end'] - x['start'] for x in mic_holds):.0f}초) "
                                "입 근처 손은 얼굴 만지기로 세지 않았음")
        else:
            def near_face(f):
                return f.get("nose") and any(f.get(s + "Vis", 0) >= r["wrist_visibility"] and f.get(s)
                                             and _dist(f[s], f["nose"]) / sw < r["face_touch_dist"] for s in ("lw", "rw"))

            # 옛 손목 규칙에서는 영상 끝까지 계속된 상태는 세지 않는다.
            touches = [dict(touch, kind="near") for touch in _runs(pose, near_face, 0.5, close_final=False)]
        # 분모 = 손목이 보인 상반신 시간(구현기록 221). 예전엔 영상 전체 길이라 상반신이 60초만 보인 600초 영상의 3회가 0.3회/분(4.2점)
        hand_vis = lambda f: any(wrist_visible(f, sd, r["wrist_visibility"]) for sd in ("lw", "rw"))  # noqa: E731
        hand_sec = observed_seconds(pose, hand_vis)
        m["face_touch_per_min"] = len(touches) / (max(hand_sec, 1.0) / 60) if hands_seen else None
        sl = slide_events(pose, r)
        if sl is not None:
            events["slide"] = sl

        # 얼굴을 만지는 동안(앞뒤 gesture_skip_face_touch_sec초 포함)인가 — 이때의 손 움직임은 손짓이 아니다.
        # 없으면(옛 기준표) 빼지 않는다 = 옛 결과 그대로
        skip_pad = r.get("gesture_skip_face_touch_sec")

        def touching(f):
            return skip_pad is not None and any(tc["start"] - skip_pad <= f["t"] <= tc["end"] + skip_pad for tc in touches)

        # ── 2-3) 손짓 중인 시간: 손목 속도(어깨너비/초)를 0.5초 평균 내서, 기준을 넘는 프레임을 '손짓 중'으로 본다
        # 손 높이 문턱(gesture_min_raise, 구현기록 64): 손목이 "손짓하는 높이"에 있을 때의 움직임만 속도로 센다.
        #   왜: 정답 초안(영상 9개)에서 손을 무릎에 둔 영상 1·5가 손짓 10·8회, 몸을 크게 흔든·팔짱 낀 영상 9가 손짓 26회로 셌다.
        #       무릎·책상 위 손도 몸이 흔들리면 손목 점이 움직여 속도 기준(0.6)을 넘는다(실영상테스트 7절 "손 숨기기 ❌"와 같은 원인).
        #   높이 = (어깨 중심 y + 1.2 × 어깨너비 − 손목 y) / 어깨너비. 화면 y는 아래로 커지므로 양수 = 어깨 아래 1.2 어깨너비(대략 명치~배꼽)보다 위.
        #   초안 기준 중앙값: 손짓 중 0.70, 손짓 아님 0.00. 로봇 인식의 "작업 공간(관심 영역) 거르기"와 같은 방법(결정기록 26)
        vis_thr = r["wrist_visibility"]
        # 시간 평활(구현기록 76): 손목 위치만 앞뒤 smooth_window장면의 중앙값으로(손을 가만히 둔 장면의 떨림이 속도로 잡히지 않게).
        # 얼굴 만지기(위 2-2)·흔들림(2-1)은 원래 점을 그대로 쓴다. smooth_window가 없으면(옛 기준표) 원래 점 = 예전과 같음
        pose_g = smooth_frames(pose, r.get("smooth_window"), keys=("lw", "rw"))
        min_raise = r.get("gesture_min_raise")  # 없으면(옛 기준표) 높이를 보지 않는다 = 기준표 0.6과 같은 결과
        active = [False] * len(pose)

        def raised(f, side):
            """이 프레임에서 손목이 손짓 높이에 있나 (min_raise가 없으면 항상 참)."""
            if min_raise is None:
                return True
            return ((f["ls"][1] + f["rs"][1]) / 2 + 1.2 * sw - f[side][1]) / sw > min_raise

        for first, stop in pose_spans:
            # 속도, 평활 창, 손짓 시작 상태를 관측 구간마다 다시 시작한다.
            observed = pose_g[first:stop]
            for side in ("lw", "rw"):
                speeds = [0.0] * len(observed)
                for i, (prev, f) in enumerate(zip(observed, observed[1:]), start=1):
                    ok = wrist_visible(f, side, vis_thr) and wrist_visible(prev, side, vis_thr)
                    if ok and f["t"] > prev["t"] and raised(f, side):
                        speeds[i] = _dist(f[side], prev[side]) / sw / (f["t"] - prev["t"])
                for i, f in enumerate(observed):
                    if wrist_visible(f, side, vis_thr) and np.mean(speeds[max(0, i - 2):i + 3]) > r["gesture_speed"] and not touching(f):
                        active[first + i] = True
            # 손짓 크기는 같은 관측 구간 안에서 시작 뒤 1.5초까지 움직인 거리다.
            last_on = float("-inf")
            for i, f in enumerate(observed, start=first):
                if not active[i]:
                    continue
                if (i == first or not active[i - 1]) and f["t"] - last_on >= r["gesture_min_gap_sec"]:
                    size = 0.0
                    for j in range(i - first, len(observed)):
                        g = observed[j]
                        if g["t"] > f["t"] + 1.5:
                            break
                        for side in ("lw", "rw"):
                            if wrist_visible(g, side, vis_thr) and wrist_visible(f, side, vis_thr):
                                size = max(size, _dist(g[side], f[side]) / sw)
                    gestures.append({"t": f["t"], "size": round(size, 2)})
                last_on = f["t"]
        # 분모는 손목이 하나라도 보인 상반신 프레임이다.
        shown = [i for i, f in enumerate(pose) if hand_vis(f)]
        m["gesture_ratio"] = (sum(active[i] for i in shown) / len(shown)) if hands_seen and shown else None
        # 손짓이 하나도 없을 때: 손이 화면에 보였으면 "손짓 안 함" = 크기 0, 손이 거의 안 보였으면 측정 불가(None).
        # 왜(구현기록 64): 예전엔 손짓이 없으면 늘 None이라 그 부분이 점수에서 빠졌다. 손 높이 문턱으로 무릎 위 손의 가짜 손짓이
        #   사라지자(영상 1·5) 크기가 None이 되어 손을 전혀 안 쓴 발표의 톤앤매너가 3.8 → 4.1로 오히려 올랐다
        #   옛 기준표(gesture_min_raise 없음)로 다시 채점할 때는 옛 결과와 같게 None을 유지한다
        m["gesture_size"] = None if not hands_seen else (float(np.mean([g["size"] for g in gestures])) if gestures
                             else (0.0 if hands_seen and min_raise is not None else None))
        if not hands_seen:
            warnings.append("손이 화면에 거의 안 보임: 손짓·얼굴 만지기는 측정 불가로 둠")

    else:
        warnings.append("상반신이 거의 감지되지 않아 자세·제스처 지표를 계산하지 못함")
        for k in ("posture_sway", "gesture_ratio", "gesture_size", "face_touch_per_min"):
            m[k] = None

    # ── 3) 1초 간격 그래프용: 1초 칸마다 프레임을 모아 시선 비율·미소 평균·손짓 비율
    n = int(math.ceil(duration))
    buckets = [[] for _ in range(n)]
    for f in frames:
        i = int(f["t"])
        if 0 <= i < n:
            buckets[i].append(f)
    series["gaze"] = [round(sum(front(f) for f in b if seen(f)) / max(sum(1 for f in b if seen(f)), 1), 2)
                      if any(seen(f) for f in b) else None for b in buckets]
    smile_buckets = ([f["smile"] for f in bucket if f.get("face") and f.get("smile") is not None] for bucket in buckets)
    series["smile"] = [round(float(np.mean(values)), 2) if values else None for values in smile_buckets]
    act = [[] for _ in range(n)]
    for i, f in enumerate(pose):
        if m["gesture_ratio"] is not None and 0 <= int(f["t"]) < n and hand_vis(f):
            act[int(f["t"])].append(active[i])
    series["gesture"] = [round(sum(a) / len(a), 2) if a else None for a in act]

    # ── 4) 시선이 벗어난 구간 (1초 이상 연속). 얼굴이 안 잡힌 프레임은 "벗어남"이 아니라 "관찰 못 함"이다:
    # 얼굴이 없으면 그 구간을 끊고, 따로 unobserved 구간으로 모은다 (구현기록 27, 녹화 가이드 C-6)
    away = _runs(frames, lambda f: seen(f) and not front(f), 1)
    # 벗어난 방향: 구간의 절반 이상이 고개 숙임이면 아래쪽(구현기록 63 — 숙이면 yaw가 크게 흔들려 "옆쪽"으로 잘못 갔음).
    # 아니면 기준 방향과의 차이(중앙값)가 위아래·좌우 중 큰 쪽. pitch가 기준보다 작으면 아래쪽
    # (영상 9 대본 보는 구간에서 pitch −20~−27°·코가 화면 아래로 내려감을 확인, 구현기록 35). 좌우 부호는 확인 못 해 "옆쪽"만
    by, bp = r.get("_base", (0.0, 0.0))
    for a in away:
        span = [f for f in frames if a["start"] <= f["t"] < a["end"]]
        seg = [f for f in span if f.get("face")]
        if span and sum(id(f) in down for f in span) >= 0.5 * len(span):
            a["dir"] = "down"
        elif seg:
            dp = float(np.median([f["pitch"] for f in seg])) - bp
            dy = float(np.median([f["yaw"] for f in seg])) - by
            a["dir"] = ("down" if dp < 0 else "up") if abs(dp) >= abs(dy) else "side"
    gaps = frame_gaps(frames)
    # 프레임이 끊긴 구간도 관찰 못 함(판단 보류) — 구간 지적은 "얼굴 안 보임"처럼 보류로 나간다(구현기록 220)
    unobserved = sorted(_runs(frames, lambda f: not seen(f), 1) + gaps, key=lambda u: u["start"])
    if gaps:
        warnings.append(f"영상 감지가 끊긴 구간 {len(gaps)}곳(합계 {sum(g['end'] - g['start'] for g in gaps):.0f}초)은 측정 불가로 둠")
    lost = sum(u["end"] - u["start"] for u in unobserved)
    if unobserved and len(face) >= 0.5 * len(frames):  # 얼굴이 절반도 안 보였으면 위 1)에서 이미 경고함
        warnings.append(f"얼굴이 안 보인 구간 {len(unobserved)}곳(합계 {lost:.0f}초)은 시선·표정 판단에서 뺐음 (보류)")
    events.update({"gestures": gestures, "face_touches": touches, "gaze_away": away, "unobserved": unobserved})
    # 다른 사람이 보인 구간(구현기록 77): 브라우저가 몸을 여럿 찾고 발표자만 고른 장면(people ≥ 2)이 1초 이상 이어진 곳.
    # 지표는 이미 발표자 것만이라 점수는 그대로, 리포트에 알리기만 한다. people 칸이 없는 예전 timeline은 칸을 만들지 않는다
    if any("people" in f for f in frames):
        others = _runs(frames, lambda f: (f.get("people") or 0) >= 2, 1)
        events["others_visible"] = others
        if others:
            warnings.append(f"다른 사람이 화면에 보인 구간 {len(others)}곳(합계 {sum(o['end'] - o['start'] for o in others):.0f}초): 발표자만 골라 쟀음")
    return m, series, events, warnings
