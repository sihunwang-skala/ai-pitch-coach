"""청중에게 어떻게 보일 수 있나(인상) — 30초 구간마다 행동 신호를 묶어 인상과 근거 숫자를 낸다 (구현기록 78, 진행기록 184)

원칙(진행기록 184, 결정기록 26 묶음 ③)
  - 속마음(불안하다·긴장했다)은 추정하지 않는다. "~해 보일 수 있어요"처럼 청중이 받을 수 있는 인상만, 근거 행동과 함께
    (얼굴 움직임으로 감정을 맞히는 것은 근거가 약함 — Barrett 외 2019, 참고문헌 12절)
  - 행동 → 인상을 이어 준 연구가 있는 것만 쓴다. 근거가 엇갈리는 것은 weak로 표시
  - 점수에 넣지 않는다(인상의 재료인 시선·군말·멈춤·미소·높낮이·얼굴 만지기는 이미 항목 점수에 있음 — 두 번 깎지 않게, 진행기록 264)
  - 새 모델 없이 리포트에 이미 있는 사건(events)·1초 그래프(series)만 쓴다
한계: 사람 평가(30초 조각마다 1~5)와 비교하기 전이라 기준값은 모두 설계값이다. 문헌은 시선·군말·멈춤이 인상을 바꾼다는 방향을
  주고, 여기의 숫자(50%, 3번 …)는 rubric의 감점 구간에서 가져왔다. 촬영 날 사람 평가로 맞춘다(촬영시험 계획, 진행기록 262)
"""
import numpy as np

WIN = 30.0  # 인상은 몇 초에 걸쳐 생긴다 — 0.1초 값은 흔들려서 30초 단위로 본다(진행기록 184는 5~10초를 제안했으나 군말·멈춤 횟수가 너무 적게 잡혀 30초, 설계값)
RULES = {
    "unsure_gaze": 0.5,       # 시선이 청중을 향한 비율이 이보다 낮으면(rubric 시선 x1 0.5, Neal & Brodsky 2008)
    "unsure_fillers": 3,      # 30초에 군말 이만큼 이상 = 분당 6번(rubric 군말 x5 2 ~ x1 12 사이, Laske 2024)
    "unsure_pauses": 2,       # 30초에 문장 중간 긴 멈춤 이만큼 이상(Hosman & Wright 1987: 머뭇거림 → 신뢰·능력 인상 낮아짐)
    "unsure_min_cues": 1,     # 위 셋 중 이만큼 있으면 "자신 없어 보일 수 있음". 처음엔 2(겹쳐야)였으나 9개 영상에서 한 번도 안 나와(휴대폰을 오래 본
                              # 구간도) 1로: 녹화 가이드 A 0번 / B(목소리 문제) 5번 / C(몸짓 문제) 2번 — 넣은 문제와 맞음 (구현기록 78)
    "flat_pitch": 0.7,        # 높낮이 폭이 본인 30초 구간 중앙값의 이 배 미만이면서
    "flat_gestures": 0,       # 손짓이 이만큼 이하면 "단조로워 보일 수 있음"(Hincks 2005 생동감; 높낮이만으로는 못 가림 — 구현기록 69)
    "tense_touches": 2,       # 얼굴 만지기 이만큼 이상, 또는
    "tense_sway_sec": 10,     # 몸 흔들린 시간이 이만큼 이상이면 "긴장해 보일 수 있음"(weak: Harrigan 1986, 근거 엇갈림)
    "trust_gaze": 0.85,       # 시선 이 비율 이상 + 군말·멈춤 없음 → "믿음직해 보여요"(rubric 시선 x5 0.85, Neal & Brodsky 2008)
    "warm_smile": 0.3,        # 미소 수치가 smile_threshold를 넘은 초가 이 비율 이상 + 시선 0.7 이상 → "따뜻해 보여요"(Wang 외 2017)
    "warm_gaze": 0.7,
    "min_observed": 0.5,      # 얼굴(시선·미소)·손(단조로움의 손짓)이 이 비율 이상 보인 구간만 본다(안 보이면 판단 보류, 손은 구현기록 93)
}
BASIS = {
    "unsure": "Neal & Brodsky 2008(시선), Laske 2024(군말), Hosman & Wright 1987(머뭇거림)",
    "flat": "Hincks 2005(높낮이 변화 = 생동감)",
    "tense": "Harrigan 1986(얼굴 만지기) — 근거가 엇갈려 약하게",
    "trust": "Neal & Brodsky 2008(시선)",
    "warm": "Wang 외 2017(미소)",
}
LABEL = {"unsure": "자신 없어 보일 수 있어요", "flat": "단조로워 보일 수 있어요", "tense": "긴장해 보일 수 있어요",
         "trust": "믿음직해 보여요", "warm": "따뜻해 보여요"}


def _in(xs, a, b, key="t"):
    return [x for x in xs if a <= x.get(key, x.get("start", -1)) < b]


def _overlap(a, b, x):
    return max(0.0, min(b, x["end"]) - max(a, x["start"]))


def make(report, smile_threshold=0.3):
    """리포트(events·series·duration)로 30초 구간 인상을 만든다.

    출력: {windows: [{start, end, impressions: [{key, label, kind(caution|good), weak, cues: [{name, value, text}], basis}]}],
           summary: [{key, label, kind, count, share}], rules, win}. 판단할 재료가 없으면 windows가 빈 목록
    """
    ev, se, dur = report.get("events") or {}, report.get("series") or {}, float(report.get("duration") or 0)
    gaze, smile, pitch = se.get("gaze") or [], se.get("smile") or [], se.get("pitch") or []
    # 손짓 그래프(1초 칸마다 손짓 비율, 상반신(양 어깨)이 안 잡힌 칸은 None — motion.py 3)). 동작 감지(timeline)가 없으면 이 줄 자체가 없다 (구현기록 93)
    hands_series = se.get("gesture") or []
    fillers, hes = ev.get("fillers") or [], ev.get("hesitations") or []
    touches, sways, gestures = ev.get("face_touches") or [], ev.get("sways") or [], ev.get("gestures") or []

    # 높낮이 폭: 1초 높이(Hz)를 반음으로 바꿔 30초 구간 표준편차, 본인 구간 중앙값과 비교(남녀 높이 차 없음)
    p = np.array([x if x else np.nan for x in pitch], dtype=float)
    med = np.nanmedian(p) if np.isfinite(p).any() else np.nan
    st = 12 * np.log2(p / med) if np.isfinite(med) else p
    def spread(a, b):
        w = st[int(a):int(b)]
        w = w[np.isfinite(w)]
        return float(np.std(w)) if len(w) >= 10 else None
    spreads = [s for s in (spread(a, min(a + WIN, dur)) for a in np.arange(0, dur, WIN)) if s is not None]
    own = float(np.median(spreads)) if spreads else None

    windows = []
    for a in np.arange(0, dur, WIN):
        b = min(a + WIN, dur)
        if b - a < WIN / 2:
            continue  # 끝의 짧은 자투리는 횟수 기준이 안 맞아 뺀다
        g = [x for x in gaze[int(a):int(b)] if x is not None]
        observed = len(g) / max(b - a, 1)
        gfront = float(np.mean(g)) if g else None
        sm = [x for x in smile[int(a):int(b)] if x is not None]
        smile_share = sum(x > smile_threshold for x in sm) / len(sm) if sm else None
        nf, nh = len(_in(fillers, a, b)), len(_in(hes, a, b, "start"))
        nt, ng = len(_in(touches, a, b, "start")), len(_in(gestures, a, b))
        sway_sec = sum(_overlap(a, b, x) for x in sways)
        sp = spread(a, b)
        # 상반신이 보인 비율: 손짓 그래프에서 값이 있는 칸 / 구간 길이. 감지가 없으면 0 → 손짓으로 판단 보류
        body_seen = sum(1 for x in hands_series[int(a):int(b)] if x is not None) / max(b - a, 1)
        imps = []

        cues = []
        if gfront is not None and observed >= RULES["min_observed"] and gfront < RULES["unsure_gaze"]:
            cues.append({"name": "시선", "value": round(gfront, 2), "text": f"청중을 본 시간 {gfront:.0%}"})
        if nf >= RULES["unsure_fillers"]:
            cues.append({"name": "군말", "value": nf, "text": f"군말 {nf}번"})
        if nh >= RULES["unsure_pauses"]:
            cues.append({"name": "멈춤", "value": nh, "text": f"문장 중간 긴 멈춤 {nh}번"})
        if len(cues) >= RULES["unsure_min_cues"]:
            imps.append(("unsure", "caution", False, cues))

        # 단조로움은 '높낮이 좁음 + 손짓 없음'이 함께일 때만 (높낮이만으로는 못 가림, 구현기록 69).
        # 상반신이 안 보인 구간의 손짓 0은 "손짓 없음"이 아니라 "못 봄"이다 → 시선·미소와 같은 min_observed 기준으로 판단 보류.
        # 왜(구현기록 93): 팀 앱은 동작 감지 없이 영상만 보내서, 손짓 0번이 '손짓 없음'으로 읽혀 이 인상이 잘못 나왔다
        # (11/24 영상 9 A 조건 20261124-105154-4515에서 2구간)
        if (sp is not None and own and sp < RULES["flat_pitch"] * own
                and body_seen >= RULES["min_observed"] and ng <= RULES["flat_gestures"]):
            imps.append(("flat", "caution", False, [
                {"name": "높낮이", "value": round(sp, 2), "text": f"높낮이 폭 {sp:.1f}반음(평소 {own:.1f})"},
                {"name": "손짓", "value": ng, "text": "손짓 없음"}]))

        tcues = []
        if nt >= RULES["tense_touches"]:
            tcues.append({"name": "얼굴 만지기", "value": nt, "text": f"얼굴 만지기 {nt}번"})
        if sway_sec >= RULES["tense_sway_sec"]:
            tcues.append({"name": "몸 흔들림", "value": round(sway_sec, 1), "text": f"몸 흔들림 {sway_sec:.0f}초"})
        if tcues:
            imps.append(("tense", "caution", True, tcues))

        if (gfront is not None and observed >= RULES["min_observed"] and gfront >= RULES["trust_gaze"]
                and nf == 0 and nh == 0 and not any(k == "unsure" for k, *_ in imps)):
            imps.append(("trust", "good", False, [{"name": "시선", "value": round(gfront, 2), "text": f"청중을 본 시간 {gfront:.0%}, 군말·멈춤 없음"}]))
        if (smile_share is not None and gfront is not None and observed >= RULES["min_observed"]
                and smile_share >= RULES["warm_smile"] and gfront >= RULES["warm_gaze"]):
            imps.append(("warm", "good", False, [{"name": "미소", "value": round(smile_share, 2), "text": f"미소 띤 시간 {smile_share:.0%}"}]))

        if imps:
            windows.append({"start": round(float(a), 1), "end": round(float(b), 1), "impressions": [
                {"key": k, "label": LABEL[k], "kind": kind, "weak": weak, "cues": c, "basis": BASIS[k]} for k, kind, weak, c in imps]})

    n = max(1, sum(1 for a in np.arange(0, dur, WIN) if min(a + WIN, dur) - a >= WIN / 2))
    summary = []
    for k in LABEL:
        c = sum(1 for w in windows for i in w["impressions"] if i["key"] == k)
        if c:
            summary.append({"key": k, "label": LABEL[k], "kind": "good" if k in ("trust", "warm") else "caution",
                            "count": c, "share": round(c / n, 2)})
    return {"windows": windows, "summary": summary, "rules": RULES, "win": WIN}
