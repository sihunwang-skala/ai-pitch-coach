"""[E2] T2 위험-범위 곡선: 확신이 낮은 칸부터 보류할 때, 남은(말한) 칸의 정확도가 어떻게 오르는지 잰다.

왜: "모르면 말하지 않는다"가 쓸모 있으려면 ① 확신 낮은 칸에 틀린 칸이 몰려 있어야 하고 ② 보류 비율이 작아야 한다.
    이 둘을 숫자 하나가 아니라 곡선(보류 비율 → 남은 칸 정확도)으로 보여 준다 — 선택적 판정에서 쓰는 위험-범위(risk-coverage) 곡선.
입력: judge_messages 결과를 담은 json 여러 개(각 파일의 result.checks, confidence 칸 필요) + 정답 표 json
      정답 표 모양: {"<파일 이름에 들어 있는 낱말>": {"M1": "전달", ...}, ...}  예: {"10분": {...}, "20분": {...}}
출력: 표(보류 비율, 남은 칸 수, 정확도, 잘못 전달 수, 빠뜨림 수) + 등급별 정확도, --svg 를 주면 그림 1장(설치 없이)
판정 기준: 맞음 = level이 정답과 같음. 잘못 전달 = 정답이 전달이 아닌데 전달 / 빠뜨림 = 정답이 전달인데 전달 아님
쓰는 법: python tools/abstain_curve.py --truth truth.json raw/*.json [--svg curve.svg]
"""
import argparse
import json
import os
import sys


def load(files, truth):
    rows = []
    for f in files:
        key = next((k for k in truth if k in os.path.basename(f)), None)
        if key is None:
            print("정답 없음, 건너뜀:", f, file=sys.stderr)
            continue
        d = json.load(open(f, encoding="utf-8"))
        res = d.get("result", d)
        for c in res.get("checks", []):
            if c["id"] not in truth[key] or "confidence" not in c:
                continue
            rows.append({"file": os.path.basename(f), "id": c["id"], "got": c["level"], "truth": truth[key][c["id"]],
                         "score": c["confidence"]["score"], "grade": c["confidence"]["level"],
                         "reasons": c["confidence"]["reasons"]})
    return rows


def stats(rows):
    n = len(rows)
    ok = sum(r["got"] == r["truth"] for r in rows)
    fd = sum(r["got"] == "전달" and r["truth"] != "전달" for r in rows)
    miss = sum(r["got"] != "전달" and r["truth"] == "전달" for r in rows)
    return n, ok, fd, miss


def curve(rows):
    """확신 낮은 칸부터 하나씩 보류(같은 점수는 한꺼번에) → [(보류 비율, 남은 수, 정확도, 잘못 전달, 빠뜨림, 기준 점수)]"""
    order = sorted(rows, key=lambda r: r["score"])
    cuts = sorted({r["score"] for r in rows})
    out = [(0.0, *stats(rows), None)]
    for s in cuts:
        kept = [r for r in order if r["score"] > s]
        out.append((1 - len(kept) / len(rows), *stats(kept), s))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--truth", required=True)
    ap.add_argument("--svg")
    a = ap.parse_args()
    rows = load(a.files, json.load(open(a.truth, encoding="utf-8")))
    if not rows:
        sys.exit("confidence 칸이 있는 판정이 없음")
    print(f"칸 {len(rows)}개")
    print("보류 비율 | 남은 칸 | 정확도 | 잘못 전달 | 빠뜨림 | 이 점수 이하 보류")
    pts = []
    for cov_out, n, ok, fd, miss, s in curve(rows):
        acc = ok / n if n else float("nan")
        pts.append((cov_out, acc))
        print(f"{cov_out:7.0%} | {n:5d} | {acc:6.1%} | {fd:7d} | {miss:5d} | {'' if s is None else s}")
    print("\n등급별: 등급 | 칸 | 맞음")
    for g in ("상", "중", "하"):
        sub = [r for r in rows if r["grade"] == g]
        if sub:
            print(f"{g} | {len(sub)} | {sum(r['got'] == r['truth'] for r in sub)}/{len(sub)}")
    print("\n틀린 칸(등급 · 이유):")
    for r in rows:
        if r["got"] != r["truth"]:
            print(f"  {r['file']} {r['id']} 정답 {r['truth']} → {r['got']} · {r['grade']}({r['score']}) {r['reasons']}")
    if a.svg:
        open(a.svg, "w", encoding="utf-8").write(svg(pts))
        print("그림:", a.svg)


def svg(pts, w=460, h=300, pad=48):
    """설치 없이 그리는 계단 곡선(SVG). x = 보류 비율 0~100%, y = 말한 칸 정확도 50~100%"""
    pts = [(x, y) for x, y in pts if y == y]  # 남은 칸 0(nan) 제외
    X = lambda x: pad + x * (w - pad - 16)  # noqa: E731
    Y = lambda y: h - pad + 8 - (max(y, .5) - .5) / .5 * (h - pad - 24)  # noqa: E731
    path, prev = [], None
    for x, y in pts:
        if prev:
            path.append(f"L{X(x):.1f},{Y(prev[1]):.1f}")
        path.append(f"{'M' if not prev else 'L'}{X(x):.1f},{Y(y):.1f}")
        prev = (x, y)
    grid = "".join(f'<line x1="{pad}" x2="{w-16}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#ddd"/>'
                   f'<text x="{pad-6}" y="{Y(v)+4:.1f}" font-size="11" text-anchor="end">{int(v*100)}%</text>'
                   for v in (.5, .6, .7, .8, .9, 1.0))
    xt = "".join(f'<text x="{X(v):.1f}" y="{h-pad+24}" font-size="11" text-anchor="middle">{int(v*100)}%</text>'
                 for v in (0, .25, .5, .75, 1.0))
    dots = "".join(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="3" fill="#2a6fdb"/>' for x, y in pts)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" font-family="sans-serif">'
            f'<rect width="100%" height="100%" fill="#fff"/>{grid}{xt}'
            f'<path d="{" ".join(path)}" fill="none" stroke="#2a6fdb" stroke-width="2"/>{dots}'
            f'<text x="{w/2}" y="16" font-size="13" text-anchor="middle">모르면 말하지 않는 판정 — 위험-범위 곡선</text>'
            f'<text x="{w/2}" y="{h-6}" font-size="11" text-anchor="middle">보류한 칸 비율</text>'
            f'<text x="12" y="{h/2}" font-size="11" transform="rotate(-90 12 {h/2})" text-anchor="middle">말한 칸 정확도</text></svg>')

if __name__ == "__main__":
    main()
