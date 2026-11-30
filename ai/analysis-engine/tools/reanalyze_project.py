"""이미 분석한 리허설에 발표 건을 붙여 다시 분석한다 (전사는 재사용, 나머지는 새로).

발표 건이 생기면 메시지 전달·슬라이드 시점(스크립트로 추정)·빠뜨린 슬라이드·숫자 대조·용어·시간이 더 계산된다.
같은 발표 건 안에서는 접수 시각 순서로 회차가 이어지므로 앞 회차부터 차례로 처리한다.
사용: python tools/reanalyze_project.py <발표건ID> <세션ID> [<세션ID> ...]   (회차 순서대로)
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis.clock import kst  # noqa: E402
from analysis.pipeline import analyze  # noqa: E402

DATA = ROOT / "data" / "sessions"
PROJECTS = ROOT / "data" / "projects"
# 다시 분석하기 전 리포트를 남기는 곳. 이름·전사문이 있어 docs가 아니라 data/(git 밖)에 둔다 (진행기록 89)
BACKUP = ROOT / "data" / "이전_리포트" / "재분석_직전"


def previous(sid, pid, created):
    best = None
    for d in DATA.iterdir():
        p = d / "report.json"
        if d.name == sid or not p.exists():
            continue
        r = json.loads(p.read_text())
        if r.get("project_id") == pid and kst(r["created"]) < kst(created) and (best is None or kst(r["created"]) > kst(best["created"])):
            best = r
    return {"report": best, "ratings": []} if best else None


def main():
    pid, sids = sys.argv[1], sys.argv[2:]
    project = json.loads((PROJECTS / f"{pid}.json").read_text())
    BACKUP.mkdir(parents=True, exist_ok=True)
    for sid in sids:
        d = DATA / sid
        old = json.loads((d / "report.json").read_text())
        if not (BACKUP / f"{sid}.report.json").exists():  # 맨 처음 백업만 남긴다(다시 돌려도 원본을 덮어쓰지 않게)
            shutil.copy(d / "report.json", BACKUP / f"{sid}.report.json")
        tl = json.loads((d / "timeline.json").read_text())
        tl["project_id"] = pid
        (d / "timeline.json").write_text(json.dumps(tl))
        meta = json.loads((d / "meta.json").read_text())
        meta["project_id"] = pid
        (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False))
        media = next(d.glob("media.*"))
        rep = analyze(media, tl, old["title"], words=old["words"], reuse_words=True, project=project,
                      prev=previous(sid, pid, old["created"]), log=lambda s: None)
        # 저장된 전사를 재사용하므로 같은 전사의 제외 기록도 이어 쓴다.
        rep["dropped_segments"] = old.get("dropped_segments", [])
        rep.update(id=sid, created=old["created"], media=media.name, sample=False)
        (d / "report.json").write_text(json.dumps(rep, ensure_ascii=False))
        m = rep.get("messages") or {}
        sk = [s["n"] for s in (rep.get("slides") or []) if s.get("skipped")]
        cc = rep.get("crosscheck") or {}
        print(f"{sid} {old['title'][-20:]} · 총점 {rep['total']} · 메시지 {m.get('delivered')}/{m.get('total')} · "
              f"말하지 않은 슬라이드 {sk} · 숫자 다름 {len(cc.get('mismatches', []))} · 시간 {rep.get('time', {}) and rep['time'].get('over_sec')}초 초과 · 앞 회차 {rep.get('prev_id')}", flush=True)


if __name__ == "__main__":
    main()
