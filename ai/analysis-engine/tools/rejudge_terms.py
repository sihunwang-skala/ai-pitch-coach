"""이미 만든 리포트의 '코드가 하는 판정'만 다시 계산한다: 용어를 썼나, 다른 이름 거르기, 메시지 낱말 겹침 (구현기록 40).

LLM은 다시 부르지 않는다. 용어의 다른 이름 후보(LLM이 낸 것)는 리포트에 저장된 것을 새 기준으로 다시 거른다.
메시지는 저장된 인용으로 겹침만 다시 재고, 전달 판정(pass)은 그대로 둔다 — 투표마다의 인용은 저장돼 있지 않아서
겹침이 기준(30%)을 넘나드는 메시지는 바꾸지 않고 목록으로 알려 준다(그런 메시지는 다시 분석해야 정확).
사용: python tools/rejudge_terms.py <세션ID> ...
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import crosscheck as C, llm  # noqa: E402

DATA = ROOT / "data" / "sessions"


def main():
    for sid in sys.argv[1:]:
        p = DATA / sid / "report.json"
        r = json.loads(p.read_text())
        sents = r["transcript"]
        note = []
        for t in (r.get("terms") or {}).get("terms", []):
            used = C._used(t["term"], sents)
            keep = [v for v in t["variants"] if not C._near(v["name"], t["term"])]
            if used != t["used"] or len(keep) != len(t["variants"]):
                note.append(f"{t['term']}: 썼나 {t['used']}→{used}, 다른 이름 {len(t['variants'])}→{len(keep)}")
            t["used"], t["variants"] = used, keep
            t["status"] = C._term_status(t)
        cross = []
        for c in (r.get("messages") or {}).get("checks", []):
            if c.get("quote") and c.get("t") is not None and c.get("overlap") is not None:
                ov = llm._overlap(c["text"], c["quote"], sents, c["t"])
                if (ov >= llm.MIN_OVERLAP) != (c["overlap"] >= llm.MIN_OVERLAP):
                    cross.append(f"{c['id']} {c['overlap']:.0%}→{ov:.0%}")
                c["overlap"] = ov
        r.setdefault("rejudged", []).append({"what": "용어·메시지 겹침 소리 비교 (구현기록 40)", "terms": note})
        p.write_text(json.dumps(r, ensure_ascii=False))
        print(sid, "| 용어:", "; ".join(note) or "그대로", "| 겹침이 기준을 넘나듦(다시 분석 필요):", cross or "없음", flush=True)


if __name__ == "__main__":
    main()
