"""저장된 리포트로 숫자 대조만 다시 돌려 예전 결과와 비교 (구현기록 114). LLM 없음, 전사문·발표 건 그대로.

무엇을: report.json의 transcript + 발표 건(data/projects/{project_id}.json)의 제안서·RFP로 crosscheck.check_numbers를
        지금 코드로 다시 돌려, 리포트에 저장된 mismatches와 건수·내용을 나란히 보인다
입력: 회차 폴더들(data/sessions/{id}), --data 데이터 폴더(기본 ./data)
판정: 사람이 본다(정답표가 따로 없음). 출력의 "남은 것"이 진짜 틀린 숫자인지 영상·대본으로 확인
실행: .venv/bin/python tools/recheck_numbers.py data/sessions/2026* (엔진 폴더에서)
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import crosscheck  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sessions", nargs="+")
    ap.add_argument("--data", default="data")
    a = ap.parse_args()
    before = after = 0
    for sd in a.sessions:
        r = json.loads((Path(sd) / "report.json").read_text())
        pf = Path(a.data) / "projects" / f"{r.get('project_id')}.json"
        if not pf.exists():
            print(f"건너뜀 {sd}: 발표 건 없음")
            continue
        p = json.loads(pf.read_text())
        # pipeline.py와 같은 우리 문서 고르기: 제안서, 없으면 발표 자료 + 스크립트
        ours = p.get("proposal_text") or "\n".join(x for x in (p.get("slides_text", ""), p.get("script_text", "")) if x)
        new = crosscheck.check_numbers(r["transcript"], ours, p.get("rfp_text", "")) or {"mismatches": [], "matched": 0}
        old = (r.get("crosscheck") or {}).get("mismatches", [])
        before += len(old)
        after += len(new["mismatches"])
        print(f"== {r.get('title')}: 예전 {len(old)}건 → 지금 {len(new['mismatches'])}건 (맞음 {new['matched']})")
        for m in new["mismatches"]:
            print(f"   남은 것 {m['t']:7.1f}초 {m['kind']}: 말함 {m['said']} | 문서 {m['doc_frag']} | {m['sentence'][:60]}")
    print(f"합계: 예전 {before}건 → 지금 {after}건")


if __name__ == "__main__":
    main()
