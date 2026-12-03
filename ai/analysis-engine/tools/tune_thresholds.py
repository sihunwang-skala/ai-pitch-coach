"""녹화 가이드 9개 영상으로 기준값 후보를 비교한다: 넣은 문제를 잡은 수 vs 정상 구간 오탐 수.

정답(가이드): B 버전 슬라이드 4 = 빠른 말, 6 = 작은 목소리, C 버전 슬라이드 2 = 시선 회피.
정상 구간: A 전체, B·C의 슬라이드 1·3·마지막.
사용: python tools/tune_thresholds.py <대응표.txt>   (줄마다 "세션ID 대본경로 버전", 버전 = A/B/C)
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from analysis import audio as A, timeline  # noqa: E402
from guide_eval import load_script, section_starts  # noqa: E402

CACHE = ROOT / "data" / "tune_cache"  # 음량 계산 결과 (영상이 지워져도 다시 돌릴 수 있게)


def load(sid, script, ver):
    d = ROOT / "data" / "sessions" / sid
    r = json.loads((d / "report.json").read_text())
    tl = timeline.normalize(json.loads((d / "timeline.json").read_text()), r["duration"], stored=True)
    CACHE.mkdir(exist_ok=True)
    c = CACHE / f"{sid}.npz"
    if c.exists():
        z = np.load(c)
        db, voiced = z["db"], z["voiced"]
    else:
        audio = A.load_audio(next(d.glob("media.*")))
        db, voiced = A.voiced_mask(audio)
        np.savez(c, db=db, voiced=voiced)
    secs = load_script(script)
    st = section_starts(r["words"], secs)
    for i, s in enumerate(st):
        if s is None:
            st[i] = st[i - 1] + 1
    bounds = list(zip(st, st[1:] + [r["duration"]]))
    last = len(secs)
    normal = set(range(1, last + 1)) if ver == "A" else {1, 3, last}
    return {"sid": sid, "ver": ver, "r": r, "frames": tl.get("frames") or [], "db": db, "voiced": voiced,
            "bounds": bounds, "normal": normal}


def sec_of(v, t):
    for i, (a, b) in enumerate(v["bounds"], 1):
        if a <= t < b:
            return i
    return None


def rate_windows(v, win):
    words, out = v["r"]["words"], []
    for a in np.arange(0, v["r"]["duration"], win):
        st, ws = A.speaking_time(words, a, a + win, voiced=v["voiced"])
        if st >= 3:
            s = sum(A.syllables(w["word"]) for w in ws if not A.is_filler(w["word"]))
            out.append((a, a + win, s / st * 60))
    return out


def eval_fast(vs, win, rule):
    caught, fp, n_normal = 0, 0, 0
    for v in vs:
        ws = rate_windows(v, win)
        base = float(np.median([x[2] for x in ws]))
        for a, b, spm in ws:
            s = sec_of(v, (a + b) / 2)
            flag = rule(spm, base)
            if s in v["normal"]:
                n_normal += 1
                fp += flag
        if v["ver"] == "B":
            caught += any(rule(spm, base) for a, b, spm in ws if sec_of(v, (a + b) / 2) == 4)
    return caught, fp, n_normal


def eval_quiet(vs, thr):
    caught, fp = 0, 0
    for v in vs:
        db, voiced = v["db"], v["voiced"]
        sents = A.sentences(v["r"]["words"])
        vals = []
        for s in sents:
            sl = slice(int(s[0]["start"] * 100), max(int(s[-1]["end"] * 100), int(s[0]["start"] * 100) + 1))
            x = db[sl][voiced[sl]]
            if len(x) >= 5:
                vals.append((s[0]["start"], float(np.mean(x))))
        med = float(np.median([x[1] for x in vals]))
        hit = [t for t, x in vals if med - x >= thr]
        fp += sum(sec_of(v, t) in v["normal"] for t in hit)
        if v["ver"] == "B":
            caught += any(sec_of(v, t) == 6 for t in hit)
    return caught, fp


def eval_gaze(vs, baseline, yaw_deg=20, pitch_deg=18, min_away=0.5):
    """10초 창에서 얼굴이 보인 시간의 min_away 이상 벗어나면 지적. C 슬라이드 2를 잡았나, 정상 구간 지적 수."""
    caught, fp, front = 0, 0, []
    for v in vs:
        face = [f for f in v["frames"] if f.get("face")]
        by, bp = (float(np.median([f["yaw"] for f in face])), float(np.median([f["pitch"] for f in face]))) if baseline else (0, 0)
        ok = lambda f: abs(f["yaw"] - by) < yaw_deg and abs(f["pitch"] - bp) < pitch_deg
        front.append(round(sum(ok(f) for f in face) / len(face), 2))
        flagged = []
        for a in np.arange(0, v["r"]["duration"], 10):
            fr = [f for f in face if a <= f["t"] < a + 10]
            if len(fr) >= 30 and sum(not ok(f) for f in fr) / len(fr) >= min_away:
                flagged.append(sec_of(v, a + 5))
        fp += sum(s in v["normal"] for s in flagged)
        if v["ver"] == "C":
            caught += 2 in flagged
    return caught, fp, front


def main():
    vs = [load(*line.split()) for line in Path(sys.argv[1]).read_text().splitlines() if line.strip()]
    nb = sum(v["ver"] == "B" for v in vs)
    nc = sum(v["ver"] == "C" for v in vs)
    print(f"영상 {len(vs)}개 (B {nb}, C {nc})\n")
    print("[빠른 말] 규칙 | B 슬라이드4 잡음 | 정상 구간 오탐 / 정상 창 수")
    rules = {
        "지금: 10초 창 > 380": (10, lambda s, b: s > 380),
        "10초 창 > 본인 중앙값×1.15": (10, lambda s, b: s > b * 1.15),
        "10초 창 > 본인 중앙값×1.20": (10, lambda s, b: s > b * 1.20),
        "10초 창 > 본인 중앙값×1.25": (10, lambda s, b: s > b * 1.25),
        "10초 창 > max(330, 본인×1.20)": (10, lambda s, b: s > max(330, b * 1.20)),
        "10초 창 > max(330, 본인×1.25)": (10, lambda s, b: s > max(330, b * 1.25)),
        "20초 창 > 380": (20, lambda s, b: s > 380),
        "20초 창 > 본인 중앙값×1.15": (20, lambda s, b: s > b * 1.15),
        "20초 창 > max(330, 본인×1.15)": (20, lambda s, b: s > max(330, b * 1.15)),
    }
    for name, (win, rule) in rules.items():
        c, fp, n = eval_fast(vs, win, rule)
        print(f"  {name:32s} | {c}/{nb} | {fp}/{n}")
    print("\n[작은 목소리] 문장 음량이 중앙값보다 N dB 이상 작음 | B 슬라이드6 잡음 | 정상 구간 오탐")
    for thr in (6, 5, 4, 3.5, 3, 2.5, 2):
        c, fp = eval_quiet(vs, thr)
        print(f"  {thr:>4} dB | {c}/{nb} | {fp}")
    print("\n[시선] 방식 | C 슬라이드2 잡음 | 정상 구간 지적 | 영상별 정면 비율")
    for name, kw in {"지금 (보정 없음, 20°/18°)": dict(baseline=False),
                     "본인 중앙값 기준 (20°/18°)": dict(baseline=True),
                     "본인 중앙값 기준 (20°/15°)": dict(baseline=True, pitch_deg=15),
                     "본인 중앙값 기준 (20°/12°)": dict(baseline=True, pitch_deg=12)}.items():
        c, fp, fr = eval_gaze(vs, **kw)
        print(f"  {name:26s} | {c}/{nc} | {fp} | {fr}")


if __name__ == "__main__":
    main()
