"""평가 기준값 근거표를 만든다 → docs/기준값_근거표.md (구현기록 79)

쓰는 법: python tools/basis_table.py
왜: 기준값의 근거가 rubric.json(점수 항목 basis, motion_rules._basis, segments_basis, realtime.alerts[].basis)과
    코드 주석(analysis/habits.py·impressions.py의 RULES)에 흩어져 있어 한눈에 볼 표가 없었다.
    원본은 그대로 두고(값과 근거를 같은 곳에서 고치게) 이 도구가 모아서 표로 만든다 — 기준값을 바꾸면 다시 돌린다
근거 등급(맨 앞 대괄호): [연구] 문헌 / [실영상] 녹화 가이드로 문제를 넣은 실제 영상 9개 / [정답 초안] Claude가 장면을 보고 단
    정답 초안(사람 확인 전, docs/정답초안_1117.md) / [설계값]·[처음 정한 값] 근거 없음. 점수 항목은 basis 글에 "근거 없음"이 있으면 근거 없음
"""
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def grade(text):
    m = re.match(r"\[([^\]]+)\]", text or "")
    if m:
        g = m.group(1)
        return "출처만" if g.startswith("출처") else g
    return "근거 없음" if (not text or "근거 없음" in text) else "연구"


def code_rules(path):
    """RULES = { "key": 값, # 설명 } 의 값과 같은 줄·이어진 줄 주석을 읽는다."""
    out, cur = [], None
    for ln in (ROOT / path).read_text(encoding="utf-8").splitlines():
        m = re.match(r'\s*"(\w+)":\s*([^,]+),\s*#\s*(.*)', ln)
        if m:
            cur = [m.group(1), m.group(2).strip(), m.group(3).strip()]
            out.append(cur)
        elif cur and re.match(r"\s+#\s*(.*)", ln) and not ln.strip().startswith('"'):
            cur[2] += " " + re.match(r"\s+#\s*(.*)", ln).group(1)
        elif ln.strip().startswith("}"):
            cur = None
    return out


def esc(s):
    return str(s).replace("|", "/").replace("\n", " ")


def main():
    r = json.loads((ROOT / "rubric.json").read_text(encoding="utf-8"))
    rows_all = []
    lines = [f"# 평가 기준값 근거표 (기준표 v{r['version']})", "",
             "`tools/basis_table.py`가 rubric.json과 코드 주석에서 만든 표다(손으로 고치지 않는다). 근거 등급: "
             "[연구] 문헌 · [실영상] 녹화 가이드로 문제를 넣은 실제 영상 9개 · [실영상 확장] 실영상 9개 + 녹화 6편·긴 영상 등 우리 녹화(19편) · [정답 초안] Claude가 장면을 보고 단 정답(사람 확인 전) · "
             "[설계값]·[처음 정한 값]·근거 없음 = 근거가 아직 없음(사람 채점·촬영 정답으로 맞출 대상)", ""]

    sec = ["## 1. 점수 항목 (항목 점수 = 아래 지표의 가중 평균)", "", "| 항목 | 지표 | 비중 | 점수 매기는 법 | 근거 | 등급 |", "|---|---|---|---|---|---|"]
    for k, it in r["items"].items():
        for p in it.get("parts", []):
            how = (f"{p['type']} " + (f"이상 {p.get('ideal')} ±{p.get('tol')}" if p["type"] == "range"
                   else f"1점 {p.get('x1')} · 5점 {p.get('x5')}" if "x1" in p else ""))
            g = grade(p.get("basis", ""))  # 맨 앞 [등급] 꼬리표를 읽음(#351 승민 님: 우리 영상 근거가 "연구"로 분류되던 것)
            rows_all.append(("점수 항목", g))
            sec.append(f"| {esc(it.get('label', k))} | `{p['metric']}` | {p.get('weight')} | {esc(how)} | {esc(p.get('basis', ''))} | {g} |")
    blocks = [sec]

    sec = ["", "## 2. 판정 규칙 (몸·얼굴, `motion_rules`)", "", "| 값 | 기준 | 근거 | 등급 |", "|---|---|---|---|"]
    for k, v in r["motion_rules"].items():
        if k.startswith("_"):
            continue
        b = r["motion_rules"].get("_basis", {}).get(k, "")
        rows_all.append(("판정 규칙", grade(b)))
        sec.append(f"| `{k}` | {v} | {esc(b)} | {grade(b)} |")
    blocks.append(sec)

    sec = ["", "## 3. 구간 지적 (10초 창, `segments`)", "", "| 값 | 기준 | 근거 | 등급 |", "|---|---|---|---|"]
    for k, v in r["segments"].items():
        if isinstance(v, bool):
            continue  # 켜고 끄는 스위치(filler_sound_all 등)는 기준값이 아님(#351 승민 님)
        b = r.get("segments_basis", {}).get(k, "")
        rows_all.append(("구간 지적", grade(b)))
        sec.append(f"| `{k}` | {v} | {esc(b)} | {grade(b)} |")
    blocks.append(sec)

    sec = ["", "## 4. 실시간 알림 (`realtime`)", "", "| 알림 | 조건 | 근거 | 등급 |", "|---|---|---|---|"]
    for a in r["realtime"]["alerts"]:
        b = a.get("basis", "")
        rows_all.append(("실시간 알림", grade(b)))
        sec.append(f"| {esc(a['message'])} | `{a['metric']}` {a['op']} {a['value']} | {esc(b)} | {grade(b)} |")
    blocks.append(sec)

    for title, path in (("5. 말버릇 (`analysis/habits.py` RULES, 점수 밖)", "analysis/habits.py"),
                        ("6. 청중 인상 (`analysis/impressions.py` RULES, 점수 밖)", "analysis/impressions.py")):
        sec = ["", f"## {title}", "", "| 값 | 기준 | 설명·근거 | 등급 |", "|---|---|---|---|"]
        for k, v, c in code_rules(path):
            g = "연구" if re.search(r"(19|20)\d\d", c) else "설계값"
            rows_all.append((title[3:6], g))
            sec.append(f"| `{k}` | {esc(v)} | {esc(c)} | {g} |")
        blocks.append(sec)

    cnt = Counter(g for _, g in rows_all)
    lines += [f"**합계 {len(rows_all)}개:** " + " · ".join(f"{g} {n}" for g, n in cnt.most_common()), ""]
    for b in blocks:
        lines += b
    lines += ["", "말버릇·인상의 등급은 설명에 연도가 붙은 문헌이 있으면 연구, 없으면 설계값으로 자동 분류했다(방향만 문헌, 숫자는 설계값인 것도 연구로 나옴)."]
    (ROOT / "docs" / "기준값_근거표.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"docs/기준값_근거표.md — {len(rows_all)}개:", dict(cnt))


if __name__ == "__main__":
    main()
