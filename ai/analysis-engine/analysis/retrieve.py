"""긴 문서에서 필요한 문단만 고르기.

제안서는 150~200쪽(멘토), 방산은 약 500쪽(현장 조사)이다. 로컬 LLM(8192토큰)에는 앞부분만 넣을 수밖에 없었는데,
그러면 뒤쪽 내용으로는 질문도, 평가도 못 한다. 그래서 지금 묻는 것(요구사항, 위험한 곳, 질문, 대답)과
낱말이 많이 겹치는 문단을 골라 원래 순서대로 넣는다.

방법: 낱말 겹침 점수(숫자 점검과 같은 앞 2글자 기준, 드문 낱말에 가중치). 임베딩 검색이 아니라 규칙이라
뜻은 같은데 낱말이 다른 문단은 놓친다. 큰 모델(Bedrock)을 쓰면 한도가 커서 대부분 전체가 들어간다.
"""
import math
import re

from . import llm
from .crosscheck import stems


def paragraphs(text):
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n(?=\s*(?:[-•·*]|\d+[.)]|[가-힣]\.)\s)", text or "") if p.strip()]
    out = []
    for p in paras:  # 너무 긴 문단은 문장 단위로 자른다
        if llm.est_tokens(p) > 400:
            sents = re.split(r"(?<=[.!?다])\s+", p)
            cur = ""
            for s in sents:
                if cur and llm.est_tokens(cur + s) > 400:
                    out.append(cur)
                    cur = ""
                cur += s + " "
            if cur.strip():
                out.append(cur.strip())
        else:
            out.append(p)
    return out


def pick(text, queries, max_tokens):
    """반환: (고른 글, 잘랐는지). 전체가 한도 안이면 그대로."""
    text = text or ""
    if llm.est_tokens(text) <= max_tokens:
        return text, False
    paras = paragraphs(text)
    qs = set()
    for q in queries:
        qs |= stems(q)
    df = {}
    for p in paras:
        for s in stems(p):
            df[s] = df.get(s, 0) + 1
    n = len(paras)
    scored = []
    for i, p in enumerate(paras):
        st = stems(p)
        score = sum(math.log(1 + n / df[s]) for s in st & qs)
        scored.append((score, i))
    keep, used = set(), 0
    for score, i in sorted(scored, key=lambda x: -x[0]):
        t = llm.est_tokens(paras[i]) + 5
        if used + t > max_tokens:
            continue
        keep.add(i)
        used += t
    lines, last = [], -1
    for i in sorted(keep):
        if i != last + 1:
            lines.append("(…)")
        lines.append(paras[i])
        last = i
    return "\n".join(lines), True
