"""S4 남은 일: 녹화 중 받아 적기(15~30초 조각)와 전체 받아 적기의 구간 지적이 왜 다른가.
같은 영상을 두 방식으로 분석(LLM 없이)하고, 구간 지적을 코드·시각으로 짝지어 어느 쪽에만 있는지,
그 구간의 단어(받아 적은 글자·시각)가 어떻게 달랐는지 뽑는다.
사용: .venv/bin/python tools/diff_live_findings.py [세션ID ...]  (기본: 영상 1·8)
결과: docs/구간지적차이_1116_수정후.json (수정 전은 _수정전.json, 전사문 원문은 넣지 않고 글자 수·군말 수·시각만)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from analysis import audio as A  # noqa: E402
from analysis.pipeline import analyze  # noqa: E402
from tools.measure_stages import DATA, PROJECTS, WORDS_OUT  # noqa: E402
from tools.test_live_reuse import live_from  # noqa: E402

OUT = ROOT / "docs" / "구간지적차이_1116_수정후.json"  # 수정 전 결과는 _수정전.json (구현기록 56)
DEFAULT = ["20261106-094927-e877", "20261106-100555-20c2"]


def span(f):
    return float(f.get("start", f.get("t", 0))), float(f.get("end", f.get("t", 0)))


def words_in(ws, a, b):
    return [w for w in ws if w["start"] < b and w["end"] > a]


def summary(ws):
    fill = sum(1 for w in ws if A._norm_word(w["word"]) in A.FILLERS)
    sec = sum(w["end"] - w["start"] for w in ws)
    return {"n": len(ws), "chars": sum(len(A._norm_word(w["word"])) for w in ws), "fillers": fill, "speech_sec": round(sec, 1)}


def main():
    sids = sys.argv[1:] or DEFAULT
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    for sid in sids:
        d = DATA / sid
        tl = json.loads((d / "timeline.json").read_text())
        pid = tl.get("project_id")
        pr = json.loads((PROJECTS / f"{pid}.json").read_text()) if pid and (PROJECTS / f"{pid}.json").exists() else None
        media = next(d.glob("media.*"))
        full = json.loads((WORDS_OUT / f"{sid}.json").read_text())["full"]
        base = analyze(media, tl, sid, use_llm=False, log=lambda m: None, words=full, reuse_words=True, project=pr)
        live, _ = live_from(A.load_audio(media), 0)  # test_live_reuse와 같은 규칙(조각 겹치기 2.5초, 구현기록 56)
        rep = analyze(media, tl, sid, use_llm=False, log=lambda m: None, project=pr, live=live)
        # 조사용 원자료(전사문 포함)는 git에 안 올라가는 data/ 아래에만
        (WORDS_OUT / f"{sid}_live_1116.json").write_text(json.dumps({"live": live, "base_findings": base["findings"], "live_findings": rep["findings"]}, ensure_ascii=False))
        fb, fl = base["findings"], rep["findings"]
        used = set()
        pairs, only_b = [], []
        for f in fb:
            a, b = span(f)
            j = next((k for k, g in enumerate(fl) if k not in used and g["code"] == f["code"]
                      and span(g)[0] < b + 3 and span(g)[1] > a - 3), None)
            if j is None:
                only_b.append(f)
            else:
                used.add(j)
                pairs.append((f, fl[j]))
        only_l = [g for k, g in enumerate(fl) if k not in used]

        def detail(f, src):
            a, b = span(f)
            return {"code": f["code"], "t": [round(a, 1), round(b, 1)], "value": f.get("value"), "text": f.get("text", "")[:50], "events": len(f.get("events") or []),
                    "full": summary(words_in(full, a, b)), "live": summary(words_in(live["words"], a, b)),
                    "chunk_edges": [c for c in [x for cv in live["covered"] for x in cv] if a - 2 <= c <= b + 2]}
        out = {"count": [len(fb), len(fl)], "same": len(pairs),
               "only_full": [detail(f, "full") for f in only_b], "only_live": [detail(g, "live") for g in only_l],
               "words_total": [summary(full), summary(live["words"])],
               "metrics": {k: (base["metrics"].get(k), rep["metrics"].get(k)) for k in
                           ["spm", "filler_per_min", "filler_count", "hesitation_per_min", "quiet_ratio", "clarity"]}}
        res[sid] = out
        print(sid, json.dumps(out, ensure_ascii=False)[:1500], flush=True)
        OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
