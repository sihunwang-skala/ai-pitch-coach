"""같은 영상을 두 번 분석한 리포트를 비교한다 (재현성 확인).

규칙 지표·구간 지적은 입력이 같으면 같아야 하고, LLM 부분(구성 체크·점수 조정·코칭)은 흔들릴 수 있다.
사용: python tools/repro_compare.py <이전세션ID> <새세션ID> [...쌍 반복]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SESS = ROOT / "data" / "sessions"


def load(sid):
    return json.loads((SESS / sid / "report.json").read_text())


def compare(a_id, b_id):
    a, b = load(a_id), load(b_id)
    out = {"old": a_id, "new": b_id, "title": b["title"]}
    # 전사
    wa, wb = [w["word"] for w in a["words"]], [w["word"] for w in b["words"]]
    out["words"] = (len(wa), len(wb), sum(x != y for x, y in zip(wa, wb)) + abs(len(wa) - len(wb)))
    # 규칙 지표 (LLM 없음)
    diffs = {}
    for k, v in (a.get("metrics_raw") or {}).items():
        w = (b.get("metrics_raw") or {}).get(k)
        if isinstance(v, (int, float)) and isinstance(w, (int, float)) and k != "structure_rate":
            if abs(v - w) > 1e-6 * max(1, abs(v)):
                diffs[k] = (round(v, 4), round(w, 4))
        elif v != w and k != "structure_rate":
            diffs[k] = (v, w)
    out["metric_diffs"] = diffs
    # 구간 지적 (규칙)
    fa = sorted((f["type"], round(f["start"]), round(f["end"]), f["text"]) for f in a["findings"])
    fb = sorted((f["type"], round(f["start"]), round(f["end"]), f["text"]) for f in b["findings"])
    out["findings"] = (len(fa), len(fb), sorted(set(fa) ^ set(fb)))
    # 점수: 규칙 점수와 LLM 조정
    items = {}
    for k in a["items"]:
        ia, ib = a["items"][k], b["items"].get(k, {})
        items[k] = {"rule": (ia.get("rule_score"), ib.get("rule_score")),
                    "llm_adjust": (ia.get("llm_adjust"), ib.get("llm_adjust")),
                    "score": (ia.get("score"), ib.get("score"))}
    out["items"] = items
    out["total"] = (a["total"], b["total"])
    # 구성 체크 (LLM)
    ca = {c["id"]: c.get("pass") for c in a["items"].get("structure", {}).get("checks", [])}
    cb = {c["id"]: c.get("pass") for c in b["items"].get("structure", {}).get("checks", [])}
    out["structure_flips"] = {k: (ca.get(k), cb.get(k)) for k in set(ca) | set(cb) if ca.get(k) != cb.get(k)}
    return out


def main():
    args = sys.argv[1:]
    for a_id, b_id in zip(args[::2], args[1::2]):
        r = compare(a_id, b_id)
        print(f"## {r['title']}  ({r['old']} → {r['new']})")
        print(f"  전사 단어 {r['words'][0]} → {r['words'][1]}, 다른 단어 {r['words'][2]}")
        print(f"  규칙 지표 차이 {len(r['metric_diffs'])}개: {r['metric_diffs']}")
        print(f"  구간 지적 {r['findings'][0]} → {r['findings'][1]}, 다른 것 {len(r['findings'][2])}개")
        for f in r["findings"][2][:8]:
            print(f"    {f}")
        print(f"  총점 {r['total'][0]} → {r['total'][1]}")
        for k, v in r["items"].items():
            print(f"    {k}: 규칙 {v['rule'][0]}→{v['rule'][1]} · LLM 조정 {v['llm_adjust'][0]}→{v['llm_adjust'][1]} · 점수 {v['score'][0]}→{v['score'][1]}")
        print(f"  구성 체크 바뀐 것: {r['structure_flips']}\n")


if __name__ == "__main__":
    main()
