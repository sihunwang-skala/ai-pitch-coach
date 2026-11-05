"""발표에서 말한 내용을 문서(제안서·RFP)와 맞대 본다.

1. 숫자 점검 (검토 N4): 말한 숫자와 문서의 같은 항목 숫자가 다르면 표시한다.
   - 제안서와 다름 → "틀림" (우리 문서와 말이 다름: 발표자 실수)
   - RFP와 다름 → "질문 나올 수 있음" (발주처 요구와 다름: 일부러 다르게 제안했을 수도 있으니 근거를 준비)
   규칙 코드로만 한다: 단위가 같고, 숫자 주변 낱말이 겹치는 문서 문장을 같은 항목으로 본다. 같은 값이 하나라도 있으면 맞는 것으로 친다.
2. 용어 점검 (검토 E4): RFP의 공식 용어를 발표에서 썼는지, 같은 대상을 다른 이름으로 불렀는지 (LLM + 인용 대조).
"""
import re

from . import llm

# ── 한국어 숫자 읽기 ─────────────────────────────────────────
SINO = {"영": 0, "공": 0, "일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "륙": 6, "칠": 7, "팔": 8, "구": 9}
SMALL = {"십": 10, "백": 100, "천": 1000}
BIG = {"만": 10 ** 4, "억": 10 ** 8, "조": 10 ** 12}
NATIVE = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "석": 3, "네": 4, "넷": 4, "다섯": 5, "여섯": 6,
          "일곱": 7, "여덟": 8, "아홉": 9, "열": 10, "스무": 20, "스물": 20, "서른": 30, "마흔": 40, "쉰": 50}
UNITS = {"%": "%", "퍼센트": "%", "프로": "%", "개월": "개월", "달": "개월", "명": "명", "통": "통", "분": "분",
         "시간": "시간", "일": "일", "년": "년", "건": "건", "개": "개", "원": "원", "배": "배", "초": "초", "곳": "곳",
         "주": "주", "회": "회", "번": "회", "대": "대", "점": "점", "페이지": "쪽", "쪽": "쪽", "TPS": "TPS"}
UNIT_RE = "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))
SINO_RE = "[영공일이삼사오육륙칠팔구십백천만억조]+"
NATIVE_RE = "|".join(sorted(NATIVE, key=len, reverse=True))


def sino_value(s):
    total, section, num = 0, 0, 0
    for ch in s:
        if ch in SINO:
            num = SINO[ch]
        elif ch in SMALL:
            section += (num or 1) * SMALL[ch]
            num = 0
        elif ch in BIG:
            total += (section + num or 1) * BIG[ch]
            section, num = 0, 0
    return total + section + num


def native_value(s):
    m = re.match(rf"({NATIVE_RE})({NATIVE_RE})?$", s)
    if not m:
        return None
    return NATIVE[m.group(1)] + (NATIVE[m.group(2)] if m.group(2) else 0)


NUM_RE = re.compile(
    rf"(?P<dig>\d[\d,]*(?:\.\d+)?)\s*(?P<big>[만억천]?)\s*(?P<u1>{UNIT_RE})"
    rf"|(?P<sino>{SINO_RE})(?:\s*점\s*(?P<frac>[영공일이삼사오육칠팔구]+))?\s*(?P<u2>{UNIT_RE})"
    rf"|(?P<nat>(?:{NATIVE_RE})(?:\s?(?:{NATIVE_RE}))?)\s*(?P<u3>{UNIT_RE})")


def numbers_in(text):
    """문장 속 '숫자 + 단위' 목록: [(값, 단위, 원문 조각)]."""
    out = []
    for m in NUM_RE.finditer(text):
        if m.group("dig"):
            v = float(m.group("dig").replace(",", ""))
            v *= {"만": 1e4, "억": 1e8, "천": 1e3}.get(m.group("big"), 1)
            unit = m.group("u1")
        elif m.group("sino"):
            s = m.group("sino")
            if len(s) == 1 and s in "영공이사오일구":
                continue  # '운영 시간'의 '영', '이 분야', '사 일' 같은 일반 낱말과 헷갈리는 한 글자 (진짜 '이 분'도 놓친다)
            v = float(sino_value(s))
            if m.group("frac"):
                v += float("0." + "".join(str(SINO[c]) for c in m.group("frac")))
            unit = m.group("u2")
        else:
            v = native_value(m.group("nat").replace(" ", ""))
            unit = m.group("u3")
            if v is None:
                continue
            if unit == "분":  # 고유어 수 + 분은 사람("두 분")이다. 시간은 한자어 수("이 분")로 읽는다
                unit = "명"
        out.append((v, UNITS[unit], m.group(0)))
    return out


JOSA = re.compile(r"(으로|에서|에게|까지|부터|이나|이라|입니다|합니다|은|는|이|가|을|를|의|에|로|과|와|도|만|을)$")
STOP = {"그리고", "그래서", "저희", "우리", "있습니다", "합니다", "하겠습니다", "있는", "하는", "됩니다", "약", "평균"}


def stems(text):
    toks = re.findall(r"[가-힣A-Za-z]{2,}", re.sub(NUM_RE, " ", text))
    out = set()
    for t in toks:
        t = JOSA.sub("", t)
        if len(t) >= 2 and t not in STOP and t not in UNITS and t[:2] not in UNITS:
            out.add(t[:2])  # 단위 낱말('시간', '개월')은 겹쳐도 같은 항목이라는 증거가 아니다
    return out


def doc_sentences(text, source):
    parts = re.split(r"(?<=[.!?。])\s+|\n+", text or "")
    return [{"text": p.strip(), "source": source} for p in parts if p.strip() and numbers_in(p)]


def check_numbers(sentences, proposal_text="", rfp_text=""):
    docs = doc_sentences(proposal_text, "제안서") + doc_sentences(rfp_text, "RFP")
    if not docs:
        return None
    for d in docs:
        d["nums"], d["stems"] = numbers_in(d["text"]), stems(d["text"])
    found, ok = [], 0
    for s in sentences:
        nums = numbers_in(s["text"])
        if not nums:
            continue
        st = stems(s["text"])
        for v, unit, frag in nums:
            cands = [(len(st & d["stems"]), d) for d in docs if any(u == unit for _, u, _ in d["nums"])]
            cands = [(o, d) for o, d in cands if o >= 1]
            # 낱말이 하나라도 겹치는 문서 문장 중 같은 값이 있으면 맞는 것으로 친다 (제안서·RFP 어느 쪽이든)
            if not cands or any(abs(dv - v) < 1e-6 for _, d in cands for dv, du, _ in d["nums"] if du == unit):
                ok += bool(cands)
                continue
            for src in ("제안서", "RFP"):
                sc = [(o, d) for o, d in cands if d["source"] == src]
                if not sc:
                    continue
                best_o = max(o for o, _ in sc)
                d = next(d for o, d in sc if o == best_o)
                dv = [x for x in d["nums"] if x[1] == unit]
                found.append({"t": s["start"], "said": frag, "said_value": v, "unit": unit, "sentence": s["text"],
                              "source": src, "doc": d["text"], "doc_value": dv[0][0], "doc_frag": dv[0][2],
                              "kind": "틀림" if src == "제안서" else "질문 나올 수 있음", "overlap": best_o})
    # 같은 문장·같은 숫자를 제안서와 RFP 둘 다에서 잡으면 제안서 쪽만 남긴다
    seen, uniq = set(), []
    for f in sorted(found, key=lambda f: (f["t"], f["source"] != "제안서")):
        k = (f["t"], f["said_value"], f["unit"])
        if k not in seen:
            seen.add(k)
            uniq.append(f)
    return {"mismatches": uniq, "matched": ok, "docs": len(docs)}


# ── 용어 ───────────────────────────────────────────────────
TERMS_SCHEMA = {"type": "object", "properties": {"terms": {"type": "array", "items": {"type": "object", "properties": {
    "term": {"type": "string"}, "variants": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "quote": {"type": "string"}}, "required": ["name", "quote"]}}},
    "required": ["term", "variants"]}}}, "required": ["terms"]}
TERMS_SYSTEM = """너는 발표 용어를 점검한다. 공식 용어 목록과 전사문을 받는다.
공식 용어마다, 발표자가 같은 대상을 공식 용어가 아닌 다른 이름으로 부른 곳을 찾아라.
- name: 발표자가 쓴 다른 이름 (예: 공식 용어 'AI 민원 안내 서비스'를 '민원봇'이라고 부름)
- quote: 그 이름이 들어간 전사문 구절을 고치지 말고 그대로 복사 (10~40자)
공식 용어를 그대로 쓴 곳, 띄어쓰기만 다른 곳, 대명사(이것, 이 서비스)는 넣지 않는다. 용어마다 다른 이름은 최대 3개. 없으면 빈 목록. 한국어로 답한다."""


def _jamo(ch):
    c = ord(ch) - 0xAC00
    return (c // 588, (c % 588) // 28, c % 28) if 0 <= c < 11172 else None


def _sound_alike(x, y):
    """받아쓰기가 헷갈리는 글자인가: 모음이 같고, 첫소리나 받침 중 하나만 다름 (시/씨, 기/끼, 빛/비)."""
    jx, jy = _jamo(x), _jamo(y)
    return bool(jx and jy) and jx[1] == jy[1] and (jx[0] == jy[0] or jx[2] == jy[2])


def _typo_window(w, b):
    """같은 길이의 두 글이 받아쓰기 오타 정도로만 다른가. 세 글자 이상이면 두 글자까지 (다른 글자는 모두 소리가 비슷해야 함)."""
    diff = [(x, y) for x, y in zip(w, b) if x != y]
    return 0 < len(diff) <= (2 if len(b) >= 3 else 1) and all(_sound_alike(*d) for d in diff)


def _near(a, b):
    """받아쓰기 오타 정도의 차이인가 ('한빛씨' ↔ '한빛시'). 공식 용어의 일부이거나,
    같은 길이 구간에서 소리가 비슷한 글자 하나만 다르면 같은 말로 본다. '민원봇'처럼 다른 글자가 들어가면 다른 이름."""
    a, b = llm.norm(a), llm.norm(b)
    if not a or not b:
        return False
    if a in b or b in a:
        return True
    if len(a) < len(b):
        a, b = b, a
    for i in range(len(a) - len(b) + 1):
        if _typo_window(a[i:i + len(b)], b):
            return True
    return False


def _used(term, sentences):
    """공식 용어를 썼는가. 받아쓰기 오타('한비씨')는 쓴 것으로 친다."""
    t = llm.norm(term)
    whole = "".join(llm.norm(s["text"]) for s in sentences)
    if t in whole:
        return True
    return any(_typo_window(whole[i:i + len(t)], t) for i in range(0, max(1, len(whole) - len(t) + 1)))


def check_terms(sentences, terms, warn=None):
    terms = [t.strip() for t in terms or [] if t and t.strip()]
    if not terms or not sentences:
        return None
    res = {t: {"term": t, "used": _used(t, sentences), "variants": []} for t in terms}
    lst = "\n".join(f"- {t}" for t in terms)
    build = lambda part: f"공식 용어:\n{lst}\n\n전사문:\n" + llm.fmt_sents(part)
    got = llm._ask_views(TERMS_SYSTEM, TERMS_SCHEMA, build, [("용어", sentences)], warn, votes=1)
    for _, out in got.get("용어", []):
        for x in out.get("terms", []):
            r = res.get((x.get("term") or "").strip())
            if not r:
                continue
            for v in x.get("variants", []):
                name, quote = (v.get("name") or "").strip(), v.get("quote", "")
                t = llm.locate(quote, sentences) if llm.in_text(name, quote, 2) else None
                if t is None or _near(name, r["term"]):
                    continue  # 공식 용어의 일부이거나 받아쓰기 오타 정도의 차이 ('한빛씨')
                if all(llm.norm(name) != llm.norm(e["name"]) for e in r["variants"]):
                    r["variants"].append({"name": name, "quote": quote, "t": t})
    return {"terms": list(res.values()), "model": llm.LLM_MODEL}
