"""정답 초안(사람·Claude가 장면을 보고 단 것)과 엔진 리포트의 events를 비교한다.

쓰는 법: python tools/label_compare.py <labels.json> <세션 폴더>  [--json 결과.json]
- 시선: 0.5초마다 정답(camera/down/side/unknown)과 엔진(gaze_away의 dir, unobserved는 unknown, 나머지 camera)을 맞춘 비율과 표
- 얼굴 만지기: 구간끼리 1초 안에 겹치면 맞음 → 엔진이 찾은 비율(재현율), 엔진 것 중 맞은 비율(정밀도)
- 손짓: 엔진 손짓 시점이 정답 gesture 구간 안(±1초)에 든 비율, 정답 gesture 구간 중 엔진 손짓이 1개 이상인 비율
- 얼굴 안 보임: 정답 out_of_frame·gaze unknown 구간과 엔진 unobserved가 겹친 초
정답 초안은 확인 전이라 이 숫자는 "엔진과 초안이 얼마나 같나"이고 엔진 정확도가 아니다.
"""
import json
import sys
from pathlib import Path

STEP = 0.5
TOL = 1.0


def at(intervals, t, key="label", default=None):
    for iv in intervals:
        if iv["start"] <= t < iv["end"]:
            return iv.get(key, True)
    return default


def overlap(a, b, tol=0.0):
    return a["start"] - tol < b["end"] and b["start"] - tol < a["end"]


def compare(labels, report):
    ev = report["events"]
    dur = min(labels.get("duration_sec") or report["duration"], report["duration"])
    ticks = [i * STEP for i in range(int(dur / STEP))]

    # 시선
    eng_gaze = [{"start": g["start"], "end": g["end"], "label": g.get("dir", "side")} for g in ev.get("gaze_away", [])]
    eng_gaze += [{"start": u["start"], "end": u["end"], "label": "unknown"} for u in ev.get("unobserved", [])]
    cats = ["camera", "down", "side", "up", "unknown"]  # up: 엔진이 위쪽으로 본 것(초안에는 side에 포함) — 고개 숙임 뒤 엔진이 낼 수 있음
    table = {a: {b: 0 for b in cats} for a in cats}
    for t in ticks:
        lab = at(labels.get("gaze", []), t) or "unknown"
        eng = at(eng_gaze, t) or "camera"
        table.setdefault(lab, {b: 0 for b in cats})[eng] += 1
    total = sum(sum(r.values()) for r in table.values())
    agree = sum(table[c][c] for c in cats if c in table)
    known = sum(sum(v for k, v in table[c].items()) for c in ("camera", "down", "side"))
    away_lab = sum(table[c][e] for c in ("down", "side") for e in cats)
    away_hit = sum(table[c][e] for c in ("down", "side") for e in ("down", "side", "up"))

    # 얼굴 만지기
    lab_ft = labels.get("face_touch", [])
    eng_ft = ev.get("face_touches", [])
    ft_recall = sum(any(overlap(a, b, TOL) for b in eng_ft) for a in lab_ft)
    ft_prec = sum(any(overlap(b, a, TOL) for a in lab_ft) for b in eng_ft)

    # 손짓
    # 얼굴 만지기와 겹치는 gesture 구간은 뺀다(초안에서 손이 얼굴에 간 시간을 gesture로도 단 경우가 있음)
    lab_g = [h for h in labels.get("hands", []) if h.get("label") == "gesture"
             and not any(overlap(h, f) for f in lab_ft)]
    eng_g = ev.get("gestures", [])
    g_in = sum(any(h["start"] - TOL <= g["t"] < h["end"] + TOL for h in lab_g) for g in eng_g)
    g_cov = sum(any(h["start"] - TOL <= g["t"] < h["end"] + TOL for g in eng_g) for h in lab_g)

    # 얼굴 안 보임
    lab_out = labels.get("out_of_frame", []) + [g for g in labels.get("gaze", []) if g.get("label") == "unknown"]
    unobs = ev.get("unobserved", [])
    both = sum(STEP for t in ticks if at(lab_out, t, "start") is not None and at(unobs, t, "start") is not None)
    lab_s = sum(STEP for t in ticks if at(lab_out, t, "start") is not None)
    eng_s = sum(STEP for t in ticks if at(unobs, t, "start") is not None)

    return {
        "video": labels.get("video"), "duration": round(dur, 1),
        "gaze": {"agree_pct": round(100 * agree / total, 1) if total else None,
                 "label_away_sec": away_lab * STEP,
                 "engine_caught_away_pct": round(100 * away_hit / away_lab, 1) if away_lab else None,
                 "engine_away_sec": sum(table[c][e] for c in cats for e in ("down", "side", "up")) * STEP,
                 "table_label_to_engine_sec": {c: {e: v * STEP for e, v in r.items() if v} for c, r in table.items() if any(r.values())}},
        "face_touch": {"label": len(lab_ft), "label_high": sum(a.get("conf") == "high" for a in lab_ft),
                       "engine": len(eng_ft), "label_found_by_engine": ft_recall, "engine_matching_label": ft_prec},
        "gesture": {"label_intervals": len(lab_g), "label_sec": sum(h["end"] - h["start"] for h in lab_g),
                    "engine_points": len(eng_g), "engine_in_label": g_in, "label_with_engine": g_cov},
        "unobserved": {"label_sec": lab_s, "engine_sec": eng_s, "both_sec": both},
    }


def main():
    lab = json.loads(Path(sys.argv[1]).read_text())
    rep = json.loads((Path(sys.argv[2]) / "report.json").read_text())
    res = compare(lab, rep)
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
