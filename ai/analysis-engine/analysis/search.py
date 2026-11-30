"""낱말 겹침 검색(BM25) — 외부 라이브러리 없이 순수 파이썬 (구현기록 133).

왜: 요구사항 하나를 제안서·슬라이드·스크립트·발화와 잇는 추적 표(coverage.py)와 4축 레지스트리(registry.py)는
    "요구사항 1개 + 비슷한 조각 3~5개"만 LLM에 보여 준다(핵심메시지 고도화 3절 RAG 상자). 로컬 qwen3:8b는 8,192토큰이라
    84쪽 RFP·150쪽 제안서를 통째로 넣을 수 없고, 긴 입력 가운데 정보는 놓치기 쉽다(lost in the middle).
    질의응답 재료·전사 쪽도 근거 찾기에 같은 함수를 쓴다.
왜 BM25인가: 엔진에는 아직 문장 임베딩 모델이 없다(향후 과제). BM25는 낱말 빈도·드문 낱말 가중·문서 길이 보정을 하는
    표준 낱말 검색이고 매번 같은 답을 낸다. 뜻은 같은데 낱말이 다른 조각("보안" ↔ "개인정보 보호")은 놓친다 — 이 한계는
    호출하는 쪽이 보충 낱말(요구사항 번호 분류 등)을 질의에 더해 줄인다(coverage.ID_HINTS).
retrieve.pick과 다른 점: pick은 "한도 안에 넣을 문단 고르기"(앞 2글자 집합, 빈도 없음)이고 이 모듈은 "질의마다 순위 매긴 후보".
    pick은 그대로 둔다(strategy·qa가 쓰고, 바꾸면 그쪽 입력이 달라짐).

한국어 낱말 나누기(tokens): 형태소 분석기 없이 ① 낱말 끝 조사를 떼고(crosscheck.JOSA) ② 한글 낱말은 글자 두 개씩 묶음(bigram)으로
    — "상담사에게" → 상담·담사, "상담사" → 상담·담사로 같은 조각이 된다. 복합어("근거문서" ↔ "근거 문서")도 겹친다
    ③ 영문·요구사항 번호는 소문자 낱말 그대로("SFR-001" → "sfr-001") ④ 숫자+단위는 값 조각("#90%")으로 —
    "정답률 90%"와 "정답률 95%"를 다른 조각으로 본다(crosscheck.numbers_in, 통 → 건 같은 단위 묶음 그대로).
    한 글자 한글 낱말과 흔한 말(STOP)은 뺀다.
"""
import math
import re

from . import crosscheck

# BM25 기본값 [설계값]: k1 1.2 · b 0.75는 Lucene·Elasticsearch 기본값(Robertson 계열 BM25에서 흔히 쓰는 값).
# 우리 조각(문장·표 한 줄, 20~200자)에 맞춘 값이 아니라 표준값을 그대로 씀 — 사람이 채운 추적 표로 정답 조각이
# 후보 3~5개 안에 드는 비율(핵심메시지 3절 성공 기준)을 잰 뒤에 바꿀지 본다
K1 = 1.2
B = 0.75

# 겹쳐도 같은 내용이라는 증거가 아닌 흔한 말 (crosscheck.STOP + 제안 문서에 흔한 서술어·접속어). 직접 고른 목록 [설계값]
STOP = set(crosscheck.STOP) | {"것", "등", "및", "수", "또는", "이상", "이하", "이내", "위한", "대한", "통한", "따른", "관련",
                               "모든", "각", "해당", "경우", "있도록", "하여", "있으며", "합니다", "한다", "할", "하고", "되는",
                               "드립니다", "하겠습니다", "입니다", "있다", "없다", "없이", "같은", "같이", "그중", "또한"}
_ID_RE = re.compile(r"[A-Za-z]{2,5}-\d{1,4}")  # 공공 RFP 요구사항 번호(SFR-001 등)
# 서술어 끝에서 나오는 두 글자 묶음 [설계값]: "줄어듭니다"·"보여 드립니다"의 "니다·습니·드립"은 거의 모든 문장에 있어 내용이 같다는
# 증거가 아니다. BM25 순위는 IDF가 낮춰 주지만, 기준값을 쓰는 낱말 비율(overlap)은 이 조각 때문에 부풀거나 줄어든다(한빛시 대본으로 확인)
BIGRAM_STOP = {"니다", "습니", "합니", "입니", "됩니", "있습", "겠습", "하겠", "드립", "립니", "드리", "니까", "세요", "십시", "시오",
               "하는", "하고", "하여", "해서", "하면", "한다", "된다", "었다", "였다", "이다", "에서", "으로", "에게", "까지", "부터",
               "했습", "였습", "었습", "갑니", "옵니", "봅니", "줍니", "깁니", "칩니", "씁니", "겠다", "어요", "아요", "해요"}


def tokens(text):
    """글 → 검색 조각 목록(빈도가 중요해서 집합이 아니라 목록). 규칙은 모듈 설명 참고.

    예: "정답률 90% 이상인 항목만" → ["정답", "답률", "#90%", "항목"]
    """
    text = text or ""
    out = [m.group(0).lower() for m in _ID_RE.finditer(text)]
    # 숫자+단위는 값 조각으로 (1,200건 = 천이백 통 → "#1200건")
    for v, unit, _ in crosscheck.numbers_in(text):
        out.append(f"#{v:g}{unit}")
    rest = _ID_RE.sub(" ", text)
    rest = re.sub(crosscheck.NUM_RE, " ", rest)
    for w in re.findall(r"[가-힣]+|[A-Za-z][A-Za-z0-9]*", rest):
        if re.match(r"[A-Za-z]", w):
            if len(w) >= 2 and w.lower() not in STOP:
                out.append(w.lower())
            continue
        if w in STOP:
            continue
        w = crosscheck.JOSA.sub("", w) if len(w) > 2 else w  # 두 글자 낱말("시간")에서 조사처럼 보이는 끝을 떼지 않게
        if len(w) < 2 or w in STOP:
            continue
        out += [g for g in (w[i:i + 2] for i in range(len(w) - 1)) if g not in BIGRAM_STOP]
    return out


class BM25:
    """조각 목록에 대한 BM25 색인. 만든 뒤 바뀌지 않는다(같은 입력이면 같은 순위).

    입력: docs 조각 글 목록, tokenize 낱말 나누기 함수(기본 tokens)
    사용: idx = BM25(["…", "…"]); idx.top("질의", k=3) → [(조각 번호, 점수), …] 점수 큰 순, 같으면 앞 조각 먼저
    점수: 질의 조각 q마다 idf(q) × tf·(k1+1) / (tf + k1·(1 − b + b·길이/평균 길이))를 더한 값.
          idf = log(1 + (N − df + 0.5)/(df + 0.5)) — 늘 0보다 큰 Lucene식(조각 대부분에 있는 낱말이 음수가 되지 않게)
    """

    def __init__(self, docs, tokenize=tokens):
        self.tokenize = tokenize
        self.docs = [tokenize(d) for d in docs]
        self.n = len(self.docs)
        self.avg = (sum(len(d) for d in self.docs) / self.n) if self.n else 0.0
        self.tf = []
        df = {}
        for d in self.docs:
            c = {}
            for t in d:
                c[t] = c.get(t, 0) + 1
            self.tf.append(c)
            for t in c:
                df[t] = df.get(t, 0) + 1
        self.idf = {t: math.log(1 + (self.n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query):
        """질의 하나에 대한 조각마다 점수 [float, …] (조각 순서 그대로).

        질의 조각은 종류별로 한 번만 센다: "상담사 연결 시 … 상담사에게"처럼 질의에 같은 낱말이 반복되면 그 낱말 하나가
        순위를 좌우해, 요구사항 → 평가 항목 잇기에서 엉뚱한 항목("상담 건수")으로 갔다(한빛시 SFR-004로 확인)
        """
        q = set(self.tokenize(query))
        out = []
        for i, c in enumerate(self.tf):
            ln = len(self.docs[i])
            norm = K1 * (1 - B + B * (ln / self.avg if self.avg else 0))
            s = 0.0
            for t in q:
                f = c.get(t)
                if f:
                    s += self.idf[t] * f * (K1 + 1) / (f + norm)
            out.append(s)
        return out

    def top(self, query, k=5, min_score=0.0):
        """점수 높은 조각 k개 [(번호, 점수)]. 점수가 min_score 이하인 조각(겹친 낱말 없음 = 0)은 뺀다."""
        sc = self.scores(query)
        order = sorted(range(len(sc)), key=lambda i: (-sc[i], i))
        return [(i, round(sc[i], 3)) for i in order[:k] if sc[i] > min_score]


def overlap(query, text):
    """질의 조각 중 글에 있는 비율(0~1, 겹치는 종류 수 ÷ 질의 조각 종류 수). LLM 없이 판정할 때와 순위 점수에 쓴다.

    BM25 점수는 조각 모음마다 크기가 달라 기준값으로 쓰기 어렵다 → 기준값이 필요한 곳(coverage 코드 판정·S7 유사도)은
    이 비율을 쓰고, BM25는 후보 순위에만 쓴다. 질의 조각이 없으면 0.
    """
    q = set(tokens(query))
    if not q:
        return 0.0
    return len(q & set(tokens(text))) / len(q)


def pages_of(text):
    """글자 자리 → 쪽 번호를 찾는 함수를 돌려준다. 쪽 경계는 폼 피드(\\f)나 "- 12 -" 같은 쪽 번호 줄.

    지금 /api/extract(server.pdf_text)는 쪽을 빈 줄로만 이어 쪽 번호를 남기지 않는다 → 그런 글은 늘 None(쪽 모름).
    쪽 경계 표시가 있는 글(\\f로 이은 PDF 글, 쪽 번호 줄이 있는 문서)만 쪽을 낸다. 쪽 번호 줄은 그 줄의 숫자를 그 쪽 끝으로 본다
    """
    text = text or ""
    marks = []  # (경계 자리, 경계 뒤 쪽 번호)
    if "\f" in text:
        pos, page = 0, 1
        for part in text.split("\f")[:-1]:
            pos += len(part) + 1
            page += 1
            marks.append((pos, page))
    else:
        for m in re.finditer(r"(?m)^\s*-\s*(\d{1,4})\s*-\s*$", text):
            marks.append((m.end(), int(m.group(1)) + 1))
    if not marks:
        return lambda _pos: None
    first = 1 if "\f" in text else max(1, marks[0][1] - 1)

    def page_at(pos):
        p = first
        for at, pg in marks:
            if pos >= at:
                p = pg
            else:
                break
        return p
    return page_at


def segments(text, source, max_chars=220):
    """문서 → 검색 조각 [{text, source, i, line, page, pos}]. 줄 단위로 자르고, 줄이 길면 문장 끝에서 다시 자른다.

    왜 줄 단위: RFP·제안서 표는 한 줄이 한 행(요구사항 번호 + 내용)이고, 숫자 대조(crosscheck.doc_sentences)도 줄·문장으로 자른다.
    PDF 글은 한 문장이 줄 끝에서 끊기기도 한다("같은 질" / "문을 반복") → 앞 줄이 마침표 없이 끝나고 다음 줄이 요구사항 번호·
    번호 머리로 시작하지 않으면 이어 붙인다(최대 max_chars). 220자 [설계값]: 표 한 행 + 이어지는 줄 1~2개가 들어가는 길이.
    line: 원문의 몇 번째 줄(1부터, 이어 붙였으면 첫 줄), page: pages_of가 아는 쪽(모르면 None), pos: 원문 글자 자리
    """
    page_at = pages_of(text)
    out, cur, cur_line, cur_pos = [], "", None, 0
    pos = 0
    head = re.compile(r"^\s*(?:[A-Za-z]{2,5}-\d{1,4}|\d+[.)]|[가-하][.)]|[①-⑳]|[-•·*▪■□○●◦]|\[)")

    def flush():
        nonlocal cur, cur_line
        t = cur.strip()
        if t:
            for piece in _split_long(t, max_chars):
                out.append({"text": piece, "source": source, "i": len(out), "line": cur_line,
                            "page": page_at(cur_pos), "pos": cur_pos})
        cur, cur_line = "", None

    raw = (text or "").split("\n")
    # PDF 글(server.pdf_text)은 줄마다 빈 줄이 끼어 있어 빈 줄이 문단 경계가 아니다 → 빈 줄이 줄의 40% 넘으면 빈 줄로 끊지 않는다 [설계값]
    loose = sum(1 for x in raw if not x.strip()) > 0.4 * max(1, len(raw))
    for ln, line in enumerate(raw, 1):
        parts = line.split("\f")
        for k, part in enumerate(parts):
            if k:
                flush()  # 쪽 경계는 늘 끊는다(조각이 두 쪽에 걸치면 쪽 번호가 틀림)
            s = part.strip()
            here = pos
            pos += len(part) + 1
            if not s:
                if not loose:
                    flush()
                continue
            joinable = cur and not re.search(r"[.!?。:)]\s*$|다\.?$|요\.?$", cur) and not head.match(s) \
                and len(cur) + len(s) <= max_chars
            if joinable:
                # 한글끼리 끊긴 줄("같은 질" + "문을")은 붙여 쓰고, 아니면 빈칸 하나 (PDF 줄 바꿈은 낱말 가운데서도 끊긴다)
                glue = "" if re.search(r"[가-힣]$", cur) and re.match(r"[가-힣]", s) and len(cur) >= 30 else " "
                cur += glue + s
                continue
            flush()
            cur, cur_line, cur_pos = s, ln, here
    flush()
    return out


def _split_long(t, max_chars):
    """max_chars를 넘는 글을 문장 끝(. ! ? 다.)에서 자른다. 문장 하나가 넘으면 그대로 둔다(자르면 인용 확인이 깨짐)."""
    if len(t) <= max_chars:
        return [t]
    parts, cur = [], ""
    for s in re.split(r"(?<=[.!?。])\s+", t):
        if cur and len(cur) + len(s) + 1 > max_chars:
            parts.append(cur)
            cur = ""
        cur = (cur + " " + s).strip()
    if cur:
        parts.append(cur)
    return parts


def rank(query, docs, k=3):
    """query와 관련 있는 글 순서 [(번호, 점수)] 큰 순, 최대 k개 — 질문 재료(qa_materials._rank)가 부르는 짧은 입구.
    docs는 글 목록. 매번 색인을 새로 만든다(질문 재료 한 번에 글 수백 개 수준이라 충분히 빠름). 겹친 낱말이 없으면 뺀다."""
    docs = [d or "" for d in docs]
    if not docs or not (query or "").strip():
        return []
    return BM25(docs).top(query, k=k)
