"""저장된 리포트 회귀 (구현기록 161): 복사본으로 rescore(LLM 막음) → 총점·항목 점수가 그대로인지, 새 칸(rule_checks·qa_materials)이 채워지는지, 예외가 없는지. 원본 파일은 안 씀. 사용: .venv/bin/python tools/regress_saved.py"""
import copy, json, sys, time
from pathlib import Path
ROOT = Path.cwd(); sys.path.insert(0, str(ROOT))
from analysis import pipeline, llm
llm.call_llm = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("회귀에서는 LLM 안 부름"))
rows = []
for d in sorted((ROOT / "data" / "sessions").iterdir()):
    f = d / "report.json"
    if not f.exists(): continue
    rep = json.loads(f.read_text()); tl = json.loads((d / "timeline.json").read_text()) if (d / "timeline.json").exists() else {}
    pid = rep.get("project_id"); proj = None
    pf = ROOT / "data" / "projects" / f"{pid}.json"
    if pid and pf.exists(): proj = json.loads(pf.read_text())
    before = (rep.get("total"), {k: (v or {}).get("score") for k, v in (rep.get("items") or {}).items()})
    t = time.time()
    try:
        out = pipeline.rescore(copy.deepcopy(rep), tl, log=lambda *a, **k: None, project=proj)
        after = (out.get("total"), {k: (v or {}).get("score") for k, v in (out.get("items") or {}).items()})
        rc = out.get("rule_checks"); flagged = sum(1 for c in (rc or {}).get("checks", []) if c.get("status") == "확인해 보세요") if isinstance(rc, dict) else None
        rows.append((d.name, rep.get("schemaVersion"), out.get("schemaVersion"), "같음" if before == after else f"다름 {before[0]}→{after[0]}",
                     "있음" if proj else "없음", flagged, len(out.get("qa_materials") or []), round(time.time() - t, 1), ""))
    except Exception as e:
        rows.append((d.name, rep.get("schemaVersion"), "-", "-", "있음" if proj else "없음", "-", "-", round(time.time() - t, 1), f"{type(e).__name__}: {str(e)[:90]}"))
print("| 세션 | 저장 형식 | 새 형식 | 총점·항목 | 발표 건 | 규정 걸림 | 질문 재료 | 초 | 오류 |"); print("|" + "---|" * 9)
for r in rows: print("| " + " | ".join(str(x) for x in r) + " |")
