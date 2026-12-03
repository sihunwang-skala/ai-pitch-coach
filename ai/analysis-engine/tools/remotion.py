"""저장된 timeline.json으로 모션 지표·구간 지적만 다시 계산하고, 대본을 넣어 다시 채점한다.

전사·코칭 LLM은 다시 하지 않는다. 음성은 작은 목소리 판정만 다시 한다(영상이 남아 있거나 data/tune_cache에 음량이 있을 때). motion.py나 find_segments를 고친 뒤
이미 만든 리포트에 반영할 때 쓴다 (구현기록 27).
사용: python tools/remotion.py <세션ID> [대본.txt]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from analysis import audio as A, motion, scoring, timeline  # noqa: E402
from analysis.pipeline import rescore, rubric_for  # noqa: E402

MOTION_KEYS = ("gaze_front_ratio", "smile_ratio", "posture_sway", "gesture_ratio", "gesture_size", "face_touch_per_min")
MOTION_WARN = ("얼굴이", "얼굴 방향이", "카메라가", "손이 화면에", "상반신이")


def main():
    sid = sys.argv[1]
    d = ROOT / "data" / "sessions" / sid
    r = json.loads((d / "report.json").read_text())
    tl = json.loads((d / "timeline.json").read_text())
    if len(sys.argv) > 2:
        tl["script"] = Path(sys.argv[2]).read_text()
        (d / "timeline.json").write_text(json.dumps(tl))
    tl = timeline.normalize(tl, r["duration"], stored=True)
    rubric = rubric_for(r.get("context", []), None)
    talk_start = (r.get("pre_talk") or {}).get("end") or 0.0
    mm, mser, mev, mwarn = motion.analyze_motion(tl.get("frames", []), rubric, r["duration"], start=talk_start)
    r["events"].update(mev)
    cache = ROOT / "data" / "tune_cache" / f"{sid}.npz"
    media = next(d.glob("media.*"), None)
    if cache.exists() or media:
        if cache.exists():
            z = np.load(cache)
            db = z["db"]
            voiced = A.voiced_from_db(db, start=talk_start) if talk_start > 0 else z["voiced"]
        else:
            db, voiced = A.voiced_mask(A.load_audio(media), start=talk_start)
        r["events"]["quiet"], raw_q = A.quiet_sentences(r["words"], db, voiced, rubric["segments"]["quiet_db"])
        # 멈춤 사건도 지금 기준표로 다시(구현기록 80): 예전엔 여기서 안 해서 기준표 0.8로 다시 채점해도 긴 침묵(LONG_SILENCE)이 안 나왔다.
        # 문장 중간 멈춤 판정은 11/8 뒤 바뀌지 않아 hesitations는 같은 값이 나온다(9개로 확인)
        hes, long_sil = A.pause_events(r["words"], voiced, rubric["segments"])
        r["events"]["hesitations"] = hes
        if long_sil is not None:
            r["events"]["long_silences"] = long_sil
    else:
        raw_q = (r.get("metrics_raw") or {}).get("quiet_ratio")
    r["series"].update(mser)
    raw = dict(r.get("metrics_raw") or {})
    raw.update({k: mm.get(k) for k in MOTION_KEYS})
    raw["quiet_ratio"] = raw_q
    r["metrics_raw"] = raw
    r["warnings"] = [w for w in r.get("warnings", []) if not w.startswith(MOTION_WARN)] + mwarn
    r["findings_raw"] = scoring.find_segments(r["events"], r["events"], r["duration"], rubric)
    r = rescore(r, tl, log=lambda *a: None)
    (d / "report.json").write_text(json.dumps(r, ensure_ascii=False))
    hold = sum(f["type"] == "hold" for f in r["findings"])
    base = r["events"].get("gaze_baseline")
    print(f"{sid} 시선 기준 {base} · 총점 {r['total']} · 판단 보류 구간 {hold} · " + " ".join(f"{v['label']} {v['score']}" for v in r["items"].values()))


if __name__ == "__main__":
    main()
