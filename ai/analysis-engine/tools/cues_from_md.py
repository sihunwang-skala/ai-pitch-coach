"""긴 영상 촬영 큐시트(07_리허설_대본/긴영상_촬영의 md)를 큐시트 화면(web/cuesheet.html)이 읽는 JSON으로 바꾼다.

쓰는 법: python tools/cues_from_md.py [긴영상_촬영 폴더] [출력 json]
  기본값: ../07_리허설_대본/긴영상_촬영 → web/cues/긴영상.json
읽는 것:
  - 1_화면_큐시트.md, 2_소리_큐시트.md: "## ① 화면 — 전반: …" 제목 아래 표(시각 | 구분 | 구간 | 발표자 | 진행자·보조 | 적을 것 | 실제 시각)
    → 녹화 하나 = {id, title, cues:[{id, kind, name, start, end, presenter, staff, record}]}. 시각은 초(계획값)
  - 3_내용_촬영대본.md: 시각이 정해져 있지 않고, 대본 속 **【번호】** 표시가 일부러 하는 실수의 자리다
    → 표시를 나오는 순서대로 {id, kind: "실수", name, slide, start: null}로. 같은 번호가 두 번 나오면 #2를 붙인다.
      발표(③-1)와 질의응답 Q1~Q5(③-2)를 두 녹화로 나눈다(발표 영상 최대 15분, 결정기록 27)
왜(구현기록 70): 진행자가 종이에 손으로 적던 "실제 시각"과 정답(손짓 종류·다른 사람·박수)을 화면 버튼으로 바로 시각과 함께 남기려고.
  큐시트 md가 바뀌면 이 도구를 다시 돌린다(md가 원본, JSON은 만든 것)
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "07_리허설_대본" / "긴영상_촬영"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "web" / "cues" / "긴영상.json"


def sec(s):
    """'12:35' → 755초."""
    m, s2 = s.strip().split(":")
    return int(m) * 60 + int(s2)


def strip_md(s):
    """표 칸의 **굵게** 표시를 뺀다."""
    return re.sub(r"\*\*", "", s).strip()


def tables(md_path, prefix):
    """큐시트 md의 녹화별 표를 읽는다. prefix: '1'(화면) 또는 '2'(소리) → 녹화 id '1a'·'1b'"""
    text = md_path.read_text(encoding="utf-8")
    out = []
    # "## ① 화면 — 전반: …" 제목마다 그 아래 첫 표를 읽는다
    parts = re.split(r"^## ", text, flags=re.M)
    half = 0
    for part in parts:
        head = part.splitlines()[0] if part else ""
        if "전반" not in head and "후반" not in head:
            continue
        rows = [ln for ln in part.splitlines() if ln.startswith("| ") and not ln.startswith("| 시각") and not ln.startswith("|---")]
        cues = []
        for k, ln in enumerate(rows):
            c = [x.strip() for x in ln.strip().strip("|").split("|")]
            if len(c) < 6 or "~" not in c[0]:
                continue
            a, b = c[0].split("~")
            kind = strip_md(c[1])
            cid = kind if kind not in ("시작", "깨끗", "준비", "끝") else f"{kind}{k}"
            cues.append({"id": cid, "kind": "조건" if kind not in ("시작", "깨끗", "준비", "끝") else kind,
                         "name": strip_md(c[2]) or kind, "start": sec(a), "end": sec(b),
                         "presenter": strip_md(c[3]), "staff": strip_md(c[4]), "record": strip_md(c[5])})
        # 녹화 id: "① 화면 — 전반 1/2: …" → 1a1, "후반" → 1b, 번호가 없으면(한 녹화) 1a (15분으로 나눈 뒤, 결정기록 27)
        m = re.search(r"(전반|후반)(?: (\d+)/\d+)?", head)
        out.append({"id": f"{prefix}{'a' if m.group(1) == '전반' else 'b'}{m.group(2) or ''}", "title": head.strip(), "cues": cues})
    return out


def content_script(md_path):
    """③ 내용 촬영 대본의 【번호】 표시를 순서대로 큐로 만든다(계획 시각 없음)."""
    text = md_path.read_text(encoding="utf-8")
    cues, seen, slide = [], {}, None
    cues.append({"id": "시작", "kind": "시작", "name": "박수 세 번 → 바로 발표 시작", "start": 0, "end": None,
                 "presenter": "", "staff": "박수 시각", "record": "박수 시각"})
    for ln in text.splitlines():
        m = re.match(r"^### \[(슬라이드 \d+)[^\]]*\]", ln)
        if m:
            slide = m.group(1)
        for mid in re.finditer(r"【([^】]+)】\**\s*([^·\n]*)", ln):
            if mid.group(1) == "번호":  # 머리말의 설명 문장
                continue
            base = mid.group(1)
            seen[base] = seen.get(base, 0) + 1
            cid = base if seen[base] == 1 else f"{base}#{seen[base]}"
            cues.append({"id": cid, "kind": "실수", "name": strip_md(mid.group(2))[:60], "slide": slide,
                         "start": None, "end": None, "presenter": "", "staff": "", "record": "시각"})
        if re.match(r"^#+ 질의응답", ln):
            cues.append({"id": "질의응답", "kind": "구간", "name": "질의응답 시작(질문자가 화면 안으로)", "start": None, "end": None,
                         "presenter": "", "staff": "", "record": "시각"})
        q = re.match(r"^\| (Q\d) \| ([^|]+)\|", ln)
        if q:  # 질문마다 "질문 시작"·"답 끝" 두 시각을 받는다 → 시작·끝이 있는 조건처럼 다룬다
            cues.append({"id": q.group(1), "kind": "조건", "name": strip_md(q.group(2))[:60], "start": None, "end": None,
                         "presenter": "", "staff": "질문자", "record": "질문 시작·답 끝"})
        if re.match(r"^\| (③-2 )?끝 \|", ln):  # 질의응답 녹화의 끝(③-1 끝은 아래에서 발표 쪽에 붙임)
            cues.append({"id": "끝", "kind": "끝", "name": "박수 세 번 → 녹화 멈춤", "start": None, "end": None,
                         "presenter": "", "staff": "멈춘 뒤 리포트 나올 때까지 시간", "record": "박수 시각"})
    # 발표(③-1)와 질의응답(③-2)은 따로 녹화한다(15분, 결정기록 27). "질의응답" 큐부터 ③-2
    k = next((i for i, c in enumerate(cues) if c["id"] == "질의응답"), len(cues))
    qa = [{"id": "시작", "kind": "시작", "name": "새로 녹화 시작 → 박수 세 번 → 질문자가 화면 안으로", "start": 0, "end": None,
           "presenter": "", "staff": "박수 시각", "record": "박수 시각"}] + cues[k + 1:]
    talk = cues[:k] + [{"id": "끝", "kind": "끝", "name": "박수 세 번 → 녹화 멈춤", "start": None, "end": None,
                        "presenter": "", "staff": "멈춘 뒤 리포트 나올 때까지 시간", "record": "박수 시각"}]
    return [{"id": "3-1", "title": "③-1 내용 — U-LMS 20장 발표(시각은 실수마다 누름)", "cues": talk},
            {"id": "3-2", "title": "③-2 내용 — 질의응답 Q1~Q5", "cues": qa}]


def main():
    recs = tables(SRC / "1_화면_큐시트.md", "1") + tables(SRC / "2_소리_큐시트.md", "2") + content_script(SRC / "3_내용_촬영대본.md")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"source": str(SRC.name), "recordings": recs}, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in recs:
        conds = sum(1 for c in r["cues"] if c["kind"] in ("조건", "실수"))
        print(f"{r['id']}: {r['title']} — 큐 {len(r['cues'])}개(조건·실수 {conds}개)")


if __name__ == "__main__":
    main()
