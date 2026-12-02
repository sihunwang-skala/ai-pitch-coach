"""재평가 안정성(test-retest): 같은 리허설을 여러 번 다시 채점해 점수가 얼마나 흔들리는지 잰다 (구현기록 97).

왜: 규칙 점수는 같은 측정값이면 항상 같다. 흔들릴 수 있는 건 AI가 들어간 부분뿐이다
    — 구성·메시지 체크(S1·S2·S5, 3번 다수결), 꼭 전달할 메시지 판정(3번 다수결), 코칭의 항목 점수 ±1 조정.
    같은 전사문에 구성 점수가 3.4 vs 5.0으로 갈린 사례가 있어, 사람 채점 없이도 잴 수 있는 이 지표부터 만든다.
    외부 정리의 검증 지표 5개(가중 kappa·ICC·MAE·Spearman·재평가 안정성) 중 우리에게 없던 것.

무엇을 다시 하나 (전사·영상 감지·소리 분석은 다시 안 함 — 저장된 report.json의 transcript·metrics_raw·events를 씀)
  1. 구성 체크: pipeline.judge_structure를 캐시 없이 (LLM 체크를 매번 새로 물음)
  2. 꼭 전달할 메시지 판정: 발표 건(data/projects/<id>.json)에 메시지가 있을 때만 llm.judge_messages
  3. 항목 점수: 새 구성 비율로 규칙 점수 → llm.coach로 ±1 조정 → 최종 점수 (분석 때와 같은 순서, pipeline.analyze ⑧·⑨)

재는 것 (회차 = 한 번 다시 채점한 결과)
  - 항목별 최종 점수: 최소~최대 폭, 표준편차, 가장 많이 나온 점수와 같은 비율(최빈 일치율)
  - 규칙 점수: 회차마다 같아야 함(다르면 버그). 구성만 AI 체크라 달라질 수 있음
  - ±1 조정: 회차별 값과 같은 비율
  - 구성 체크: 체크마다 통과/미통과가 회차끼리 같은 비율
  - 메시지 판정: 메시지마다 전달 판정이 같은 비율
  - 총점(총점에 넣는 항목 평균): 폭
판정 기준 (근거: 결정기록·평가기준_근거조사 4절에는 반복 안정성 기준이 없어 여기서 정함, 근거 기록 없음)
  - 항목 최종 점수 폭 0 = 안정, 1점 이하 = 주의, 1점 초과 = 불안정. 점수가 1~5 정수 앵커라 1점 차이는 단계가 바뀌는 것
  - 총점 폭 0.3 이하 = 안정 (리포트 총점은 소수 첫째 자리)

안전: 실제 발표 자료는 외부 LLM으로 보내지 않는다(사용자 규칙). LLM_PROVIDER가 ollama가 아니면
      --allow-external을 붙여야 돈다. 가상 자료일 때만 붙일 것.

사용 (엔진 폴더에서, 로컬 Ollama qwen3:8b 기본)
  .venv/bin/python tools/retest.py <세션ID> [<세션ID> ...] --runs 3
  .venv/bin/python tools/retest.py 20261106-100848-8a25 --runs 5 --out docs/재평가안정성_결과.md
결과: 화면 + docs/재평가안정성_결과.md(덮어씀) + data/retest/<세션ID>.json(회차별 원자료)
"""
import argparse
import copy
import json
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from analysis import llm, pipeline, scoring  # noqa: E402

SESS = ROOT / "data" / "sessions"
PROJ = ROOT / "data" / "projects"
OUT_RAW = ROOT / "data" / "retest"


def load_project(pid):
    """발표 건 JSON. 없으면 None (메시지 판정·rubric_for의 S1 빼기에 씀)."""
    if not pid:
        return None
    p = PROJ / f"{pid}.json"
    return json.loads(p.read_text()) if p.exists() else None


def one_run(report, project, log):
    """저장된 리포트에서 AI 단계만 한 번 다시 한다. 반환: 이 회차의 점수·판정 요약.

    분석 때(pipeline.analyze)와 같은 순서: 구성·메시지 판정 → 다시 구간 빼기 → 규칙 점수 → 코칭 ±1.
    rescore()를 안 쓰는 이유: rescore는 지난 LLM 조정값과 구성 체크를 그대로 옮겨 붙여서 흔들림을 못 잰다.
    """
    sents = report["transcript"]
    dur = report["duration"]
    warnings = []
    rubric = pipeline.rubric_for(report.get("context") or [], project)
    t0 = time.time()
    # 1) 구성 체크 — 캐시 없이 매번 새로
    structure = pipeline.judge_structure(sents, rubric, dur, report["title"], warnings, log)
    # 2) 메시지 판정 — 발표 건에 메시지가 있을 때만
    msgs_in = pipeline.project_messages(project)
    messages = None
    if msgs_in:
        try:
            messages = llm.judge_messages(sents, msgs_in, report["title"], warn=warnings)
        except Exception as e:  # 실패도 결과로 남긴다(흔들림의 한 종류)
            warnings.append(f"메시지 판정 실패: {e}")
    # 3) 점수: 저장된 측정값 + 새 구성 비율 → 다시 구간 빼기 → 규칙 점수
    raw = dict(report.get("metrics_raw") or {})
    raw.pop("structure_rate", None)
    if structure:
        raw["structure_rate"] = structure["rate"]
    rs = (report.get("restarts") or {}).get("list", [])
    exclude = (report.get("restarts") or {}).get("excluded", True)
    findings_raw = report.get("findings_raw", report["findings"])
    metrics, findings, _ = pipeline.apply_restarts(raw, report["events"], findings_raw, rs,
                                                 dur - ((report.get("pre_talk") or {}).get("end") or 0.0), exclude)  # 구현기록 215
    items = scoring.score_items(metrics, rubric)
    pipeline.attach_structure(items, structure)
    rule = {k: it["rule_score"] for k, it in items.items()}
    # 4) 코칭 ±1 — 분석 때처럼 질문 재료를 넘김(전문가 의견은 회차 사이 비교라 뺌)
    extra = {"materials": pipeline.coach_materials((project or {}).get("strategy"), messages, report.get("crosscheck")),
             "expert_items": []}
    try:
        llm.coach(items, findings, sents, report["title"], extra=extra, warn=warnings)
    except Exception as e:
        warnings.append(f"코칭 실패: {e}")
    return {
        "rule": rule,
        "adjust": {k: it.get("llm_adjust", 0) for k, it in items.items()},
        "final": {k: it.get("score") for k, it in items.items()},
        "total": scoring.total(items, rubric),
        "structure": {c["id"]: bool(c["pass"]) for c in (structure or {}).get("checks", [])},
        "structure_rate": structure["rate"] if structure else None,
        "messages": [bool(m.get("pass")) for m in (messages or {}).get("checks", [])],  # 메시지별 전달함(과반) 판정
        "warnings": warnings,
        "sec": round(time.time() - t0, 1),
    }


def mode_rate(xs):
    """가장 많이 나온 값과 같은 비율. 값이 하나도 없으면 None."""
    xs = [x for x in xs if x is not None]
    if not xs:
        return None
    return Counter(xs).most_common(1)[0][1] / len(xs)


def spread(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None, None
    return max(xs) - min(xs), (statistics.pstdev(xs) if len(xs) > 1 else 0.0)


def verdict(width, total=False):
    if width is None:
        return "측정 불가"
    if total:
        return "안정" if width <= 0.3 else "불안정"
    return "안정" if width == 0 else ("주의" if width <= 1 else "불안정")


def summarize(sid, report, runs, labels):
    lines = [f"### {report['title']} (`{sid}`, {report['duration']:.0f}초, 회차 {len(runs)}번)", ""]
    lines.append("| 항목 | 저장된 점수 | 다시 채점한 최종 점수 | 폭 | 표준편차 | 최빈 일치 | 규칙 점수 | ±1 조정 | 판정 |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    keys = list(runs[0]["final"])
    for k in keys:
        fin = [r["final"][k] for r in runs]
        rule = [r["rule"][k] for r in runs]
        adj = [r["adjust"][k] for r in runs]
        w, sd = spread(fin)
        # 구성은 규칙 점수 자체가 AI 체크 통과 비율이라 달라질 수 있다. 다른 항목이 다르면 버그(저장된 측정값이 같으므로)
        rule_txt = "같음" if len(set(rule)) <= 1 else ("AI 체크라 바뀜 " if k == "structure" else "다름(버그) ") + ",".join(map(str, rule))
        saved = report["items"].get(k, {}).get("score")
        lines.append(f"| {labels.get(k, k)} | {saved} | {', '.join(str(x) for x in fin)} | "
                     f"{'' if w is None else round(w, 2)} | {'' if sd is None else round(sd, 2)} | "
                     f"{'' if mode_rate(fin) is None else f'{mode_rate(fin):.0%}'} | {rule_txt} | "
                     f"{', '.join(f'{a:+d}' if isinstance(a, int) else str(a) for a in adj)} | {verdict(w)} |")
    tot = [r["total"] for r in runs]
    w, _ = spread(tot)
    lines += ["", f"- 총점: 저장 {report.get('total')} → 다시 채점 {', '.join(map(str, tot))} (폭 {'' if w is None else round(w, 2)}, {verdict(w, True)})"]
    ids = list(runs[0]["structure"])
    if ids:
        per = [f"{i} {mode_rate([r['structure'].get(i) for r in runs]):.0%}" for i in ids]
        lines.append(f"- 구성 체크 같은 판정 비율: {' · '.join(per)} (구성 비율 {', '.join(str(None if r['structure_rate'] is None else round(r['structure_rate'], 2)) for r in runs)})")
    if runs[0]["messages"]:
        n = len(runs[0]["messages"])
        per = [f"메시지{j + 1} {mode_rate([r['messages'][j] if j < len(r['messages']) else None for r in runs]):.0%}"
               for j in range(n)]
        lines.append(f"- 메시지 전달 판정 같은 비율: {' · '.join(per)}")
    warn = sorted({w for r in runs for w in r["warnings"]})
    if warn:
        lines.append(f"- 경고: {' / '.join(warn)}")
    lines.append(f"- 회차당 시간(초): {', '.join(str(r['sec']) for r in runs)}")
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("sessions", nargs="+")
    ap.add_argument("--runs", type=int, default=3, help="다시 채점할 횟수 (기본 3)")
    ap.add_argument("--out", default=str(ROOT / "docs" / "재평가안정성_결과.md"))
    ap.add_argument("--allow-external", action="store_true", help="ollama가 아닌 LLM 허용 (가상 자료일 때만)")
    a = ap.parse_args()
    if llm.PROVIDER != "ollama" and not a.allow_external:
        sys.exit(f"LLM_PROVIDER={llm.PROVIDER}: 실제 발표 자료는 외부로 보내지 않음. 가상 자료면 --allow-external")
    labels = {k: v["label"] for k, v in pipeline.load_rubric()["items"].items()}
    out = [f"# 재평가 안정성 결과 ({time.strftime('%Y-%m-%d %H:%M')})", "",
           f"- LLM: {llm.PROVIDER} {llm.LLM_MODEL}, 다수결 {llm.VOTES}회, 시드 {llm.SEED}(LLM_SEED, 구현기록 98), 회차 {a.runs}번. 전사·감지·소리 측정은 저장된 값 그대로",
           "- 판정: 항목 점수 폭 0 안정 / 1점 이하 주의 / 1점 초과 불안정, 총점 폭 0.3 이하 안정 (기준 근거 기록 없음, tools/retest.py)",
           ""]
    OUT_RAW.mkdir(parents=True, exist_ok=True)
    for sid in a.sessions:
        report = json.loads((SESS / sid / "report.json").read_text())
        project = load_project(report.get("project_id"))
        runs = []
        for i in range(a.runs):
            print(f"[{sid}] {i + 1}/{a.runs}", flush=True)
            runs.append(one_run(copy.deepcopy(report), project, lambda m: None))
        (OUT_RAW / f"{sid}.json").write_text(json.dumps({"provider": llm.PROVIDER, "model": llm.LLM_MODEL,
                                                         "runs": runs}, ensure_ascii=False, indent=1))
        block = summarize(sid, report, runs, labels)
        print("\n".join(block), flush=True)
        out += block + [""]
    Path(a.out).write_text("\n".join(out) + "\n")
    print("저장:", a.out)


if __name__ == "__main__":
    main()
