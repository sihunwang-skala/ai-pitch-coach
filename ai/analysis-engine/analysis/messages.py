"""꼭 전달할 메시지 자동 추출 (결정기록 13).

입력은 발표 자료(슬라이드 글자)와 발표 스크립트. 사람이 메시지를 손으로 적지 않아도 되게,
발표의 핵심 문장 3~5개를 LLM이 뽑는다. 스크립트를 만드는 것이 아니다.

안전장치
- LLM은 메시지마다 근거 구절(quote)을 슬라이드나 스크립트에서 그대로 복사해야 한다.
  코드가 그 구절이 실제로 있는지 확인하고, 없으면 버린다 (만들어 낸 메시지 방지).
- 슬라이드 번호가 근거와 맞는지도 본다 (근거가 그 슬라이드나 그 슬라이드 대본에 있어야 함).
- 비슷한 메시지가 두 번 나오면 하나만 남긴다.
"""
import re
import zipfile
from pathlib import Path

from . import llm

SCHEMA = {"type": "object", "properties": {"messages": {"type": "array", "items": {"type": "object", "properties": {
    "text": {"type": "string"}, "slide": {"type": "integer"}, "quote": {"type": "string"}, "why": {"type": "string"}},
    "required": ["text", "slide", "quote", "why"]}}}, "required": ["messages"]}

SYSTEM = """너는 제안 발표 코치다. 발표 자료(슬라이드별 글자)와 발표 스크립트를 받는다.
평가위원 머릿속에 반드시 남아야 할 '꼭 전달할 메시지'를 3~5개 고른다.
- text: 발표자가 말로 전달해야 할 핵심 주장 한 문장(20~60자). 슬라이드 제목을 그대로 베끼지 말고 주장으로 쓴다.
  좋은 예: "착수 3개월 안에 동작하는 MVP를 시연한다". 나쁜 예: "추진 일정"
- slide: 그 메시지가 나오는 슬라이드 번호
- quote: 근거 구절. 그 슬라이드의 글자나 스크립트에서 고치지 말고 그대로 복사(10~50자)
- why: 왜 꼭 전달해야 하는지(평가 관점, 20자 안팎)
고르는 순서: 발표의 결론·약속(숫자·기한 포함) > 차별점 > 사업 이해. 표지·감사 인사는 고르지 않는다. 한국어로 답한다."""


def pptx_slides(path):
    """pptx를 풀어 슬라이드별 글자를 꺼낸다 (python-pptx 없이 XML에서 a:t)."""
    z = zipfile.ZipFile(path)
    names = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                   key=lambda n: int(re.findall(r"\d+", n)[0]))
    out = []
    for i, n in enumerate(names, 1):
        x = z.read(n).decode("utf8")
        paras = ["".join(re.findall(r"<a:t>(.*?)</a:t>", p, re.S)).strip() for p in re.findall(r"<a:p>.*?</a:p>", x, re.S)]
        out.append({"n": i, "text": "\n".join(p for p in paras if p)})
    return out


def pdf_slides(path):
    """슬라이드 PDF: 쪽 하나 = 슬라이드 하나."""
    from pypdf import PdfReader
    return [{"n": i, "text": (p.extract_text() or "").strip()} for i, p in enumerate(PdfReader(str(path)).pages, 1)]


def load_slides(path):
    p = Path(path)
    return pptx_slides(p) if p.suffix.lower() == ".pptx" else pdf_slides(p)


def parse_slides_text(text):
    """발표 건에 저장한 "[슬라이드 N]\n글자" 묶음 → [{n, text}]"""
    out = []
    for m in re.finditer(r"\[슬라이드\s*(\d+)\]\n(.*?)(?=\n\[슬라이드\s*\d+\]|\Z)", text or "", re.S):
        out.append({"n": int(m.group(1)), "text": m.group(2).strip()})
    return out


def script_by_slide(script):
    """[슬라이드 N] 줄로 나뉜 스크립트 → {N: 글자}"""
    out, cur = {}, 0
    for line in (script or "").splitlines():
        m = re.match(r"\s*\[슬라이드\s*(\d+)", line)
        if m:
            cur = int(m.group(1))
            continue
        if line.strip():
            out[cur] = (out.get(cur, "") + " " + re.sub(r"\[[^\]]*\]|/+", " ", line)).strip()
    return out


def slide_titles(slides):
    """슬라이드 제목 = 첫 줄이 '01 사업 이해' 같은 번호 머리면 둘째 줄."""
    titles = []
    for s in slides:
        lines = [x for x in s["text"].splitlines() if x.strip()]
        t = lines[0] if lines else ""
        if len(lines) > 1 and re.match(r"^\d{1,2}\s", t):
            t = lines[1]
        titles.append(t[:40])
    return titles


def extract(slides, script, n=(3, 5), warn=None):
    by = script_by_slide(script)
    parts = []
    for s in slides:
        parts.append(f"[슬라이드 {s['n']}]\n{s['text']}\n(대본) {by.get(s['n'], '')}")
    user = f"메시지 개수: {n[0]}~{n[1]}개\n\n" + "\n\n".join(parts)
    out = llm.call_llm(SYSTEM, user, SCHEMA, temperature=0.2, out_tokens=1200, warn=warn)
    kept, dropped = [], []
    for m in out.get("messages", []):
        k = m.get("slide")
        here = next((s["text"] for s in slides if s["n"] == k), "") + " " + by.get(k, "")
        anywhere = " ".join(s["text"] for s in slides) + " " + " ".join(by.values())
        q = m.get("quote", "")
        if not llm.in_text(q, anywhere, min_len=6):
            dropped.append({**m, "reason": "근거 구절이 슬라이드·스크립트에 없음"})
            continue
        if not llm.in_text(q, here, min_len=6):
            m["slide"] = next((s["n"] for s in slides if llm.in_text(q, s["text"] + " " + by.get(s["n"], ""), 6)), k)
        if any(_similar(m["text"], x["text"]) for x in kept):
            dropped.append({**m, "reason": "앞 메시지와 거의 같음"})
            continue
        kept.append({"text": m["text"].strip(), "slide": m["slide"], "quote": q, "why": m.get("why", ""), "source": "자동 추출"})
    return {"messages": kept[: n[1]], "dropped": dropped, "model": llm.LLM_MODEL}


def _similar(a, b):
    from .script import _dice, _norm
    return _dice(_norm(a), _norm(b)) > 0.75
