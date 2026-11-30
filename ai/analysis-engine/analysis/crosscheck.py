"""발표에서 말한 내용을 문서(제안서·RFP)와 맞대 본다.

1. 숫자 점검 (검토 N4): 말한 숫자와 문서의 같은 항목 숫자가 다르면 표시한다.
   - 제안서와 다름 → "틀림" (우리 문서와 말이 다름: 발표자 실수)
   - RFP와 다름 → "질문 나올 수 있음" (발주처 요구와 다름: 일부러 다르게 제안했을 수도 있으니 근거를 준비)
   규칙 코드로만 한다: 단위가 같고, 숫자 주변 낱말이 겹치는 문서 문장을 같은 항목으로 본다. 같은 값이 하나라도 있으면 맞는 것으로 친다.
2. 용어 점검 (검토 E4): RFP의 공식 용어를 발표에서 썼는지, 같은 대상을 다른 이름으로 불렀는지 (LLM + 인용 대조).

"우리 문서"(proposal_text 자리): 제안서가 없으면 pipeline이 발표 자료 글자 + 스크립트를 넘긴다 (구현기록 31).
관련 기록: 구현기록 5(한국어 숫자 읽기), 7(엉뚱한 문장과 짝짓기), 9(용어 점검 시간 초과), 10·10-2(받아쓰기 오타를 다른 이름으로 잡음)
알려진 한계: 영어 용어를 소리대로 받아 적으면("Security Lake" → "시큐리티 레이크") 다른 이름으로 잡힌다 (실영상테스트 10절)
"""
import re

from . import llm, phonetic

# ── 한국어 숫자 읽기 ─────────────────────────────────────────
SINO = {"영": 0, "공": 0, "일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "륙": 6, "칠": 7, "팔": 8, "구": 9}
SMALL = {"십": 10, "백": 100, "천": 1000}
BIG = {"만": 10 ** 4, "억": 10 ** 8, "조": 10 ** 12}
NATIVE = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "석": 3, "네": 4, "넷": 4, "다섯": 5, "여섯": 6,
          "일곱": 7, "여덟": 8, "아홉": 9, "열": 10, "스무": 20, "스물": 20, "서른": 30, "마흔": 40, "쉰": 50}
UNITS = {"%": "%", "퍼센트": "%", "프로": "%", "개월": "개월", "달": "개월", "명": "명", "통": "건", "분": "분",
         "시간": "시간", "일": "일", "년": "년", "건": "건", "개": "개", "원": "원", "배": "배", "초": "초", "곳": "곳",
         "주": "주", "회": "회", "번": "회", "대": "대", "점": "점", "페이지": "쪽", "쪽": "쪽", "TPS": "TPS"}
# 통 → 건: 전화 "1200통"과 문서 표 "1,200건"은 같은 것을 센 말. 따로 두면 같은 값을 못 찾고 같은 줄의 다른 숫자
# (370통)와 비교해 "틀림"을 냈다(11/27 녹화 6편 오탐 6건, 구현기록 114)
UNIT_RE = "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))
SINO_RE = "[영공일이삼사오육륙칠팔구십백천만억조]+"
NATIVE_RE = "|".join(sorted(NATIVE, key=len, reverse=True))


def sino_value(s):
    """한자어 수 글자를 숫자로 바꾼다. 예: "천이백" → 1200, "육십이" → 62, "삼만" → 30000.
    십·백·천은 앞 숫자가 없으면 1로 본다("십" = 10)."""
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
    """고유어 수를 숫자로 바꾼다. 예: "여섯" → 6, "스물셋" → 23. 표에 없는 말이면 None."""
    m = re.match(rf"({NATIVE_RE})({NATIVE_RE})?$", s)
    if not m:
        return None
    return NATIVE[m.group(1)] + (NATIVE[m.group(2)] if m.group(2) else 0)


# '숫자 + 단위' 찾기: ① 아라비아 숫자(1,200·3.5, 뒤에 만·억·천 가능, "370여 통"의 '여'도 — 어림으로 봄, 구현기록 114) ② 한자어 수(삼 점 오 처럼 소수 가능) ③ 고유어 수
# 단위가 붙은 숫자만 잡는다(단위 없는 숫자는 무엇을 센 것인지 몰라 비교할 수 없음)
NUM_RE = re.compile(
    rf"(?P<dig>\d[\d,]*(?:\.\d+)?)\s*(?P<big>[만억천]?)\s*(?P<yeo>여\s*)?(?P<u1>{UNIT_RE})"
    rf"|(?P<sino>{SINO_RE})(?:\s*점\s*(?P<frac>[영공일이삼사오육칠팔구]+))?\s*(?P<u2>{UNIT_RE})"
    rf"|(?P<nat>(?:{NATIVE_RE})(?:\s?(?:{NATIVE_RE}))?)\s*(?P<u3>{UNIT_RE})")


# 어림수 앞 글자: "수십 번"·"몇백 명"은 정해진 값이 아니다. 예전엔 '십 번'만 떼어 10회로 읽어 문서의 "두 번"과
# 비교함(11/27 녹화 6편 오탐 7건, 구현기록 114)
VAGUE_BEFORE = ("수", "몇")
# 사람을 세는 "분": "상담사 2분"은 2명. 고유어 수("두 분")는 원래 사람으로 봤지만 아라비아 숫자는 시간으로 읽어
# "대기 7분"과 비교함(오탐 2건, 구현기록 114). 바로 앞 낱말이 사람을 가리킬 때만 사람으로 바꾼다(나머지 "2분"은 시간)
PERSON_WORDS = ("상담사", "상담원", "직원", "담당자", "공무원", "위원", "선생님", "교사", "어르신", "사람", "인력", "관리자")
# 어림 표시: 앞에 "약·대략·거의", 뒤에 "가량·정도·여·남짓". 말한 값이 문서 값의 ±5% 안이면 맞은 것으로 친다
# (예: "약 60%" ↔ 문서 62%, 차이 3.2%). 5%는 근거 기록 없음 — 어림으로 말하는 반올림 폭(60↔62, 1200↔1,180)을 덮을 만큼
APPROX_BEFORE = ("약", "대략", "거의", "대충")
# "여"는 뒤에 한글이 붙지 않을 때만("300통 여" X, "6개월 여정"·"120명 여러분" 아님). "50여 명"은 NUM_RE의 yeo로 따로 잡는다 (PR #111 리뷰 4)
APPROX_AFTER = re.compile(r"^\s*(가량|정도|여(?![가-힣])|남짓|쯤)")
APPROX_TOL = 0.05
# 상대 기간: "다음 두 달", "마지막 두 달"은 일정표의 누적 월(3~4개월, 5~6개월)과 같은 값이 될 수 없다 → 비교하지 않는다
# (11/27 녹화 6편 오탐 7건, 구현기록 114). "앞으로 6개월"·"여섯 달 안에"는 약속한 기간이라 그대로 비교한다
RELATIVE_BEFORE = ("다음", "마지막", "남은", "나머지", "그다음", "이어서", "그다음에")


def _prev_word(text, start):
    """start 앞의 낱말 하나(조사 떼지 않음). 없으면 ""."""
    w = text[:start].split()
    return w[-1] if w else ""


def numbers_at(text):
    """numbers_in과 같은 규칙으로 찾되 자리와 어림 표시까지: [(값, 단위, 원문 조각, 어림인가, 상대 기간인가)].
    check_numbers가 말한 숫자 쪽에 쓴다(문서 쪽은 numbers_in으로 충분)."""
    out = []
    for v, unit, frag, a, b in _scan(text):
        prev = _prev_word(text, a)
        approx = prev in APPROX_BEFORE or bool(APPROX_AFTER.match(text[b:])) or bool(re.search(r"\d\s*[만억천]?\s*여", frag))
        relative = unit == "개월" and prev in RELATIVE_BEFORE
        out.append((v, unit, frag, approx, relative))
    return out


def numbers_in(text):
    """문장 속 '숫자 + 단위' 목록 [(값, 단위, 원문 조각)]. 규칙은 _scan 설명."""
    return [(v, u, f) for v, u, f, _, _ in _scan(text)]


def _scan(text):
    """문장 속 '숫자 + 단위' 목록: [(값, 단위, 원문 조각)].

    예: "하루 평균 천이백 통" → [(1200.0, "통", "천이백 통")], "6개월" → [(6.0, "개월", "6개월")]
    단위는 UNITS 표로 통일한다(퍼센트·프로 → %, 달 → 개월, 번 → 회)
    규칙 (구현기록 5·7):
    - 한 글자 한자어 수(영·공·이·사·오·일·구)는 건너뛴다. '운영 시간'의 '영', '이 분야'를 숫자로 읽지 않으려고. 대신 진짜 "이 분"(2분)도 놓친다
    - 고유어 수 + "분"은 사람("두 분")으로 본다
    출력 칸 끝 두 개는 원문에서의 시작·끝 자리(numbers_at이 앞뒤 낱말을 볼 때 씀)
    - 어림수("수십 번", "몇백 명")는 건너뛴다 / 사람 낱말 뒤 "N분"은 사람(명)으로 본다 (구현기록 114)
    """
    out = []
    for m in NUM_RE.finditer(text):
        # "수십 번"·"몇백 명"·띄어 쓴 "몇 백 명"·"수 십 번" — 정해진 값이 아님. 한자어 수(sino)가 십·백·천·만으로 시작할 때만:
        # 아라비아 숫자("점수90점")는 sino가 없어 건너뛰지 않는다 (PR #111 리뷰 2: 예전 `(sino or "")[:1] in ...`은 ""라 늘 참이었음)
        # 앞 낱말까지 보는 이유: Whisper가 "몇 백"·"수 십"으로 띄어 적을 때가 있다 (PR #111 리뷰 3)
        sino = m.group("sino")
        vague = m.start() > 0 and (text[m.start() - 1] in VAGUE_BEFORE or _prev_word(text, m.start()) in VAGUE_BEFORE)
        if vague and sino and sino[0] in "십백천만":
            continue
        if m.group("dig"):
            v = float(m.group("dig").replace(",", ""))
            v *= {"만": 1e4, "억": 1e8, "천": 1e3}.get(m.group("big"), 1)
            unit = m.group("u1")
        elif m.group("sino"):
            s = m.group("sino")
            if len(s) == 1 and s in "영공이사오일구" and not (s in "일이삼사오" and m.group("u2") in ("년", "개월")):
                # "일 년"·"이 년"은 기간으로 읽는다(메시지 숫자 확인에서 "일 년 동안 남겨 둡니다"를 놓침, 구현기록 114)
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
        if unit == "분" and _prev_word(text, m.start()).startswith(PERSON_WORDS):
            unit = "명"  # "상담사 2분의 검토 시간" — 사람 2명
        out.append((v, UNITS[unit], m.group(0), m.start(), m.end()))
    return out


# 낱말 끝 조사(은·는·을·를…)를 떼서 같은 낱말끼리 비교한다. STOP은 겹쳐도 같은 항목의 증거가 아닌 흔한 말
JOSA = re.compile(r"(으로|에서|에게|까지|부터|이나|이라|입니다|합니다|은|는|이|가|을|를|의|에|로|과|와|도|만|을)$")
STOP = {"그리고", "그래서", "저희", "우리", "있습니다", "합니다", "하겠습니다", "있는", "하는", "됩니다", "약", "평균"}


def stems(text):
    """문장의 낱말 앞 2글자 집합 (숫자·조사·흔한 말·단위 낱말 빼고). "같은 항목을 말하나"를 볼 때 쓴다.
    예: "하루 평균 천이백 통을 처리합니다" → {"하루", "처리"}
    llm.py의 메시지 전달 낱말 겹침(30%)도 이 함수로 잰다 (구현기록 8)."""
    toks = re.findall(r"[가-힣A-Za-z]{2,}", re.sub(NUM_RE, " ", text))
    out = set()
    for t in toks:
        t = JOSA.sub("", t)
        if len(t) >= 2 and t not in STOP and t not in UNITS and t[:2] not in UNITS:
            out.add(t[:2])  # 단위 낱말('시간', '개월')은 겹쳐도 같은 항목이라는 증거가 아니다
    return out


def doc_sentences(text, source):
    """문서를 문장(마침표·줄바꿈 기준)으로 나누고, 숫자+단위가 있는 문장만 남긴다.
    출력: [{"text": 문장, "source": "제안서"/"RFP"}]"""
    parts = re.split(r"(?<=[.!?。])\s+|\n+", text or "")
    return [{"text": p.strip(), "source": source} for p in parts if p.strip() and numbers_in(p)]


def check_numbers(sentences, proposal_text="", rfp_text=""):
    """발표에서 말한 숫자를 우리 문서·RFP의 같은 항목 숫자와 맞댄다. LLM을 쓰지 않아 빠르고 매번 같다.

    입력: sentences 받아 적은 문장 [{"start", "text"}], proposal_text 우리 문서(제안서, 없으면 발표 자료+스크립트), rfp_text RFP
    출력: {"mismatches": [{t 말한 시각, said 말한 조각, said_value, unit, sentence, source, doc 문서 문장,
                           doc_value, doc_frag, kind "틀림"(우리 문서와 다름)/"질문 나올 수 있음"(RFP와 다름), overlap 겹친 낱말 수}],
          "matched": 맞은 숫자 수, "docs": 숫자가 있는 문서 문장 수}. 문서가 없으면 None
    같은 항목 찾기 규칙 (구현기록 5·7):
    - 단위가 같고, 낱말(앞 2글자)이 1개 이상 겹치는 문서 문장을 같은 항목 후보로 본다. 이 1개 기준은 근거 기록 없음
    - 후보 중 어디에든(우리 문서든 RFP든) 같은 값이 있으면 맞은 것으로 친다
    - 다르면 문서마다 가장 많이 겹친 문장 하나의 같은 단위 숫자 중 말한 값과 가장 가까운 것과 비교해 낸다.
      겹치는 후보가 없으면 판정하지 않는다
    - 낱말이 우연히 겹쳐 엉뚱한 문장과 짝지을 수 있어서, 화면에는 두 문장을 나란히 보여 준다
    """
    # ── 1) 문서 문장마다 숫자와 낱말을 미리 뽑아 둔다
    docs = doc_sentences(proposal_text, "제안서") + doc_sentences(rfp_text, "RFP")
    if not docs:
        return None
    for d in docs:
        d["nums"], d["stems"] = numbers_in(d["text"]), stems(d["text"])
    # ── 2) 말한 숫자마다 같은 항목 후보를 찾고, 같은 값이 있는지 본다
    found, ok = [], 0
    for s in sentences:
        nums = numbers_at(s["text"])
        if not nums:
            continue
        st = stems(s["text"])
        for v, unit, frag, approx, relative in nums:
            if relative:
                continue  # "다음 두 달" — 일정표 누적 월과 비교할 수 없음 (구현기록 114)
            cands = [(len(st & d["stems"]), d) for d in docs if any(u == unit for _, u, _ in d["nums"])]
            cands = [(o, d) for o, d in cands if o >= 1]
            # 같은 값으로 치는 폭: 어림으로 말했으면("약 60%") 문서 값의 ±5%, 아니면 정확히 같아야 함
            tol = (lambda dv: abs(dv) * APPROX_TOL) if approx else (lambda dv: 1e-6)
            # 낱말이 하나라도 겹치는 문서 문장 중 같은 값이 있으면 맞는 것으로 친다 (제안서·RFP 어느 쪽이든)
            if not cands or any(abs(dv - v) <= tol(dv) for _, d in cands for dv, du, _ in d["nums"] if du == unit):
                ok += bool(cands)
                continue
            # ── 3) 같은 값이 없으면 문서마다 가장 많이 겹친 문장과 비교해 남긴다.
            #     그 문장에 같은 단위 숫자가 여럿이면 말한 값과 가장 가까운 숫자와 비교한다
            #     (예전엔 첫 숫자만 봐서 "1단계 3개월, 2단계 6개월"에 "2단계 5개월"을 3개월과 비교함, 구현기록 45).
            #     가장 많이 겹친 문장이 여럿이면 그중 가장 가까운 숫자가 있는 문장을 고른다
            for src in ("제안서", "RFP"):
                sc = [(o, d) for o, d in cands if d["source"] == src]
                if not sc:
                    continue
                best_o = max(o for o, _ in sc)
                pick = min(((abs(x[0] - v), d, x) for o, d in sc if o == best_o for x in d["nums"] if x[1] == unit),
                           key=lambda z: z[0])
                _, d, near = pick
                found.append({"t": s["start"], "said": frag, "said_value": v, "unit": unit, "sentence": s["text"],
                              "source": src, "doc": d["text"], "doc_value": near[0], "doc_frag": near[2],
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
# ── 용어 점검에 쓰는 LLM 답 형식과 지시문 (용어마다 다른 이름 최대 3개: 구현기록 9)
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
    """한글 한 글자를 (첫소리, 모음, 받침) 번호로 나눈다. 한글이 아니면 None."""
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
    # 영어 용어를 한글 소리로 적은 것("데이터 옵스" ↔ "DataOps", "AI 에이전트 플랫폼" ⊃ "AI Agent")도 같은 말 (구현기록 40)
    sa, sb = phonetic.sound(a), phonetic.sound(b)
    if sa and sb and (phonetic.same(a, b) or (min(len(sa), len(sb)) >= phonetic.SHORT and (sa in sb or sb in sa))):
        return True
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
    """공식 용어를 썼는가. 받아쓰기 오타('한비씨')와 한글 소리로 적은 것('데이터 옵스' = DataOps)은 쓴 것으로 친다."""
    t = llm.norm(term)
    whole = "".join(llm.norm(s["text"]) for s in sentences)
    if t in whole:
        return True
    if any(_typo_window(whole[i:i + len(t)], t) for i in range(0, max(1, len(whole) - len(t) + 1))):
        return True
    return phonetic.find(term, " ".join(s["text"] for s in sentences))[0] > 0


def check_terms(sentences, terms, warn=None):
    """공식 용어를 발표에서 썼는지, 같은 대상을 다른 이름으로 불렀는지 본다.

    입력: sentences 받아 적은 문장, terms 공식 용어 목록(발표 건 용어 + 전략의 용어), warn 경고를 쌓을 리스트
    출력: {"terms": [{"term", "used": 그대로 썼나, "variants": [{"name": 다른 이름, "quote": 말한 구절, "t": 시각}]}], "model"}
          용어나 문장이 없으면 None
    순서: ① 썼나는 코드가 본다(받아쓰기 오타 정도면 쓴 것으로) ② 다른 이름은 LLM이 후보와 인용을 낸다(1번만 물음)
          ③ 코드가 걸러낸다 — 인용이 전사문에 없거나, 이름이 인용 안에 없거나, 공식 용어의 일부·오타 정도면 버림
    관련 기록: 구현기록 9·10·10-2
    """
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
