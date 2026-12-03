"""긴 문서에서 필요한 문단만 고르기.

제안서는 150~200쪽(멘토), 방산은 약 500쪽(현장 조사)이다. 로컬 LLM(8192토큰)에는 앞부분만 넣을 수밖에 없었는데,
그러면 뒤쪽 내용으로는 질문도, 평가도 못 한다. 그래서 지금 묻는 것(요구사항, 위험한 곳, 질문, 대답)과
낱말이 많이 겹치는 문단을 골라 원래 순서대로 넣는다.

방법: 낱말 겹침 점수(숫자 점검과 같은 앞 2글자 기준, 드문 낱말에 가중치). 임베딩 검색이 아니라 규칙이라
뜻은 같은데 낱말이 다른 문단은 놓친다. 큰 모델(Bedrock)을 쓰면 한도가 커서 대부분 전체가 들어간다.
스캔 PDF(이미지)는 글자가 없어 고를 것도 없다 (구현기록 14).

쓰는 곳: strategy.build(회사 정보·경쟁사·제안서). (예전 엔진 질의응답 qa.make_questions·evaluate는 12/2에 지움 — 질의응답은 ai/qa-lab)
"""
import math
import re

from . import llm
from .crosscheck import stems


def paragraphs(text):
    """글을 문단으로 나눈다. 빈 줄, 또는 글머리표(-·•·*)·번호(1. 2)·가.)로 시작하는 줄에서 끊는다.

    입력: 글 / 출력: [문단, ...]
    한 문단이 400토큰(어림)을 넘으면 문장 끝(. ! ? 다)에서 다시 잘라 400토큰 안의 조각으로 만든다.
    400은 근거 기록 없음(설계값): 문단 하나가 한도를 다 먹지 않게.
    """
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
    """반환: (고른 글, 잘랐는지). 전체가 한도 안이면 그대로.

    입력: 긴 문서, 지금 묻는 것들(요구사항·위험한 곳·질문·대답 문장 목록), 넣을 수 있는 토큰 수
    방법
    1. 문서를 문단으로 나누고(paragraphs), 묻는 것들의 낱말(앞 2글자, crosscheck.stems)을 모은다
    2. 문단 점수 = 겹친 낱말마다 log(1 + 문단 수 / 그 낱말이 나온 문단 수) 를 더한 것 (드문 낱말일수록 크게, IDF와 같은 생각)
    3. 점수 높은 문단부터 한도가 찰 때까지 담는다(문단마다 5토큰 여유)
    4. 고른 문단을 원래 순서대로 이어 붙이고, 건너뛴 곳에는 "(…)"를 넣는다 (구현기록 14)
    점수가 0인 문단도 한도가 남으면 담긴다. 점수가 같으면 앞쪽 문단부터 담긴다(정렬이 원래 순서를 유지).
    """
    text = text or ""
    if llm.est_tokens(text) <= max_tokens:
        return text, False
    # ── 1) 문단 나누기, 묻는 것의 낱말 모으기, 낱말마다 몇 문단에 나오는지(df)
    paras = paragraphs(text)
    qs = set()
    for q in queries:
        qs |= stems(q)
    df = {}
    for p in paras:
        for s in stems(p):
            df[s] = df.get(s, 0) + 1
    n = len(paras)
    # ── 2) 문단 점수: 겹친 낱말이 드물수록 크게
    scored = []
    for i, p in enumerate(paras):
        st = stems(p)
        score = sum(math.log(1 + n / df[s]) for s in st & qs)
        scored.append((score, i))
    # ── 3) 점수 순으로 한도까지 담고, 4) 원래 순서로 이어 붙이기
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
