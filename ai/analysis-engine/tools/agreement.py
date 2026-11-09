"""AI 점수와 사람(팀원·전문가) 독립 채점의 일치도를 계산한다. 주제 기능 5.

읽는 것
- data/sessions/<id>/report.json            AI 리포트 (점수, 측정값, 구간 지적)
- data/sessions/<id>/ratings/<채점자>.json   채점 화면(web/rate.html)에서 제출한 점수·시점 메모
- --csv 파일 (선택)                          화면 대신 스프레드시트로 채점한 경우.
                                             열: session_id,rater,speech_rate,delivery,confidence,tone_manner,structure

계산하는 것
1. 사람끼리 일치도: 짝별 평균 차이, 1점 이내 비율, Krippendorff α(구간 척도). 이게 낮으면 AI와 비교하기 전에 기준표 설명부터 맞춘다.
2. AI vs 사람 평균: 평균 절대 오차(MAE), 치우침(AI−사람), 1점 이내 비율, 반올림 일치율, 순위 상관(Spearman, 5건 이상).
   규칙 점수만 / LLM ±1 조정 후를 따로 계산해서 LLM 조정이 도움이 됐는지 본다.
3. 기준표 수정 전후 (--rubric 새파일): 저장된 측정값으로 규칙 점수를 다시 계산해 MAE를 비교한다. 분석을 다시 돌리지 않는다.
4. 시점 메모 대조: 사람 메모(±5초)와 AI 구간 지적을 맞대 일치 / 판단 반대 / AI 놓침 / AI만 지적으로 센다.
5. LLM 숫자 대조: 코칭 문장 속 숫자가 측정값과 안 맞아 표시된 건수.

사용
  .venv/bin/python tools/agreement.py                         # 결과를 화면과 docs/agreement_결과.md에
  .venv/bin/python tools/agreement.py --rubric rubric_v0.2.json  # 기준표 수정 전후 비교
  .venv/bin/python tools/agreement.py --template ratings.csv  # 스프레드시트 채점용 빈 양식
"""
import argparse
import csv
import itertools
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from analysis import scoring  # noqa: E402

ITEMS = list(json.loads((ROOT / "rubric.json").read_text())["items"])  # v0.3부터 구성·메시지 포함
WINDOW = 5.0  # 시점 메모와 AI 구간을 같은 장면으로 보는 여유(초)


def load(data: Path, csv_path: Path | None):
    sessions, ratings = {}, {}
    for d in sorted(data.iterdir()):
        rp = d / "report.json"
        if not rp.exists():
            continue
        sessions[d.name] = json.loads(rp.read_text())
        for f in sorted((d / "ratings").glob("*.json")) if (d / "ratings").exists() else []:
            ratings.setdefault(d.name, {})[f.stem] = json.loads(f.read_text())
    if csv_path:
        with open(csv_path, newline="", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                scores = {k: int(row[k]) for k in ITEMS if (row.get(k) or "").strip()}
                if not row.get("session_id") or not scores:
                    continue
                ratings.setdefault(row["session_id"], {})[row["rater"]] = {
                    "rater": row["rater"], "scores": scores, "notes": []}
    return sessions, ratings


def human(rs, k):
    """그 항목을 채점한 사람 점수만 (이전 기준표로 채점한 것은 구성·메시지가 없다)."""
    return [r["scores"][k] for r in rs.values() if k in r["scores"]]


def ai(report, k, key="score"):
    return report["items"].get(k, {}).get(key)


def spearman(x, y):
    if len(x) < 5 or np.std(x) == 0 or np.std(y) == 0:
        return None
    rank = lambda a: np.argsort(np.argsort(a, kind="stable"), kind="stable").astype(float)

    def avg_rank(a):
        a = np.asarray(a, float)
        r = rank(a)
        for v in np.unique(a):  # 동점은 평균 순위
            r[a == v] = r[a == v].mean()
        return r
    return float(np.corrcoef(avg_rank(x), avg_rank(y))[0, 1])


def kripp_alpha_interval(units):
    """units: [[채점자들 점수], ...] 결측 허용. 2명 이상 채점한 단위만 쓴다."""
    units = [u for u in units if len(u) >= 2]
    vals = [v for u in units for v in u]
    n = len(vals)
    if n < 4:
        return None
    do = sum(sum((a - b) ** 2 for a, b in itertools.permutations(u, 2)) / (len(u) - 1) for u in units) / n
    de = sum((a - b) ** 2 for a, b in itertools.permutations(vals, 2)) / (n * (n - 1))
    return None if de == 0 else 1 - do / de


def ai_vs_human(pairs):
    """pairs: [(ai, human_mean)]"""
    if not pairs:
        return None
    a = np.array([p[0] for p in pairs], float)
    h = np.array([p[1] for p in pairs], float)
    d = a - h
    return {"n": len(pairs), "mae": float(np.mean(np.abs(d))), "bias": float(np.mean(d)),
            "within1": float(np.mean(np.abs(d) <= 1.0)),
            "exact": float(np.mean(np.round(a) == np.round(h))), "spearman": spearman(a, h)}


def note_match(report, notes):
    """사람 메모 하나하나를 AI 구간 지적과 맞댄다."""
    res = {"일치": 0, "판단 반대": 0, "AI 놓침": 0, "AI만 지적": 0}
    examples = {k: [] for k in res}
    finds = report.get("findings", [])
    used = set()
    for n in notes:
        near = [(i, f) for i, f in enumerate(finds)
                if f["item"] == n["item"] and f["start"] - WINDOW <= n["t"] <= f["end"] + WINDOW]
        ai_type = {"good": "good", "improve": "bad"}
        if any(ai_type[f["type"]] == n["tag"] for _, f in near):
            k = "일치"
            used.update(i for i, f in near if ai_type[f["type"]] == n["tag"])
        elif near:
            k = "판단 반대"
            used.update(i for i, _ in near)
        else:
            k = "AI 놓침"
        res[k] += 1
        examples[k].append(f"{n['t']:.0f}초 {n['item']} {n['tag']}: {n['text']}")
    for i, f in enumerate(finds):
        if i not in used:
            res["AI만 지적"] += 1
            examples["AI만 지적"].append(f"{f['start']:.0f}~{f['end']:.0f}초 {f['item']} {f['type']}: {f['text']}")
    return res, examples


def rescore(report, rubric):
    metrics = {k: v["value"] for k, v in report["metrics"].items()}
    rubric = scoring.apply_context(rubric, report.get("context"))  # 리허설 때 고른 상황을 그대로 적용
    return {k: v["rule_score"] for k, v in scoring.score_items(metrics, rubric).items()}


def f2(v, pct=False):
    if v is None:
        return "–"
    return f"{v * 100:.0f}%" if pct else f"{v:.2f}"


def compute(sessions, ratings, new_rubric=None, splits=None):
    """검증 결과 화면(web/verify.html)용: main()과 같은 계산을 JSON으로 돌려준다.
    splits: {세션 id: "보정" | "검증" | None}. 나누어 두면 묶음별 숫자도 낸다."""
    labels = {k: v["label"] for k, v in json.loads((ROOT / "rubric.json").read_text())["items"].items()}
    rated = {sid: rs for sid, rs in ratings.items() if sid in sessions and rs}
    splits = splits or {}
    res = {"sessions": len(sessions), "rated": len(rated), "ratings": sum(len(r) for r in rated.values()),
           "raters": sorted({k for r in rated.values() for k in r}), "items": ITEMS, "labels": labels}

    human_rows = []
    for k in ITEMS:
        units = [u for u in (human(rs, k) for rs in rated.values()) if len(u) >= 2]
        diffs = [abs(a - b) for u in units for a, b in itertools.combinations(u, 2)]
        human_rows.append({"item": k, "label": labels.get(k, k), "units": len(units),
                           "mean_diff": float(np.mean(diffs)) if diffs else None,
                           "within1": float(np.mean([d <= 1 for d in diffs])) if diffs else None,
                           "alpha": kripp_alpha_interval(units)})
    res["human"] = human_rows

    def ai_rows(sids):
        rows = []
        for k in ITEMS:
            for kind, key in (("규칙만", "rule_score"), ("LLM 조정 후", "score")):
                pairs = [(ai(sessions[sid], k, key), float(np.mean(human(rated[sid], k))))
                         for sid in sids if ai(sessions[sid], k, key) is not None and human(rated[sid], k)]
                s = ai_vs_human(pairs)
                if s:
                    rows.append({"item": k, "label": labels.get(k, k), "kind": kind, **s})
        allp = [(ai(sessions[sid], k), float(np.mean(human(rated[sid], k))))
                for sid in sids for k in ITEMS if ai(sessions[sid], k) is not None and human(rated[sid], k)]
        return rows, ai_vs_human(allp)

    res["ai"], res["total"] = ai_rows(list(rated))
    res["by_split"] = {}
    for name in ("보정", "검증"):
        sids = [sid for sid in rated if splits.get(sid) == name]
        if sids:
            rows, tot = ai_rows(sids)
            res["by_split"][name] = {"n": len(sids), "rows": rows, "total": tot}

    big = []
    for sid, rs in rated.items():
        for k in ITEMS:
            a = ai(sessions[sid], k)
            if a is None or not human(rs, k):
                continue
            h = float(np.mean(human(rs, k)))
            if abs(a - h) >= 1.5:
                big.append({"id": sid, "title": sessions[sid]["title"], "item": k, "label": labels.get(k, k), "ai": a,
                            "human": round(h, 2), "parts": [f"{p['label']} {p['value_text']}" for p in sessions[sid]["items"][k]["parts"]],
                            "reasons": [r.get("reasons", {}).get(k, "") for r in rs.values() if r.get("reasons", {}).get(k)]})
    res["big"] = big

    if new_rubric:
        rows = []
        for k in ITEMS + ["전체"]:
            before, after = [], []
            for sid, rs in rated.items():
                ns = rescore(sessions[sid], new_rubric)
                for kk in (ITEMS if k == "전체" else [k]):
                    hs = human(rs, kk)
                    b, a = ai(sessions[sid], kk, "rule_score"), ns.get(kk)
                    if b is not None and a is not None and hs:
                        h = float(np.mean(hs))
                        before.append((b, h))
                        after.append((a, h))
            sb, sa = ai_vs_human(before), ai_vs_human(after)
            if sb:
                rows.append({"item": k, "label": labels.get(k, k), "n": sb["n"], "before": sb, "after": sa})
        res["before_after"] = {"version": new_rubric.get("version"), "rows": rows}

    tot_m = {"일치": 0, "판단 반대": 0, "AI 놓침": 0, "AI만 지적": 0}
    for sid, rs in rated.items():
        notes = [n for r in rs.values() for n in r.get("notes", [])]
        if notes:
            r, _ = note_match(sessions[sid], notes)
            for k in tot_m:
                tot_m[k] += r[k]
    res["notes"] = tot_m
    llm_reports = [r for r in sessions.values() if r["models"].get("llm")]
    res["llm_numbers"] = {"reports": len(llm_reports), "bad": sum(len(r.get("number_check", [])) for r in llm_reports)}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data" / "sessions"))
    ap.add_argument("--csv")
    ap.add_argument("--rubric", help="수정한 기준표: 저장된 측정값으로 다시 채점해 전후 비교")
    ap.add_argument("--out", default=str(ROOT / "docs" / "agreement_결과.md"))
    ap.add_argument("--template", help="스프레드시트 채점 양식 CSV를 만들고 끝낸다")
    args = ap.parse_args()

    sessions, ratings = load(Path(args.data), Path(args.csv) if args.csv else None)

    if args.template:
        with open(args.template, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["session_id", "title", "rater"] + ITEMS + ["memo"])
            for sid, r in sessions.items():
                w.writerow([sid, r["title"], ""] + [""] * len(ITEMS) + [""])
        print(f"{args.template}: 세션 {len(sessions)}개. rater 칸에 이름, 항목 칸에 1~5를 채우세요 (AI 점수는 넣지 않음)")
        return

    rated = {sid: rs for sid, rs in ratings.items() if sid in sessions and rs}
    L = []  # 마크다운 줄
    out = lambda s="": (L.append(s), print(s))
    labels = {k: v["label"] for k, v in json.loads((ROOT / "rubric.json").read_text())["items"].items()}

    out(f"# AI–사람 채점 일치도 ({datetime.now():%Y-%m-%d %H:%M})")
    out()
    n_rat = sum(len(r) for r in rated.values())
    raters = sorted({k for r in rated.values() for k in r})
    out(f"- 분석된 리허설 {len(sessions)}개 중 채점된 것 {len(rated)}개, 채점 {n_rat}건, 채점자 {len(raters)}명 ({', '.join(raters) or '없음'})")
    if not rated:
        out("- 채점이 아직 없습니다. web/rate.html에서 채점하거나 --template로 양식을 만드세요.")
        Path(args.out).write_text("\n".join(L))
        return
    out("- 점수는 1~5. MAE는 평균 절대 오차(작을수록 좋음), 치우침은 AI−사람(+면 AI가 후함)")
    out()

    # 1. 사람끼리
    out("## 1. 사람끼리 일치도 (2명 이상 채점한 리허설)")
    out()
    out("| 항목 | 리허설 수 | 짝별 평균 차이 | 1점 이내 | Krippendorff α |")
    out("|---|---|---|---|---|")
    for k in ITEMS:
        units = [u for u in (human(rs, k) for rs in rated.values()) if len(u) >= 2]
        diffs = [abs(a - b) for u in units for a, b in itertools.combinations(u, 2)]
        al = kripp_alpha_interval(units)
        out(f"| {labels.get(k, k)} | {len(units)} | {f2(np.mean(diffs) if diffs else None)} | "
            f"{f2(np.mean([d <= 1 for d in diffs]) if diffs else None, True)} | {f2(al)} |")
    out()
    out("α 해석: 0.8 이상이면 믿을 만함, 0.67~0.8은 잠정적으로 사용, 그 아래면 기준표 설명(anchors)부터 맞춘다. 표본이 적으면 α는 크게 흔들린다.")
    out()

    # 2. AI vs 사람
    out("## 2. AI vs 사람 평균")
    out()
    out("| 항목 | 점수 | n | MAE | 치우침 | 1점 이내 | 반올림 일치 | 순위 상관 |")
    out("|---|---|---|---|---|---|---|---|")
    summary = {}
    for k in ITEMS:
        for kind, key in (("규칙만", "rule_score"), ("LLM 조정 후", "score")):
            pairs = []
            for sid, rs in rated.items():
                a, h = ai(sessions[sid], k, key), human(rs, k)
                if a is not None and h:
                    pairs.append((a, float(np.mean(h))))
            s = ai_vs_human(pairs)
            summary[(k, kind)] = s
            if s:
                out(f"| {labels.get(k, k)} | {kind} | {s['n']} | {f2(s['mae'])} | {s['bias']:+.2f} | "
                    f"{f2(s['within1'], True)} | {f2(s['exact'], True)} | {f2(s['spearman'])} |")
    allp = [(ai(sessions[sid], k), float(np.mean(human(rs, k))))
            for sid, rs in rated.items() for k in ITEMS if ai(sessions[sid], k) is not None and human(rs, k)]
    tot = ai_vs_human(allp)
    if tot:
        out(f"| **전체** | LLM 조정 후 | {tot['n']} | **{f2(tot['mae'])}** | {tot['bias']:+.2f} | **{f2(tot['within1'], True)}** | {f2(tot['exact'], True)} | {f2(tot['spearman'])} |")
    out()

    out("### 차이가 큰 경우 (1.5점 이상) — 기준표를 고칠 후보")
    out()
    big = []
    for sid, rs in rated.items():
        for k in ITEMS:
            a = ai(sessions[sid], k)
            if a is None or not human(rs, k):
                continue
            h = float(np.mean(human(rs, k)))
            if abs(a - h) >= 1.5:
                parts = ", ".join(f"{p['label']} {p['value_text']}({p['score'] if p['score'] is not None else '–'})"
                                  for p in sessions[sid]["items"][k]["parts"])
                reasons = " / ".join(r.get("reasons", {}).get(k, "") for r in rs.values() if r.get("reasons", {}).get(k))
                big.append(f"- {sessions[sid]['title']} ({sid}) **{labels.get(k, k)}**: AI {a} vs 사람 {h:.1f}. 측정값: {parts}"
                           + (f". 사람 이유: {reasons}" if reasons else ""))
    for b in big or ["- 없음"]:
        out(b)
    out()

    # 3. 기준표 전후
    if args.rubric:
        new = json.loads(Path(args.rubric).read_text())
        out(f"## 3. 기준표 수정 전후 (규칙 점수 기준, 새 기준표 v{new.get('version')})")
        out()
        out("| 항목 | n | 수정 전 MAE | 수정 후 MAE | 수정 전 1점 이내 | 수정 후 1점 이내 |")
        out("|---|---|---|---|---|---|")
        for k in ITEMS + ["전체"]:
            before, after = [], []
            for sid, rs in rated.items():
                new_scores = rescore(sessions[sid], new)
                for kk in (ITEMS if k == "전체" else [k]):
                    hs = human(rs, kk)
                    b, a = ai(sessions[sid], kk, "rule_score"), new_scores.get(kk)
                    if b is not None and a is not None and hs:
                        h = float(np.mean(hs))
                        before.append((b, h))
                        after.append((a, h))
            sb, sa = ai_vs_human(before), ai_vs_human(after)
            if sb:
                out(f"| {labels.get(k, k)} | {sb['n']} | {f2(sb['mae'])} | {f2(sa['mae'])} | {f2(sb['within1'], True)} | {f2(sa['within1'], True)} |")
        out()
        out("주의: 같은 채점 데이터로 기준표를 맞추고 같은 데이터로 평가하면 좋아 보이기 마련이다. 보정용과 검증용 리허설을 나눠서 검증용 숫자를 보고한다.")
        out()

    # 4. 시점 메모
    out(f"## 4. 시점 메모 대조 (±{WINDOW:.0f}초, 같은 항목)")
    out()
    tot_m = {"일치": 0, "판단 반대": 0, "AI 놓침": 0, "AI만 지적": 0}
    ex_all = {k: [] for k in tot_m}
    for sid, rs in rated.items():
        notes = [n for r in rs.values() for n in r.get("notes", [])]
        if not notes:
            continue
        res, ex = note_match(sessions[sid], notes)
        for k in tot_m:
            tot_m[k] += res[k]
            ex_all[k] += [f"{sessions[sid]['title']}: {e}" for e in ex[k][:3]]
    if sum(tot_m.values()):
        out("| 일치 | 판단 반대 | AI 놓침 | AI만 지적 |")
        out("|---|---|---|---|")
        out(f"| {tot_m['일치']} | {tot_m['판단 반대']} | {tot_m['AI 놓침']} | {tot_m['AI만 지적']} |")
        out()
        for k in ("판단 반대", "AI 놓침"):
            if ex_all[k]:
                out(f"{k} 예시:")
                for e in ex_all[k][:6]:
                    out(f"- {e}")
                out()
    else:
        out("- 메모 없음")
        out()

    # 5. LLM 숫자
    out("## 5. LLM 코칭 문장 숫자 대조")
    out()
    llm_reports = [r for r in sessions.values() if r["models"].get("llm")]
    bad = sum(len(r.get("number_check", [])) for r in llm_reports)
    out(f"- LLM 코칭이 있는 리포트 {len(llm_reports)}개에서 측정값과 안 맞는 숫자가 들어간 문장 {bad}건 (리포트에는 '숫자 확인 안 됨'으로 표시됨)")

    Path(args.out).parent.mkdir(exist_ok=True)
    Path(args.out).write_text("\n".join(L) + "\n")
    print(f"\n저장: {args.out}")


if __name__ == "__main__":
    main()
