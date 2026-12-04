"""발화 경계, 기기 자료 누락, 명료도 비교, 메시지 재관찰과 기본 점수 회귀."""
import copy
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from analysis import pipeline, scenes, scoring


def main():
    rubric = pipeline.load_rubric()
    saved = json.loads((ROOT / "samples/sample_first/report.json").read_text())
    metrics = {k: v["value"] for k, v in saved["metrics"].items()}
    items = scoring.score_items(metrics, scoring.apply_context(rubric, []))
    assert [i["score"] for i in items.values()] == [4.706, 4.7975, 4.1685, 5., None]
    # 구성·메시지 미측정이어도 네 항목을 쟀으니 잰 항목끼리 평균(12/4 total_min_items 3)
    assert scoring.total(items, rubric) == round((4.706 + 4.7975 + 4.1685 + 5.) / 4, 10)
    before = copy.deepcopy(saved)
    extra = scenes.build(saved, rubric)
    assert saved == before and "scores_v1_candidate" in extra
    assert scenes.points_clock([{"n": 1, "dur": 2}, {"n": 1, "dur": 3}, {"n": 2, "dur": 5}],
                               {1: 20, 2: 80})[0] == {"item": 1, "time_ratio": .5, "points_ratio": .2}
    words = [dict(start=i, end=i+.5, word=w, prob=p) for i, w, p in
             [(2, "시작", .9), (5, "300건", .3), (6, "입니다.", .9), (10, "끝", .9)]]
    rep = dict(duration=30, words=words, transcript=[dict(start=2, end=2.5, text="시작"),
               dict(start=np.float64(5), end=np.float64(6.5), text="300건 입니다."), dict(start=10, end=10.5, text="끝")],
               events={}, series={"db": [-20]*5+[-30]*2+[-20]*5}, messages={"checks":[dict(t=5, id="m1", **{"pass": True})]},
               crosscheck={"mismatches":[dict(t=5, said="300건", status="확인해 보세요")]})
    def levels_for(speech, noise):
        db = np.full(3000, float(noise))
        for word in words:
            db[int(word["start"]*100):int(word["end"]*100)] = speech
        return db, db == speech

    levels = levels_for(-47, -65)
    first = scenes.build(rep, rubric, levels=levels)
    # 로컬 전사의 NumPy 시각도 서버가 쓰는 JSON 저장 경로를 통과해야 한다.
    stored = json.loads(json.dumps(first))
    assert stored["emphasis"][0]["cues"]["pause_after"] is False
    assert stored["scene_cards"][0]["opening"] is True
    assert first["baseline"] == "기준선 수집"
    assert first["eval_window"]["start"] == 1 and first["eval_window"]["end"] == 12
    assert first["scene_cards"][0]["id"] == "quiet_message"
    assert first["emphasis"][0]["gesture"] is None
    assert first["emphasis"][0]["cues"]["gesture"] is None and first["emphasis"][0]["observed"].startswith("‘300건 입니다.’라고 말할 때")
    compare = first["clarity_comparison"]
    assert compare["excluded"] == 1 and abs(compare["after"] - .9) < 1e-9
    rep["series"]["db"] = [-20]*12
    second = scenes.build(rep, rubric, previous=first, levels=levels)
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
    for level, noise, amplitude, expected in [(-47, -65, .01, 5.), (-20, -24, .1, None), (-20, -50, 1., None)]:
        quality_report["series"] = {"db": [level] * 12}
        snap = scenes.build(quality_report, rubric, wav=np.full(12 * 16000, amplitude), levels=levels_for(level, noise))["scores_v1_candidate"]
        delivery = snap["items"]["delivery"]
        assert delivery["score"] == expected and snap["total"] is None and snap["total_100"] is None
        assert delivery["coverage"] == (1 if expected else .5)
        assert snap["evaluation_scope"] == "full_analysis" and snap["evaluated_at"] == quality_report["created"]
        if expected is None:
            assert delivery["focus"] is None and "delivery" not in snap["total_items"]
            measured = {p["metric"] for p in delivery["parts"] if p["value"] is not None}
            assert measured == {"filler_per_min", "hesitation_per_min"}
    tag = {"status": "missing", "match": {"start": 5}}
    for count, expected in [(1, None), (2, None), (3, 1.)]:
        quality_report["script"] = {"results": [tag] * count}
        snap = scenes.candidate(quality_report, rubric, 1, 12, True, True, None)
        assert snap["items"]["tone_manner"]["score"] == expected
        assert (snap["total"] is None) == (count < 3)

    # 정상 분석 경로에서 깨진 프레임을 빼고, 선택 지표가 예외를 내도 기본 리포트를 반환해야 한다.
    t = np.arange(3 * 16000) / 16000
    wav = (.2 * np.sin(2 * np.pi * 180 * t)).astype("float32")
    hand = [.1, .2, .3, .4, .5]
    four = {"t": 1, "hd": [hand] * 4}
    tl = {"frames": [{}, {"t": .5, "people": "2"}, four, {"t": 9}],
          "slides": [{"n": 1, "t": 0, "end": 6, "source": "video"}, {"n": 2, "t": 5}]}
    for probed, expected_end in ((2.5, 2.5), (None, 3.0)):
        with patch.object(pipeline.A, "load_audio", return_value=wav), patch.object(scenes, "build", side_effect=ValueError), \
                patch.object(pipeline.motion, "analyze_motion", wraps=pipeline.motion.analyze_motion) as motion:
            report = pipeline.analyze(Path("synthetic.wav"), tl, "분석 격리", video_seconds=probed,
                                      words=words[:1], use_llm=False, log=lambda *_: None)
        assert motion.call_args.args[0] == [four]
        assert report["status"] == "DONE" and "items" in report and "scores_v1_candidate" not in report
        assert [(s["n"], s["end"]) for s in report["slides"]] == [(1, expected_end)]
        assert report["warnings"].count(pipeline.timeline_schema.WARNING) == 1
        assert any("비교 지표" in w for w in report["warnings"])
    with patch.object(pipeline.S, "analyze_script", wraps=pipeline.S.analyze_script) as script:
        rescored = pipeline.rescore(report, tl, log=lambda *_: None)
    assert script.call_args.args[2] == [four]
    assert rescored["warnings"].count(pipeline.timeline_schema.WARNING) == 1
    empty = scenes.build({"words": [], "duration": 0}, rubric)
    assert empty["scores_v1_candidate"]["total"] is None and empty["scene_cards"] == []


if __name__ == "__main__":
    main()
