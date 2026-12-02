"""100점 칸(total_100)·총점 항목 수(total_basis) 시험 (구현기록 100, 형식 1.4).

무엇을: scoring.total_100 환산, scoring.total_basis 개수, 리포트를 다시 채점(rescore)해도 두 칸이 붙는지,
        GET /api/reports·/api/reports/{id}가 새 칸을 돌려주는지(1.3 이전 리포트는 total_100을 그 자리에서 채움)
입력: 숫자 몇 개, 저장된 리허설 리포트 하나(data/sessions, 읽기만 — 파일은 안 바꿈, 없으면 3·4 건너뜀). LLM 안 씀
판정: 아래 assert 모두 통과
  1. 환산: 1.0→0, 5.0→100, 3.0→50, 4.1→78(77.5 반올림), 4.5→88(87.5), None→None
  2. total_basis(기준표 1.0, 결정기록 43): 총점 항목은 발화 속도·전달력 2개 — 다 있으면 {used 2, of 2}, 시선·톤앤매너는
     in_total false라 측정 불가여도 그대로 {2, 2}, 발화 속도 측정 불가면 {used 1, of 2}
  3. rescore 뒤 리포트에 total_100 = total_100(total), total_basis.used = len(total_items), 현재 schemaVersion
  4. GET /api/reports 목록 행과 GET /api/reports/{id}에 total_100이 있고 total과 맞음, 상세의 항목마다 score_100 = 환산(score)
  5. add_score_100: 점수 4.0 → 75, 측정 불가(None) → None
실행: .venv/bin/python tools/test_total_100.py (엔진 폴더에서)
"""
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from analysis import pipeline, scoring  # noqa: E402


def main():
    # 1. 환산
    for t, want in ((1.0, 0), (5.0, 100), (3.0, 50), (4.1, 78), (4.5, 88), (None, None)):
        assert scoring.total_100(t) == want, (t, scoring.total_100(t), want)
    print("1 통과: 환산")

    # 2. total_basis
    rubric = pipeline.load_rubric()
    full = {k: {"score": 4.0} for k in rubric["items"]}
    # 기준표 1.0(결정기록 43, 구현기록 202): 시선·안정감·톤앤매너는 총점 밖 → 총점 항목은 2개
    assert scoring.total_basis(full, rubric) == {"used": 2, "of": 2}, scoring.total_basis(full, rubric)
    part = {**full, "confidence": {"score": None}, "tone_manner": {"score": None}}
    assert scoring.total_basis(part, rubric) == {"used": 2, "of": 2}, scoring.total_basis(part, rubric)
    part = {**full, "speech_rate": {"score": None}}
    assert scoring.total_basis(part, rubric) == {"used": 1, "of": 2}, scoring.total_basis(part, rubric)
    print("2 통과: total_basis", scoring.total_basis(part, rubric))
    its = scoring.add_score_100({"a": {"score": 4.0}, "b": {"score": None}})
    assert its["a"]["score_100"] == 75 and its["b"]["score_100"] is None, its
    print("5 통과: 항목 score_100")

    # 3. rescore (LLM 없이: 저장된 구성 체크를 그대로 쓰게 llm 모델 칸을 비우고, 파일은 안 씀)
    sess = ROOT / "data" / "sessions"
    sids = sorted(p.name for p in sess.iterdir() if (p / "report.json").exists()) if sess.exists() else []
    if not sids:  # 새로 받은 저장소에는 저장된 리포트가 없다(data는 git 밖) → 3·4는 건너뜀
        print("3·4 건너뜀: data/sessions에 리포트 없음")
        print("통과")
        return
    sid = sids[0]
    rep = json.loads((ROOT / "data" / "sessions" / sid / "report.json").read_text())
    tl_path = ROOT / "data" / "sessions" / sid / "timeline.json"
    tl = json.loads(tl_path.read_text()) if tl_path.exists() else {}
    r = copy.deepcopy(rep)
    r["models"] = {**r.get("models", {}), "llm": None}
    out = pipeline.rescore(r, {**tl, "context": rep.get("context", [])}, log=lambda m: None)
    assert out["schemaVersion"] == pipeline.SCHEMA_VERSION, out["schemaVersion"]
    assert out["total_100"] == scoring.total_100(out["total"]), (out["total"], out["total_100"])
    assert out["total_basis"]["used"] == len(out["total_items"]), (out["total_basis"], out["total_items"])
    assert all(it["score_100"] == scoring.total_100(it["score"]) for it in out["items"].values()), out["items"]
    print(f"3 통과: rescore {sid} total {out['total']} → {out['total_100']}, basis {out['total_basis']}")

    # 4. API
    from fastapi.testclient import TestClient
    import server
    c = TestClient(server.app)
    rows = c.get("/api/reports").json()
    done = [x for x in rows if x.get("status") == "DONE" and x.get("total") is not None]
    assert done and all(x["total_100"] == scoring.total_100(x["total"]) for x in done), done[:2]
    one = c.get(f"/api/reports/{sid}").json()
    assert one["total_100"] == scoring.total_100(one["total"]), (one.get("total"), one.get("total_100"))
    assert all(it.get("score_100") == scoring.total_100(it.get("score")) for it in one["items"].values()), one["items"]
    print(f"4 통과: 목록 {len(done)}행·상세 total_100 (1.3 리포트는 그 자리에서 채움)")
    print("통과")


if __name__ == "__main__":
    main()
