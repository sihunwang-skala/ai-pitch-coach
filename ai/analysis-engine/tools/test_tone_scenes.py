"""발화 경계, 기기 자료 누락, 명료도 비교, 메시지 재관찰과 기본 점수 회귀."""
import copy
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from analysis import pipeline, scenes, scoring


def main():
    rubric = pipeline.load_rubric()
    saved = json.loads((ROOT / "samples/sample_first/report.json").read_text())
    metrics = {k: v["value"] for k, v in saved["metrics"].items()}
    items = scoring.score_items(metrics, scoring.apply_context(rubric, []))
    assert [i["score"] for i in items.values()] == [4.7, 4.8, 4.2, 5., None]
    assert scoring.total(items, rubric) == 4.7
    before = copy.deepcopy(saved)
    extra = scenes.build(saved, rubric)
    assert saved == before and "scores_v1_candidate" in extra
    assert scenes.points_clock([{"n": 1, "dur": 2}, {"n": 1, "dur": 3}, {"n": 2, "dur": 5}],
                               {1: 20, 2: 80})[0] == {"item": 1, "time_ratio": .5, "points_ratio": .2}
    words = [dict(start=i, end=i+.5, word=w, prob=p) for i, w, p in
             [(2, "시작", .9), (5, "300건", .3), (6, "입니다.", .9), (10, "끝", .9)]]
    rep = dict(duration=30, words=words, transcript=[dict(start=2, end=2.5, text="시작"),
               dict(start=5, end=6.5, text="300건 입니다."), dict(start=10, end=10.5, text="끝")],
               events={}, series={"db": [-20]*5+[-30]*2+[-20]*5}, messages={"checks":[dict(t=5, id="m1", **{"pass": True})]},
               crosscheck={"mismatches":[dict(t=5, said="300건", status="확인해 보세요")]})
    first = scenes.build(rep, rubric)
    assert first["baseline"] == "기준선 수집"
    assert first["eval_window"]["start"] == 1 and first["eval_window"]["end"] == 12
    assert first["scene_cards"][0]["id"] == "quiet_message"
    assert first["emphasis"][0]["gesture"] is None
    compare = first["clarity_comparison"]
    assert compare["excluded"] == 1 and abs(compare["after"] - .9) < 1e-9
    rep["series"]["db"] = [-20]*12
    second = scenes.build(rep, rubric, previous=first)
    assert second["resolved_cards"][0]["resolved"] is True
    frames = [dict(t=5.2, face=True, pose=True, ls=[.3,.5], rs=[.7,.5], nose=[.5,.2], people=2)]
    multiple = scenes.build(rep, rubric, frames=frames)
    assert multiple["capture_check"]["badge"] == "확인 필요"
    assert multiple["emphasis"][0]["gesture"] is None
    rep["messages"]["checks"].append(dict(t=5, id="m2", **{"pass": True}))
    matched = scenes.build(rep, rubric)
    assert {x["message_id"] for x in matched["emphasis"]} == {"m1", "m2"}
    quality_report = dict(rep, events={"fillers": [], "hesitations": [],
                          "trailing": [{"t": t, "drop": 3} for t in (2, 3, 5)]},
                          metrics_raw={"quiet_ratio": 0}, created="2026-11-30")
    for level, amplitude, expected in [(-20, .1, 5.), (-50, .01, None), (-20, 1., None)]:
        quality_report["series"] = {"db": [level] * 12}
        snap = scenes.build(quality_report, rubric, wav=np.full(12 * 16000, amplitude))["scores_v1_candidate"]
        delivery = snap["items"]["delivery"]
        assert delivery["score"] == expected and snap["total"] == expected
        assert delivery["coverage"] == (1 if expected else .5)
        assert snap["evaluation_scope"] == "full_analysis" and snap["evaluated_at"] == quality_report["created"]
        if expected is None:
            assert delivery["focus"] is None and "delivery" not in snap["total_items"]
            measured = {p["metric"] for p in delivery["parts"] if p["value"] is not None}
            assert measured == {"filler_per_min", "hesitation_per_min"}
    empty = scenes.build({"words": [], "duration": 0}, rubric)
    assert empty["scores_v1_candidate"]["total"] is None and empty["scene_cards"] == []


if __name__ == "__main__":
    main()
