"""질문 재료 report.qa_materials[] (결정기록 36) + 30초 카드(I7)·평가위원 시선(QA1)·예비 장표(QA5) (구현기록 142~146).

왜: 질문 재료가 messages·crosscheck·questions·strategy 네 곳에 흩어져 있고, 리포트 예상 질문(questions[])은 근거를 원문과
    맞대지 않는다(설계 2절 "새는 곳"). 실시간 질의응답은 다른 담당(연동) 몫이라 엔진은 네 축(RFP·제안서·슬라이드/스크립트·
    리허설 발화)의 차이에서 질문 재료를 한 행씩, 근거 위치와 발화 시각을 붙여 넘긴다(설계 3절 "질문 한 행의 형식").
LLM: 쓰지 않는다. 재료는 이미 코드로 확인된 결과(숫자 대조·메시지 판정·용어 점검·규정 점검)와 문서 글자에서만 나온다.
    question은 틀 문장(질문 씨앗)이다 — 평가위원 말투로 다듬는 것은 질의응답 쪽(연동).
엔진 역할(결정기록 33, 검증 중심): 문서끼리·발화와의 차이에서 나온 재료를 앞에, 전략(AI)이 추정한 "위험한 곳"은 맨 뒤(estimated=True).

한 행 (설계 3절 형식 + 결정 36):
  id "QM-001", key(회차 사이 같은 재료를 잇는 열쇠), type(아래 TYPES), question(씨앗), question_type(business_overview /
  technical_depth / proposal_validation), requirement_refs [{n, text, points}], evidence_refs [{source, quote, role, how, slide?, t?}]
  (원문 일치를 확인한 것만 — verify_basis·locate), speech_ref {said, t, quote} 또는 {said: False, text: "말하지 않음"},
  said_at(초 또는 null), status("새로 나옴"/"이월"), answer_status(supported / needs_evidence / needs_reasoning), practice("안 물음",
  연습 결과는 질의응답 쪽이 채움), priority {score, weight, points, points_factor}, rank, carried_from(이전 회차 리포트 id, I6),
  persona·persona_name·attitude(neutral/adversarial), parent_question_id(null), estimated(전략 추정이면 True)

함수 경계 (analysis/coverage.py와의 경계): rfp_conditions·boundary_of·arithmetic_checks·reason_near는 문서/발화만 받는
    순수 함수로 두었다 — coverage.py가 "요건 경계·산술 공용 함수"를 만들면 그쪽으로 옮기고 여기서는 불러 쓰기만 하면 된다.
    _rank는 analysis/search.py(BM25)가 있으면 쓰고 없으면 낱말 겹침으로 대신하는 연결 지점이다.
"""
import functools
import math
import re

from . import crosscheck as C, llm, qa
from .messages import parse_slides_text
from .rules import SUBJECT_NOUN

# ── 재료 종류와 순서 가중 ────────────────────────────────────
T_NUM = "숫자 차이"              # 말한 숫자가 제안서(우리 문서)와 다름 — check_numbers "틀림"
T_ALT = "RFP와 다른 제안"        # A': 말한 숫자가 RFP와 다름("질문 나올 수 있음") 또는 제안서 값이 RFP 조건 밖(미달)
T_BOUND = "요건 경계"            # 제안서 값 = RFP 최소·최대(여유 0)
T_ARITH = "산술"                 # 문서의 곱셈·비율·나눗셈이 맞지 않음
T_MISSED = "빠뜨린 메시지"       # 꼭 전달할 메시지를 말하지 않음 / 배점 항목이 발표에 없음(coverage 연결)
T_PROMISE = "제안서에 없는 약속"  # 규정 점검 RC5
T_TERM = "용어 바뀜"             # check_terms 다른 이름
T_RISK = "위험한 곳"             # 전략(AI)이 추정 — 결정기록 33에 따라 맨 뒤
TYPES = (T_NUM, T_ALT, T_BOUND, T_ARITH, T_MISSED, T_PROMISE, T_TERM, T_RISK)

# 순서 가중 [설계값, 설계 3절 QM2]: 제안서와 다른 숫자·제안서 밖 약속 3, A'·빠진 배점 항목 2, 용어·요건 경계 1.
# 이유(추론): 효력 문구상 말과 제안서가 어긋나면 가장 위험. 산술은 설계 표에서 요건 경계와 한 묶음이라 1.
# A'인데 근처에서 이유를 말했으면(QM3) 1로 낮춘다(REASONED_WEIGHT) — "근거가 있는데 안 보이는 건가" 질문이 덜 급함
WEIGHTS = {T_NUM: 3, T_PROMISE: 3, T_ALT: 2, T_MISSED: 2, T_TERM: 1, T_BOUND: 1, T_ARITH: 1, T_RISK: 1}
REASONED_WEIGHT = 1
MAX_ROWS = 50        # 넘기는 상한 — 실무 문헌 "예상 질문 30~50개"의 윗값 [설계값]
REASON_WINDOW = 30   # A' 이유 발화를 찾는 앞뒤 초 [설계값, 설계 3절 QM3·8절 확인 대상]
LINK_MIN = 2         # 재료 ↔ 요구사항·발화 문장을 같은 주제로 볼 낱말(앞 2글자) 겹침 수 [설계값 — 숫자 대조의 1개보다 엄격하게:
                     #   숫자 대조는 단위·값까지 같아야 해서 1개로도 되지만, 여기는 숫자 없이 주제만 잇기 때문]
BACKUP_MIN = 2       # 예비 장표를 추천할 장의 질문 재료 수 [설계값]
BACKUP_TOP = 3       # 예비 장표 추천 최대 장 수 [설계값]


# ── 공용 도우미 ─────────────────────────────────────────────
def _rank(query, docs, k=3):
    """query와 관련 있는 docs(글 목록)의 순서: [(번호, 점수)] 큰 순, 최대 k개.

    연결 지점: analysis/search.py(순수 파이썬 BM25)에 rank(query, docs, k) -> [(번호, 점수)]가 있으면 그것을 쓴다.
    없거나 실패하면 낱말(crosscheck.stems, 앞 2글자) 겹침 수로 대신한다. 어느 쪽이든 "같은 주제로 인정"은 호출한 쪽이
    _overlap(LINK_MIN)으로 다시 거른다 — BM25 점수와 겹침 수는 눈금이 달라 기준값을 섞지 않으려고.
    """
    try:
        from . import search  # 없으면(ImportError) 아래 대체로
        fn = getattr(search, "rank", None)
        if fn:
            got = fn(query, docs, k)
            return [(int(i), float(s)) for i, s in got][:k]
    except Exception:  # 없거나 형식이 다르면 아래 대체로
        pass
    q = _stems(query)
    sc = [(i, float(len(q & _stems(d)))) for i, d in enumerate(docs)]
    return sorted([x for x in sc if x[1] > 0], key=lambda x: -x[1])[:k]


# 같은 문장의 낱말을 여러 번 뽑는다(재료 수 × 문장 수) → 글마다 한 번만 계산해 둔다. 돌려받은 집합은 읽기만 한다
_stems = functools.lru_cache(maxsize=8192)(C.stems)


def _overlap(a, b):
    return len(_stems(a) & _stems(b))


def _jong(word):
    """마지막 글자에 받침이 있나 (조사 고르기용). 아라비아 숫자는 읽는 소리로, %는 '퍼센트'(받침 없음)."""
    w = (word or "").strip().rstrip(")'\"")
    if not w:
        return False
    ch = w[-1]
    if "가" <= ch <= "힣":
        return (ord(ch) - 0xAC00) % 28 != 0
    if ch.isdigit():
        return ch in "013678"  # 영·일·삼·육·칠·팔 받침 있음
    return False


def _ida(word):
    """'…(이)라고' — 받침이 있으면 '이라고'."""
    return "이라고" if _jong(word) else "라고"


def _iga(word):
    return "이" if _jong(word) else "가"


def _eun(word):
    return "은" if _jong(word) else "는"


def _wa(word):
    return "과" if _jong(word) else "와"


def _mmss(t):
    return f"{int(t // 60)}분 {int(t % 60)}초" if t is not None else ""


def _texts(project, sents):
    """근거 확인에 쓸 원문 묶음 {출처: 글} — qa.verify_basis가 이 출처 순서로 찾는다(qa.SOURCES)."""
    p = project or {}
    t = qa._docs(p)
    t["전략"] = qa._strategy_text(p.get("strategy") or {})
    t["발표"] = " ".join(s["text"] for s in sents or [])
    return t


def doc_ref(source, quote, texts, role="근거", how="인용 일치", **extra):
    """문서 근거 한 개. 원문에서 찾으면 {source(실제로 찾은 출처), quote, role, how, …}, 못 찾으면 None.

    기존 qa.verify_basis(이름표 떼기 + 말한 출처부터 모든 문서에서 6글자 이상 일치)를 그대로 쓴다 — 리포트 예상 질문과
    같은 확인 규칙. quote는 화면용으로 120글자까지 자르되, 자르기 전 글로 확인한다.
    """
    if not quote:
        return None
    src, q, ok = qa.verify_basis(quote, source, texts)
    if not ok:
        return None
    # 줄머리 표시("- ", "· ")는 떼고 보인다 — 숫자 대조(doc 칸)는 붙여서, 규정 점검(closest)은 떼서 넘겨 같은 문장이
    # 두 번 들어갔다(11/30 확인). 떼어도 원문 일치는 그대로(norm은 문장부호를 무시)
    q = q.strip(" -·•\t")
    return {"source": src, "quote": q[:120], "role": role, "how": how, **extra}


def speech_ref(quote, sents, t=None, role="발화"):
    """발화 근거 한 개: 전사문에서 인용을 찾으면(llm.locate, 6글자 이상) {source: "발화", quote, t, role}. 못 찾으면 None."""
    if not quote:
        return None
    found = llm.locate(quote, sents, min_len=6)
    if found is None:
        return None
    return {"source": "발화", "quote": quote[:120], "t": found if t is None else t, "role": role, "how": "인용 일치"}


NOT_SAID = {"said": False, "t": None, "quote": None, "text": "말하지 않음"}


def find_speech(query, sents, nums=None):
    """주제(query)를 리허설에서 말한 문장: {said: True, t, quote, overlap} 또는 NOT_SAID.

    규칙: 낱말 겹침 LINK_MIN(2)개 이상인 문장 중 가장 많이 겹친 것. nums([(값, 단위)])를 주면 그 단위의 숫자가 있는 문장만
    (같은 값이 있는 문장을 먼저). 후보 고르기는 _rank(BM25 연결 지점), 인정은 겹침 수로.
    """
    if not sents:
        return dict(NOT_SAID)
    order = _rank(query, [s["text"] for s in sents], k=len(sents))
    best = None
    for i, rs in order:
        s = sents[i]
        o = _overlap(query, s["text"])
        if o < LINK_MIN:
            continue
        same_val = False
        if nums:
            have = C.numbers_in(s["text"])
            if not any(hu == u for _, hu, _ in have for _, u in nums):
                continue
            same_val = any(abs(hv - v) < 1e-6 and hu == u for hv, hu, _ in have for v, u in nums)
        cand = (same_val, o, rs, -s["start"])  # rs: _rank 점수(BM25가 있으면 BM25) — 겹침 수가 같을 때만 가름
        if best is None or cand > best[0]:
            best = (cand, s, o)
    if not best:
        return dict(NOT_SAID)
    return {"said": True, "t": best[1]["start"], "quote": best[1]["text"][:120], "overlap": best[2]}


# ── 요구사항 (배점) ─────────────────────────────────────────
REQ_LINE = re.compile(r"요구사항\s*(\d+)")
POINTS_IN = re.compile(r"배점\s*(\d+(?:\.\d+)?)\s*점")


def requirements(project):
    """질문 재료에 붙일 RFP 요구사항 목록 [{n, text, quote, points, kind, pos}] (pos = RFP 안 자리, 평가항목 순서용).

    ① 발표 건 전략(strategy.requirements, 1단계 RFP 인용 확인됨)이 있으면 그것. 발표 배점은 points_pres(배점표 추출이
       서류·발표 열을 나누면 생김)를 먼저, 없으면 points. 0은 "배점 모름"(None)
    ② 없으면 RFP 글에서 "요구사항 N … (배점 N점)" 줄을 코드로 읽는다(가상 한빛시 RFP 꼴). 종류(kind)는 모름(None)
    """
    p = project or {}
    rfp = p.get("rfp_text") or ""
    reqs = []
    st = (p.get("strategy") or {}).get("requirements") or []
    if st:
        for r in st:
            pts = r.get("points_pres") if r.get("points_pres") is not None else r.get("points")
            pos = llm.norm(rfp).find(llm.norm(r.get("quote", ""))) if r.get("quote") else -1
            reqs.append({"n": r.get("n"), "text": r.get("text", ""), "quote": r.get("quote", ""), "points": pts or None,
                         "kind": r.get("kind"), "pos": pos if pos >= 0 else 10 ** 9})
        return reqs
    for m in re.finditer(r"[^\n]*" + REQ_LINE.pattern + r"[^\n]*", rfp):
        line = m.group(0).strip(" -·\t")
        n = int(REQ_LINE.search(line).group(1))
        pm = POINTS_IN.search(line)
        if any(r["n"] == n for r in reqs):
            continue
        reqs.append({"n": n, "text": line, "quote": line[:120], "points": float(pm.group(1)) if pm else None,
                     "kind": None, "pos": m.start()})
    return reqs


def points_factor(points, reqs):
    """순서 점수에 곱할 배점 몫 = 그 요구사항 배점 ÷ 배점 있는 요구사항의 평균 배점. 배점이 없으면 1.

    왜 평균으로 나누나 [설계값, 설계 3절 "발표 배점(없으면 1) × 종류 가중"을 우리 해석으로]: 배점 원값(10~40점)을 그대로 곱하면
    종류 가중(1~3)이 의미가 없어져, 배점 붙은 요건 경계(20×1)가 배점 없는 제안서 숫자 차이(1×3)를 늘 앞선다.
    평균으로 나누면 "배점 없음 = 평균 항목"(1)이 되어 설계의 "없으면 1"과 눈금이 맞는다.
    """
    have = [r["points"] for r in reqs if r.get("points")]
    if not points or not have:
        return 1.0
    return round(points / (sum(have) / len(have)), 3)


def link_requirements(text, reqs, k=1):
    """재료 글과 같은 주제의 요구사항: [{n, text, points}] 최대 k개.
    인정: 요구사항 인용(quote)이 그 글에 그대로 있거나(6글자 이상), 낱말 겹침 LINK_MIN 이상(요구사항 글 + 인용)."""
    if not reqs or not text:
        return []
    scored = []
    for i, rs in _rank(text, [r["text"] + " " + (r.get("quote") or "") for r in reqs], k=len(reqs)):
        r = reqs[i]
        strong = bool(r.get("quote")) and llm.in_text(r["quote"], text, 6)
        o = _overlap(text, r["text"] + " " + (r.get("quote") or ""))
        if strong or o >= LINK_MIN:
            scored.append((strong, o, rs, r))
    scored.sort(key=lambda x: (-x[0], -x[1], -x[2]))  # 인용 일치 → 겹침 수 → _rank 점수(BM25 연결 지점)
    return [{"n": r["n"], "text": r["text"][:120], "points": r.get("points")} for _, _, _, r in scored[:k]]


# ── QM3 요건 경계·산술·A' 이유 (순수 함수 — coverage.py와 합칠 후보) ──
# RFP 문장 중 "지켜야 할 조건"인 것: 의무 표현이나 경계 표현이 있는 문장 [설계값 — 가상 한빛시 RFP·공고 문체에서 출발].
# "한다"는 넣지 않는다: "평가위원은 … 선정한다"의 '발표 20분'까지 조건으로 잡혀서
NORMATIVE = re.compile(r"해야|하여야|되어야|이어야|여야\s*한다|어야\s*한다|이상|이하|이내|미만|초과|최소|최대")
BOUND_AFTER = re.compile(r"^\s*(?:의|를|을|로|에)?\s*(이상|이하|이내|미만|초과|까지|안에|내에|내)")
BOUND_BEFORE = re.compile(r"(최소|최대)\s*$")
MIN_BOUNDS, MAX_BOUNDS = ("이상", "초과", "최소"), ("이하", "이내", "미만", "까지", "안에", "내에", "내", "최대")
SKIP_UNITS = ("점", "쪽")  # 배점("배점 15점")·쪽 번호는 조건이 아님


def rfp_conditions(rfp_text):
    """RFP의 숫자 조건 목록 (I7 카드 하나씩): [{value, unit, frag, bound, text(RFP 문장)}].
    bound: 이상·초과·최소(아래 한도) / 이하·이내·미만·까지·안에·최대(위 한도) / None(정확한 값, 예 "24시간 365일").
    숫자 읽기는 crosscheck._scan 그대로(섞인 표기·한자어 수 포함)."""
    out = []
    for d in C.doc_sentences(rfp_text, "RFP"):
        text = d["text"].strip(" -·\t")
        if not NORMATIVE.search(text):
            continue
        for v, u, frag, a, b in C._scan(text):
            if u in SKIP_UNITS:
                continue
            m, mb = BOUND_AFTER.match(text[b:]), BOUND_BEFORE.search(text[:a])
            bound = m.group(1) if m else (mb.group(1) if mb else None)
            out.append({"value": v, "unit": u, "frag": frag.strip(), "bound": bound, "text": text})
    return out


def boundary_of(cond, value):
    """RFP 조건과 제안 값의 관계: "여유 있음" / "여유 0"(경계와 같음) / "미달"(조건 밖) / "같음"·"다름"(정확한 값 조건).
    미만·초과는 같은 값이면 조건 밖(미달)."""
    v, b = cond["value"], cond["bound"]
    eq = abs(value - v) < 1e-6
    if b in MIN_BOUNDS:
        return "미달" if value < v or (eq and b == "초과") else ("여유 0" if eq else "여유 있음")
    if b in MAX_BOUNDS:
        return "미달" if value > v or (eq and b == "미만") else ("여유 0" if eq else "여유 있음")
    return "같음" if eq else "다름"


NUM_WINDOW = 20  # 제안서 숫자 앞뒤 몇 글자로 "같은 항목"을 보나 [설계값]
# 셈 단위 "개"·"곳"은 RFP·제안서가 섞어 쓴다(RFP "1개 부서에서 시범 운영" ↔ 제안서 "민원여권과 1곳 시범 운영", 11/30 데모 점검에서
# 30초 카드가 "제안서에 없음"으로 나옴) → RFP 조건과 제안서 값을 짝지을 때만 같은 단위로 본다. 숫자 대조 전체(crosscheck.UNITS)는
# 그대로 둔다 — 거기서 합치면 "부서 5곳"과 "기능 5개"처럼 다른 셈까지 짝 후보가 돼 영향이 크다 (구현기록 171)
COUNT_ALIKE = {"개", "곳"}
# 현황 숫자: 제안 값이 아니라 지금 상태를 적은 숫자("평균 대기 시간은 7분을 넘고", "현재 3일 걸리는")는 RFP 조건과 짝짓지 않는다.
# 11/30 한빛시 전체 실행에서 RFP "대기 3분 이내" ↔ 제안서 현황 "7분을 넘고"가 짝지어져 "다르게 제안한 근거?" 오탐 질문이 났다.
# 숫자 바로 뒤 "을/를/이/가 넘" 또는 숫자 앞 25글자(같은 쉼표 마디) 안 현재·지금·기존·현행·현황 → 현황으로 본다 (구현기록 162, 규칙은 설계값)
STATE_AFTER = re.compile(r"\s*(?:을|를|이|가)?\s*(?:넘|웃돌|초과하고|초과한다|걸리|걸린다|걸렸)")
STATE_BEFORE = re.compile(r"(?:현재|지금|기존|현행|현황|그동안|지난해|작년)")


# ── RFP 조건 ↔ 제안서 숫자 짝짓기 보강 (구현기록 183, 12/1 디지털새싹 시험에서 나온 짝 틀림 3종) ──
# ① 한도 낱말은 주제가 아니다: "이상"·"이내"는 거의 모든 조건 문장에 있어, 주제가 다른 "운영 희망권역 60% 이상"과
#    "실습·프로젝트 비중을 60% 이상"이 '운영'+'이상' 2개 겹침으로 짝지어졌다. 짝짓기 겹침에서만 뺀다(C.stems 자체는 그대로 —
#    숫자 대조·메시지 겹침에도 쓰여 영향이 넓다)
BOUND_STEMS = {"이상", "이내", "이하", "미만", "초과", "최대", "최소", "까지", "한도"}
# ② "시간당·1인당·회당" 같은 단가 낱말은 같은 항목이라는 강한 증거인데, C.stems가 앞 2글자('시간')를 단위 낱말로 보고 버린다.
#    그래서 RFP "강사료 … 시간당 10만원 이내" ↔ 제안서 "강사료는 시간당 12만원"이 '강사' 1개 겹침으로 LINK_MIN(2) 미달, 짝을 못 찾았다.
#    '…당' 낱말 하나를 통째로 주제 낱말로 더한다. '해당·정당·담당'이 걸리지 않게 앞말을 목록으로 한정 [설계값]
RATE_WORD = re.compile(r"(?:시간|1인|인|회|건|명|월|일|개)당")
# ③ 숫자 바로 앞 말로 같은 칸인지 가린다: RFP "4,200명 이상(방과후 3,800명 포함)" ↔ 제안서 "6,000명(방과후 4,000명 포함)"에서
#    문장 창(±20글자) 겹침이 같아 "RFP 값과 가까운 숫자" 규칙으로 4,200 ↔ 4,000(방과후)이 짝지어졌다. 숫자 앞 NEAR글자(같은 괄호·쉼표
#    마디 안)의 낱말이 겹치는 쪽을 먼저 고른다: 4,200 앞 "목표 인원" ↔ 6,000 앞 "목표 인원은", 3,800 앞 "방과후" ↔ 4,000 앞 "방과후".
#    12글자 [설계값]: "총 목표 인원은 " 같은 항목 이름 한두 낱말이 들어가는 길이
NEAR = 12


def _pair_stems(text):
    """짝짓기용 주제 낱말: C.stems에서 한도 낱말을 빼고 단가 낱말(시간당 등)을 더한 집합."""
    return (_stems(text) - BOUND_STEMS) | set(RATE_WORD.findall(text))


def _near_left(text, a):
    """text[a]에서 시작하는 숫자 바로 앞 NEAR글자의 짝짓기 낱말. 여는 괄호·쉼표에서 끊는다(그 앞은 다른 칸)."""
    # 빈칸을 먼저 줄이고 자른다: PDF 표에서 뽑은 RFP 줄은 "목표 인원" 뒤에 빈칸이 40칸 넘게 있어 앞에서 자르면 빈칸만 남았다
    left = re.sub(r"\s+", " ", text[:a])[-NEAR:]
    left = re.split(r"[(（,，|]", left)[-1]
    return _pair_stems(left)


def match_proposal(cond, proposal_text):
    """RFP 조건과 같은 항목의 제안서 문장·값: {quote, frag, value, overlap} 또는 None.
    같은 항목: 단위가 같고, 그 숫자 앞뒤 NUM_WINDOW(20)글자와 RFP 조건 문장의 낱말 겹침이 LINK_MIN 이상
    (숫자 대조의 1개보다 엄격 — 여기 결과가 '요건 경계' 질문이 되므로).
    왜 문장 전체가 아니라 숫자 앞뒤만 보나: 제안서 요약은 한 줄에 일정 여러 개를 몰아 쓴다("1~2개월 자주 묻는 질문 300개와 …,
    3~4개월 … 시범 운영"). 문장 전체로 겹침을 재면 RFP "시범 운영 2개월 이상"이 같은 줄의 "1~2개월(질문 정리)"과 짝지어졌다(11/30 확인).
    여러 개면 숫자 바로 앞 말이 RFP 숫자 바로 앞 말과 더 겹치는 숫자(③), 같으면 가장 많이 겹친 숫자, 그것도 같으면 RFP 값과 가장 가까운 숫자.
    겹침은 _pair_stems로 잰다(①② — 한도 낱말 빼고 단가 낱말 더함, 구현기록 183)."""
    best = None
    rfp_topic = _pair_stems(cond["text"])
    i = cond["text"].find(cond["frag"])
    rfp_near = _near_left(cond["text"], i) if i >= 0 else set()
    for d in C.doc_sentences(proposal_text, "제안서"):
        text = d["text"]
        for v, u, frag, a, b in C._scan(text):
            if u != cond["unit"] and not (u in COUNT_ALIKE and cond["unit"] in COUNT_ALIKE):
                continue
            if STATE_AFTER.match(text[b:]) or STATE_BEFORE.search(text[max(0, a - 25):a].split(",")[-1]):
                continue  # 현황 숫자는 제안 값이 아님 (위 STATE_* 설명)
            if "|" in text:
                # 표 한 줄("평일 오후 평균 대기 | 7분 이상 | 3분 이내" = 항목 | 현재 | 목표)은 앞뒤 20글자 창이 옆 칸 숫자까지 덮어
                # 현재 칸(7분)이 더 많이 겹쳐 뽑혔다(11/30 한빛시 전체 실행). 표 줄은 "첫 칸(항목 이름) + 그 숫자가 든 칸"만 본다.
                # 겹침이 같으면 아래 순서대로 RFP 값에 가까운 숫자(목표 칸)가 이긴다 (구현기록 162)
                cells = text.split("|")
                pos, k = 0, 0
                for k, cell in enumerate(cells):
                    if pos + len(cell) >= a:
                        break
                    pos += len(cell) + 1
                window = (cells[0] + " " + cells[k]) if k else cells[0]
            else:
                window = text[max(0, a - NUM_WINDOW):b + NUM_WINDOW]
            o = len(rfp_topic & _pair_stems(window))
            if o < LINK_MIN:
                continue
            cand = (len(rfp_near & _near_left(text, a)), o, -abs(v - cond["value"]))
            if best is None or cand > best[0]:
                best = (cand, {"quote": text.strip(" -·\t"), "frag": frag.strip(), "value": v, "overlap": o})
    return best[1] if best else None


NUMU = r"(\d[\d,]*(?:\.\d+)?)\s*([가-힣%]{0,3})"
# 곱셈·나눗셈 기호 뒤에 짧은 낱말이 끼어도("2명 × 주 2시간 × 4주") 식으로 읽는다(PRE, 한글 1~2글자 + 빈칸)
PRE = r"(?:[가-힣]{1,2}\s+)?"
PRODUCT = re.compile(NUMU + r"\s*[x×✕*]\s*" + PRE + NUMU + r"(?:\s*[x×✕*]\s*" + PRE + NUMU + r")?\s*=\s*" + PRE
                     + r"(약\s*)?" + NUMU)
DIVIDE = re.compile(NUMU + r"\s*[÷/]\s*" + PRE + NUMU + r"\s*=\s*" + PRE + r"(약\s*)?" + NUMU)
PERCENT_OF = re.compile(NUMU + r"\s*의\s*(\d+(?:\.\d+)?)\s*%\s*(?:인|은|는|=|가|이|에 해당하는|,)?\s*(약\s*)?" + NUMU)
TOTAL_PEOPLE = re.compile(r"(?:총|전체|모두)\s*(\d[\d,]*)\s*명")
PER_SESSION = re.compile(r"(?:회당|1회당|1회|한 번에|반당|기수당|차수당)\s*(\d[\d,]*)\s*명")
SESSIONS = re.compile(r"(\d+)\s*(?:회|차수|기수|개 반)(?![가-힣]{0,1}당)")
ARITH_TOL, ARITH_TOL_APPROX = 0.01, 0.05  # 반올림 폭 1%, "약"이 붙으면 5%(숫자 대조 APPROX_TOL과 같음) [설계값]


def _f(s):
    return float(s.replace(",", ""))


def _off(expected, stated, approx):
    tol = ARITH_TOL_APPROX if approx else ARITH_TOL
    return abs(expected - stated) > max(abs(stated) * tol, 0.5 if not approx else 0)


def _num_txt(x):
    return f"{x:,.0f}" if abs(x - round(x)) < 1e-9 else f"{x:,.2f}"


def arithmetic_checks(text, source):
    """문서 속 계산이 맞는지 코드로 다시 계산한다(설계 3절 QM3 "곱셈이 맞지 않음, 정원으로 나누면 회차가 정수가 아님").
    출력: [{expr 찾은 식, stated 문서 값, expected 계산 값, why, quote(그 줄), source}]

    찾는 꼴(보수적으로 — 식이 분명한 것만):
      ① 곱셈 "A × B (× C) = D"  ② 나눗셈 "A ÷ B = D"  ③ 비율 "A의 B%인 D"(A와 D 단위가 같을 때만)
      ④ 한 줄에 "총 N명" + "회당 M명": N÷M이 정수가 아니면, 그리고 "K회"가 있으면 K×M < N이면
    허용 폭: 반올림 1%(0.5 이하 차이는 무시), "약"이 붙으면 5% [설계값]
    """
    out = []
    for line in _split_lines(text):
        for m in PRODUCT.finditer(line):
            g = m.groups()
            vals = [_f(g[0]), _f(g[2])] + ([_f(g[4])] if g[4] else [])
            stated, approx = _f(g[7]), bool(g[6])
            exp = math.prod(vals)
            if _off(exp, stated, approx):
                out.append({"expr": m.group(0).strip(), "stated": stated, "expected": exp, "source": source, "quote": line,
                            "why": f"'{m.group(0).strip()}' — 곱하면 {_num_txt(exp)}"})
        for m in DIVIDE.finditer(line):
            g = m.groups()
            if _f(g[2]) == 0:
                continue
            exp, stated, approx = _f(g[0]) / _f(g[2]), _f(g[5]), bool(g[4])
            if _off(exp, stated, approx):
                out.append({"expr": m.group(0).strip(), "stated": stated, "expected": exp, "source": source, "quote": line,
                            "why": f"'{m.group(0).strip()}' — 나누면 {_num_txt(exp)}"})
        for m in PERCENT_OF.finditer(line):
            a, ua, pct, approx, c, uc = m.groups()
            # 단위가 같을 때만("1,200통의 62%인 744통") — "2024년의 30% 3개" 같은 엉뚱한 짝 방지.
            # 뒤 단위는 정규식이 서술어까지 물고 올 수 있어("700통이다" → "통이다") 앞 단위로 시작하는지로 본다
            if not ua or not uc.startswith(ua):
                continue
            exp, stated = _f(a) * float(pct) / 100, _f(c)
            if _off(exp, stated, bool(approx)):
                out.append({"expr": m.group(0).strip(), "stated": stated, "expected": exp, "source": source, "quote": line,
                            "why": f"'{m.group(0).strip()}' — {_num_txt(_f(a))}{ua}의 {pct}%는 {_num_txt(exp)}{ua}"})
        tm, pm = TOTAL_PEOPLE.search(line), PER_SESSION.search(line)
        if tm and pm and _f(pm.group(1)) > 0:
            total, per = _f(tm.group(1)), _f(pm.group(1))
            q = total / per
            km = SESSIONS.search(line[pm.end():]) or SESSIONS.search(line[:pm.start()])
            k = _f(km.group(1)) if km else None
            if k is not None and k * per < total:
                out.append({"expr": line, "stated": k, "expected": math.ceil(q), "source": source, "quote": line,
                            "why": f"총 {_num_txt(total)}명을 회당 {_num_txt(per)}명씩 {_num_txt(k)}회면 {_num_txt(k * per)}명 — "
                                   f"{_num_txt(total - k * per)}명이 남음"})
            elif abs(q - round(q)) > 1e-9 and k is None:
                out.append({"expr": line, "stated": None, "expected": q, "source": source, "quote": line,
                            "why": f"총 {_num_txt(total)}명을 회당 {_num_txt(per)}명으로 나누면 {q:.2f}회 — 정수가 아님"})
    return out


def _split_lines(text):
    return [x.strip(" -·\t") for x in re.split(r"\n+|(?<=[.!?。])\s+", text or "") if x.strip(" -·\t")]


# A' 근처 이유 표현 [설계값 — 설계 3절 QM3 "왜냐하면·그래서·실적·수치"에서 출발]. 수치만 있는 문장은 이유로 치지 않는다
# (A' 문장 자체에 숫자가 있어서 늘 "이유 말함"이 되어 버림)
REASON = re.compile(r"왜냐하면|때문에|때문입니다|이유는|이유가|그래서|따라서|덕분에|근거는|근거로|실적|사례|경험|검증|입증|결과")


def reason_near(t, sents, window=REASON_WINDOW):
    """RFP와 다르게 말한 곳(시각 t) 앞뒤 window초 안에서 이유를 말했나: {said, t, quote, word} (QM3).
    문장 시작 시각이 [t − window, t + window] 안이면 본다. 말한 문장 자체에 이유 표현이 있어도 인정."""
    if t is None:
        return {"said": False, "t": None, "quote": None, "word": None}
    for s in sorted(sents or [], key=lambda s: abs(s["start"] - t)):
        if abs(s["start"] - t) > window:
            continue
        m = REASON.search(s["text"])
        if m:
            return {"said": True, "t": s["start"], "quote": s["text"][:120], "word": m.group(0)}
    return {"said": False, "t": None, "quote": None, "word": None}


# ── 평가위원·태도 ────────────────────────────────────────────
QTYPE_DEFAULT_PERSONA = {"proposal_validation": ("business", "business_owner", "client_owner"),
                         "technical_depth": ("tech", "professor"), "business_overview": ("domain", "client_owner")}


def _persona(people, kind, qtype):
    """재료를 물을 평가위원: 요구사항 종류(kind)를 주로 따지는 위원(personas.json req_kinds) → 질문 종류별 기본 위원 → 첫 위원."""
    if kind:
        for p in people:
            if kind in (p.get("req_kinds") or []):
                return p
    for pid in QTYPE_DEFAULT_PERSONA.get(qtype, ()):
        for p in people:
            if p["id"] == pid:
                return p
    return people[0] if people else {"id": None, "name": None}


def _qtype(typ, kind):
    """질문 종류(멘토 샘플 3종). 숫자·약속·산술 = 제안 검증, 경계·A' = 기술 종류 요구사항이면 기술 깊이,
    빠뜨린 메시지 = 기술 요구사항이면 기술 깊이 아니면 사업 개관, 용어 = 사업 개관."""
    if typ in (T_NUM, T_PROMISE, T_ARITH, T_RISK):
        return "proposal_validation"
    if typ in (T_BOUND, T_ALT):
        return "technical_depth" if kind in ("기술", "보안") else "proposal_validation"
    if typ == T_MISSED:
        return "technical_depth" if kind in ("기술", "보안") else "business_overview"
    return "business_overview"


# ── 재료 모으기 ──────────────────────────────────────────────
def _row(typ, key, question, evidence, speech, reqs_ref, answer_status, attitude, estimated=False, weight=None, **extra):
    return {"type": typ, "key": key, "question": question, "requirement_refs": reqs_ref,
            "evidence_refs": [e for e in evidence if e], "speech_ref": speech,
            "said_at": speech.get("t") if speech.get("said") else None,
            "answer_status": answer_status, "attitude": attitude, "estimated": estimated,
            "_weight": WEIGHTS[typ] if weight is None else weight, **extra}


def _from_numbers(cross, sents, texts, reqs):
    """숫자 대조(check_numbers) → 숫자 차이(제안서와 다름)·A'(RFP와 다름) 재료. 확정 상태(crosscheck.SURE_STATUSES)만 —
    보류(확인해 보세요·고쳐 말함·판정 불가)는 받아 적기 오류·바로 고친 말일 수 있어 넣지 않는다(구현기록 131과 같은 규칙)."""
    rows = []
    ours = (cross or {}).get("ours")  # 제안서가 없으면 "발표 자료·스크립트"(pipeline)
    for x in (cross or {}).get("mismatches", []):
        if x.get("kind") not in C.SURE_STATUSES:
            continue
        prefix = "num" if x["source"] == "제안서" else "alt"
        key = f"{prefix}|{llm.norm(x['doc'])[:40]}|{llm.norm(x['doc_frag'])}"
        sp = {"said": True, "t": x["t"], "quote": x["sentence"][:120]}
        said_ev = speech_ref(x["sentence"], sents, t=x["t"])
        link = link_requirements(x["doc"] + " " + x["sentence"], reqs)
        if x["source"] == "제안서":
            src = "발표 자료" if ours == "발표 자료·스크립트" else "제안서"
            name = "발표 자료" if src == "발표 자료" else "제안서"
            q = (f"{name}에는 '{x['doc_frag']}'인데 발표에서는 '{x['said']}'{_ida(x['said'])} 하셨습니다. 어느 쪽이 맞습니까?")
            if x.get("same_as_rfp"):
                # 발표 값이 RFP 기준과는 같고 제안서와만 다름(crosscheck ②, 구현기록 185) — 평가위원은 "RFP에 맞춘 건지, 제안서가 맞는지"를 묻는다
                q = (f"{name}에는 '{x['doc_frag']}'인데 발표에서는 RFP 기준과 같은 '{x['said']}'{_ida(x['said'])} 하셨습니다. "
                     "어느 쪽이 확정된 값입니까?")
            rows.append(_row(T_NUM, key, q,
                             [doc_ref(src, x["doc"], texts), said_ev], sp, link, "needs_evidence", "adversarial",
                             _quote_order=(x.get("overlap", 0), -x["t"]) if said_ev else None,
                             detail={"said": x["said"], "doc_frag": x["doc_frag"], "unit": x["unit"],
                                     "same_as_rfp": bool(x.get("same_as_rfp"))}))
        else:
            rs = reason_near(x["t"], sents)
            q = (f"RFP는 '{x['doc_frag']}'인데 발표에서는 '{x['said']}'{_ida(x['said'])} 하셨습니다. 다르게 제안한 근거는 무엇입니까?")
            rows.append(_row(T_ALT, key, q,
                             [doc_ref("RFP", x["doc"], texts), said_ev], sp, link,
                             "supported" if rs["said"] else "needs_reasoning", "neutral" if rs["said"] else "adversarial",
                             weight=REASONED_WEIGHT if rs["said"] else None, reason=rs,
                             detail={"said": x["said"], "doc_frag": x["doc_frag"], "unit": x["unit"]}))
    return rows


def _message_evidence(m, project, texts):
    """빠뜨린 메시지의 문서 근거(원문 일치만): ① 메시지의 인용(자동 추출 quote, 슬라이드 번호) ② 메시지 글 자체가 문서에 있음
    ③ 메시지 숫자가 모두 들어 있고 낱말 겹침 LINK_MIN 이상인 문서 문장(그 문장 글자 그대로 — how "낱말 겹침 N")."""
    slides = parse_slides_text((project or {}).get("slides_text", ""))
    def slide_of(q):
        return next((s["n"] for s in slides if llm.in_text(q, s["text"], 6)), None)
    if m.get("quote"):
        r = doc_ref("발표 자료", m["quote"], texts, how="인용 일치")
        if r:
            return {**r, "slide": m.get("slide") or slide_of(m["quote"])}
    r = doc_ref("발표 자료", m["text"], texts, how="메시지 글 일치")
    if r:
        return {**r, "slide": slide_of(m["text"])}
    nums = C.numbers_in(m["text"])
    best = None
    for src in ("발표 자료", "제안서"):
        for line in _split_lines(texts.get(src, "")):
            if re.fullmatch(r"\[슬라이드\s*\d+\]", line):
                continue
            o = _overlap(m["text"], line)
            have = C.numbers_in(line)
            if o < LINK_MIN or not all(any(abs(hv - v) < 1e-6 and hu == u for hv, hu, _ in have) for v, u, _ in nums):
                continue
            if best is None or o > best[0]:
                best = (o, src, line)
    if best:
        r = doc_ref(best[1], best[2], texts, how=f"낱말 겹침 {best[0]}")
        if r:
            return {**r, "slide": slide_of(best[2]) if best[1] == "발표 자료" else None}
    return None


def _from_messages(messages, project, texts, reqs, msgs_in):
    """메시지 판정(pass False) → 빠뜨린 메시지 재료. 일부만 말함(인용·시각은 있으나 숫자 빠짐 등)이면 speech_ref에 그 시각."""
    rows = []
    src_msgs = {m.get("id"): m for m in msgs_in or []}
    for c in (messages or {}).get("checks", []):
        if c.get("pass"):
            continue
        m = {**src_msgs.get(c["id"], {}), "id": c["id"], "text": c["text"]}
        ev = _message_evidence(m, project, texts)
        link = link_requirements(c["text"] + " " + (m.get("quote") or ""), reqs)
        partial = c.get("t") is not None and c.get("quote")
        sp = ({"said": True, "partial": True, "t": c["t"], "quote": c["quote"][:120], "why": c.get("rejected", "")}
              if partial else dict(NOT_SAID))
        pts = link[0]["points"] if link and link[0].get("points") else None
        head = f"배점 {pts:g}점 항목과 관련된 " if pts else ""
        q = f"{head}'{c['text'][:60]}' 내용은 발표에서 듣지 못했습니다. 설명해 주시겠습니까?"
        rows.append(_row(T_MISSED, f"msg|{c['id']}|{llm.norm(c['text'])[:30]}", q, [ev], sp, link, "needs_evidence", "neutral",
                         detail={"message_id": c["id"], "rejected": c.get("rejected", ""), "text": c["text"]}))
    return rows


CLAUSE_MAX = 40  # 질문에 넣는 마디 최대 글자 [설계값: 질문 카드 한 줄 — 디새 "수료생 전원에게 태블릿을 무상으로 지급합니다" 23자]


def _promise_excerpt(clause, frag):
    """약속이 포함된 연속 인용. 긴 마디는 약속 앞뒤 어절 경계에서 자른다."""
    if len(clause) <= CLAUSE_MAX:
        return clause
    pos = clause.find(frag)
    if pos < 0 or len(frag) >= CLAUSE_MAX:
        return frag
    start = max(0, min(pos - (CLAUSE_MAX - len(frag)) // 2, len(clause) - CLAUSE_MAX))
    end = start + CLAUSE_MAX
    if start and not clause[start - 1].isspace():
        space = clause.find(" ", start, pos)
        if space >= 0:
            start = space + 1
    if end < len(clause) and not clause[end].isspace():
        space = clause.rfind(" ", pos + len(frag), end)
        if space >= 0:
            end = space
    return clause[start:end].strip()


def _from_rules(rule_checks, sents, texts, reqs):
    """규정 점검 RC5(제안서에서 찾지 못한 약속) → 제안서에 없는 약속 재료. 문서 근거는 "비교"(가장 가까운 제안서 문장)."""
    rows = []
    clause_rows = {}
    rc5 = next((c for c in (rule_checks or {}).get("checks", []) if c["id"] == "RC5"), None)
    for it in (rc5 or {}).get("items", []):
        if not it.get("flag"):
            continue
        # 낱말만 있는 약속('무상')은 무엇이 무상인지 안 보여 질문은 그 마디("수료생 전원에게 태블릿을 무상으로 지급합니다")로 묻는다.
        # key는 마디 글로 만들지 않는다 — 받아 적은 글이 회차마다 조금씩 달라 이월(carry_over)이 끊긴다(12/1 사용자 지적).
        # 대신 낱말 + 가장 가까운 제안서 문장(문서라 회차마다 같음)으로: 한 발표에 '무상'이 다른 대상에 붙어 가까운 문장이 다르면
        # key가 갈린다. 가까운 문장이 없으면 예전 key "promise|낱말"을 기본으로 쓴다.
        # 숫자 약속은 조각("무상 유지보수 3년")이 이미 대상을 가려 예전 key 그대로 (구현기록 188)
        what, key = it["frag"], f"promise|{llm.norm(it['frag'])}"
        quote = topic = it["quote"]
        word_only = it.get("word_only")
        if word_only is None:  # 앞 버전에서 저장한 RC5에는 이 칸이 없다.
            word_only = it.get("kind") == "낱말" and not C.numbers_in(it["frag"])
        if word_only and it.get("clause"):
            topic = it["clause"]
            what = _promise_excerpt(topic, it["frag"])
            quote = topic if len(topic) <= 120 else what
            if it.get("closest"):
                key += f"|{llm.norm(it['closest'])[:40]}"
        sp = {"said": True, "t": it["t"], "quote": quote[:120]}
        # 짧은 마디도 원래 전사 문장을 먼저 확인한 뒤 그 안의 실제 인용을 사용한다.
        verified = speech_ref(it["quote"], sents, t=it["t"])
        ev = [{**verified, "quote": sp["quote"]}] if verified and quote in it["quote"] else []
        if it.get("closest"):
            ev.append(doc_ref("제안서", it["closest"], texts, role="비교", how="가장 가까운 제안서 문장"))
        q = f"말씀하신 '{what}'{_eun(what)} 제안서 어디에 있습니까?"
        rows.append(_row(T_PROMISE, key, q, ev, sp, link_requirements(topic, reqs),
                         "needs_evidence", "adversarial", detail={"frag": it["frag"], "kind": it.get("kind"),
                                                                  "in_rfp": it.get("in_rfp")}))
        if word_only and it.get("clause"):
            before, _, after = topic.partition(it["frag"])
            subjects = SUBJECT_NOUN.findall(before)
            subject = subjects[-1] if subjects else next((m[1] for m in SUBJECT_NOUN.finditer(after)), None)
            if subject:
                clause_rows.setdefault(key, {}).setdefault(subject, []).append(rows[-1])
    # 비교 근거까지 같은 두 약속은 명시된 대상(태블릿·상담)으로 구분한다.
    # 보통의 단일 약속이나 같은 대상을 반복한 경우는 기존 이월 키를 사용한다.
    for by_subject in clause_rows.values():
        if len(by_subject) > 1:
            for subject, group in by_subject.items():
                for row in group:
                    row["key"] += f"|{subject}"
    return rows


def _from_terms(terms, sents, texts, reqs):
    """용어 점검 → 용어 바뀜 재료. 상태가 "다른 이름"인 것만("판정 불가 — 사람 확인"은 받아 적기 탓일 수 있어 뺌)."""
    rows = []
    rfp_lines = _split_lines(texts.get("RFP", ""))
    for r in (terms or {}).get("terms", []):
        for v in r.get("variants") or []:
            if v.get("status", C.TERM_VARIANT) != C.TERM_VARIANT:
                continue
            line = next((x for x in rfp_lines if llm.in_text(r["term"], x, 2)), None)
            ev = [doc_ref("RFP", line, texts) if line else None, speech_ref(v.get("quote", ""), sents, t=v.get("t"))]
            sp = {"said": True, "t": v.get("t"), "quote": (v.get("quote") or "")[:120]}
            q = f"말씀하신 '{v['name']}'{_iga(v['name'])} RFP의 '{r['term']}'입니까?"
            rows.append(_row(T_TERM, f"term|{llm.norm(r['term'])}|{llm.norm(v['name'])}", q, ev, sp,
                             link_requirements(line or r["term"], reqs), "supported", "neutral",
                             detail={"term": r["term"], "name": v["name"]}))
    return rows


def _from_documents(project, sents, texts, reqs, cards):
    """문서끼리의 차이(발화와 무관): 요건 경계(여유 0)·제안서 값이 RFP 조건 밖(A')·산술 오류. speech_ref는 그 주제를 말했나."""
    rows = []
    # 같은 제안서 값이 비슷한 RFP 조건 여러 개와 짝지어지면 질문이 겹친다(디지털새싹: "3개 이하"·"최대 3개까지" ↔ 컨소시엄 3개,
    # 간접비 5% 이내가 RFP 두 곳). 제안서 문장·값·판정이 같으면 첫 카드만 질문으로 낸다 — 카드(qa_cards)는 그대로 둠 (구현기록 183)
    seen = set()
    for c in cards:
        prop = c.get("proposal")
        if not prop or c["margin"] not in ("여유 0", "미달"):
            continue
        dup = (llm.norm(prop["quote"]), llm.norm(prop["frag"]), c["margin"])
        if dup in seen:
            continue
        seen.add(dup)
        cond = f"{c['frag']} {c['bound']}" if c["bound"] else c["frag"]
        ev = [doc_ref("RFP", c["rfp_quote"], texts), doc_ref("제안서", prop["quote"], texts)]
        sp = c["speech"]
        kind = (c.get("requirement") or {}).get("kind")
        if c["margin"] == "여유 0":
            q = f"RFP 기준 '{cond}'{_wa(cond)} 제안 값 '{prop['frag']}'{_iga(prop['frag'])} 같습니다. 여유가 없는데 미달 위험은 어떻게 관리합니까?"
            rows.append(_row(T_BOUND, f"bound|{llm.norm(c['rfp_quote'])[:40]}|{llm.norm(c['frag'])}", q, ev, sp,
                             c["requirement_refs"], "needs_reasoning", "neutral", card=c["id"], kind=kind))
        else:
            q = f"RFP는 '{cond}'인데 제안서는 '{prop['frag']}'입니다. 다르게 제안한 근거는 무엇입니까?"
            rows.append(_row(T_ALT, f"altdoc|{llm.norm(c['rfp_quote'])[:40]}|{llm.norm(c['frag'])}", q, ev, sp,
                             c["requirement_refs"], "needs_reasoning", "adversarial", card=c["id"], kind=kind))
    p = project or {}
    for src, text in (("제안서", p.get("proposal_text") or ""), ("발표 자료", p.get("slides_text") or "")):
        for a in arithmetic_checks(text, src):
            sp = find_speech(a["quote"], sents)
            q = f"'{a['expr'][:60]}' 부분은 계산이 맞지 않습니다({a['why'].split(' — ')[-1]}). 어느 값이 맞습니까?"
            rows.append(_row(T_ARITH, f"arith|{llm.norm(a['expr'])[:50]}", q, [doc_ref(src, a["quote"], texts)], sp,
                             link_requirements(a["quote"], reqs), "needs_evidence", "adversarial",
                             detail={"why": a["why"], "stated": a["stated"], "expected": round(a["expected"], 3)}))
    return rows


def _from_coverage(coverage, reqs, texts, sents, limit=5):
    """배점 커버리지(report.coverage, analysis/coverage.py)에서 발화 칸이 "누락"인 행 → 빠뜨린 요구사항 질문.

    읽는 칸: coverage["rows"][].cells.speech.status / id·req_id·text·eval_name·points_pres·points_doc.
    배점(발표 배점 먼저, 없으면 서류 배점) 큰 순으로 최대 limit개 — 요구사항이 수십 개인 RFP에서 질문 재료가
    누락 행으로 넘치지 않게(5 = 30초 카드 수와 같은 눈높이로 둔 설계값). 근거는 그 요구사항의 RFP 원문(원문 확인된 것만)."""
    if not coverage or not isinstance(coverage, dict):
        return []
    miss = [r for r in coverage.get("rows") or []
            if isinstance(r, dict) and ((r.get("cells") or {}).get("speech") or {}).get("status") == "누락"]
    pts = lambda r: r.get("points_pres") if r.get("points_pres") is not None else r.get("points_doc")
    miss.sort(key=lambda r: -(pts(r) or 0))
    rows = []
    for it in miss[:limit]:
        n = it.get("req_id") or it.get("id")
        text = it.get("text") or ""
        p = pts(it)
        ev = doc_ref("RFP", text, texts)
        where = f"'{it['eval_name']}' " if it.get("eval_name") else ""
        q = (f"{where}배점 {p:g}점 항목의 " if p else where) + f"'{text[:60]}'은 발표에서 말하지 않으셨는데요?"
        rows.append(_row(T_MISSED, f"cov|{n}|{llm.norm(text)[:30]}", q, [ev], dict(NOT_SAID),
                         [{"n": n, "text": text[:120], "points": p}], "needs_evidence", "neutral",
                         detail={"from": "coverage", "eval_item": it.get("eval_item")}))
    return rows


def _from_risks(project, texts, reqs):
    """전략(AI)이 추정한 위험한 곳 → 맨 뒤(estimated=True, 결정기록 33). 근거는 그 요구사항의 RFP 인용(원문 확인)."""
    rows = []
    st = (project or {}).get("strategy") or {}
    by_n = {r.get("n"): r for r in reqs}
    for r in st.get("risks", []):
        req = by_n.get(r.get("req"))
        ev = doc_ref("RFP", req["quote"], texts) if req and req.get("quote") else None
        q = f"{r['text'][:80]} — 이 부분의 근거는 무엇입니까?"
        rows.append(_row(T_RISK, f"risk|{llm.norm(r['text'])[:40]}", q, [ev], dict(NOT_SAID),
                         [{"n": req["n"], "text": req["text"][:120], "points": req.get("points")}] if req else [],
                         "needs_evidence", "neutral", estimated=True, detail={"why": r.get("why", ""), "auto": bool(r.get("auto"))}))
    return rows


SPOT_TYPES = (T_NUM, T_PROMISE, T_ALT)
SPOT_RANK = {T_NUM: 0, T_PROMISE: 1, T_ALT: 2}  # 가중이 같으면: 문서 값이 있는 숫자 차이 → 약속 → A'


def _merge_same_spot(rows):
    """같은 발화 문장의 같은 숫자에서 나온 숫자 차이·약속·A' 재료를 한 행으로 합친다.
    예: "무상 유지보수 3년" — 숫자 대조 "틀림"(제안서 1년)과 RC5 "제안서에서 찾지 못한 약속"이 같은 곳이라 질문이 두 번 나감.
    남기는 행: 가중이 큰 것, 같으면 SPOT_RANK 순. 나머지의 근거는 합치고(같은 인용은 한 번) 종류는 also_types, key는 merged_keys에.
    같은 곳 = 발화 시각과 발화 인용이 같고, 숫자 행의 말한 조각(detail.said)이 약속 조각(detail.frag) 안에 있음."""
    spot = {}
    for r in rows:
        if r["type"] in SPOT_TYPES and r["said_at"] is not None:
            spot.setdefault((r["said_at"], r["speech_ref"].get("quote")), []).append(r)
    drop = set()
    for group in spot.values():
        if len(group) < 2:
            continue
        frags = [x["detail"].get("frag", "") for x in group if x["type"] == T_PROMISE]
        said = lambda x: x["detail"].get("said", "")
        # 숫자 행은 그 숫자가 약속 조각 안에 있을 때만 같은 곳으로 본다(같은 문장의 다른 숫자는 따로 둔다)
        same = [x for x in group if x["type"] == T_PROMISE
                or any(llm.norm(said(x)) and llm.norm(said(x)) in llm.norm(f) for f in frags)]
        if len(same) < 2 or not any(x["type"] == T_PROMISE for x in same):
            continue
        main = max(same, key=lambda x: (x["_weight"], -SPOT_RANK[x["type"]]))
        for x in same:
            if x is main:
                continue
            drop.add(id(x))
            main.setdefault("also_types", []).append(x["type"])
            main.setdefault("merged_keys", []).append(x["key"])
            have = {llm.norm(e["quote"]) for e in main["evidence_refs"]}
            main["evidence_refs"] += [e for e in x["evidence_refs"] if llm.norm(e["quote"]) not in have]
            if x.get("reason") and "reason" not in main:
                main["reason"] = x["reason"]
            main.setdefault("merged", []).append({"type": x["type"], "question": x["question"]})
    return [r for r in rows if id(r) not in drop]


def _merge_missed_number(rows):
    """빠뜨린 메시지(메시지 판정) 행의 숫자가 숫자 차이 행의 문서 값과 같으면, 빠뜨린 메시지 행을 숫자 차이 행에 합친다.

    왜: 11/30 데모 점검에서 "하루 370통"을 "삼백 통"으로 말하자 질문이 둘 나갔다 — 숫자 차이 "제안서에는 '370통'인데 '삼백 통'"과
      빠뜨린 메시지 "'하루 370통의 전화 상담이 줄어든다' 내용은 듣지 못했습니다". 원인이 같은 한 곳(틀린 숫자)이라 숫자 차이 질문
      하나로 묻고, 빠뜨린 메시지는 also_types·merged에 남긴다(_merge_same_spot과 같은 모양) (구현기록 171).
    같은 숫자 = 메시지 글의 숫자(값·단위)가 숫자 차이 행의 문서 조각(detail.doc_frag) 숫자와 같음. 숫자 없는 메시지는 그대로 둔다."""
    nums = [r for r in rows if r["type"] == T_NUM]
    drop = set()
    for r in rows:
        if r["type"] != T_MISSED or "message_id" not in r.get("detail", {}):
            continue
        mv = {(round(v, 6), u) for v, u, _ in C.numbers_in(r["detail"].get("text", ""))}
        if not mv:
            continue
        main = next((n for n in nums if {(round(v, 6), u) for v, u, _ in C.numbers_in(n["detail"].get("doc_frag", ""))} & mv), None)
        if main is None:
            continue
        drop.add(id(r))
        main.setdefault("also_types", []).append(r["type"])
        main.setdefault("merged_keys", []).append(r["key"])
        have = {llm.norm(e["quote"]) for e in main["evidence_refs"]}
        main["evidence_refs"] += [e for e in r["evidence_refs"] if llm.norm(e["quote"]) not in have]
        main.setdefault("merged", []).append({"type": r["type"], "question": r["question"]})
    return [r for r in rows if id(r) not in drop]


# ── I7 30초 카드 ─────────────────────────────────────────────
def number_cards(project, sents, reqs, texts):
    """RFP 숫자 조건마다 카드 1장(I7): 수치 · RFP 원문 · 제안서 대응 문장 · 리허설 발화 · "30초 답" 칸(빈칸, 사람이 씀).
    출력: [{id "C1", value(조건 글), frag, unit, bound, rfp_quote, requirement, requirement_refs, proposal(없으면 None),
           margin(boundary_of, 제안서 없으면 "제안서에 없음"), speech, answer_30s ""}]. 카드 수 = RFP 숫자 조건 수(설계 성공 기준).
    PM의 30초 답을 재는 것은 질의응답 쪽(연동)."""
    p = project or {}
    out = []
    for i, c in enumerate(rfp_conditions(p.get("rfp_text") or "")):
        prop = match_proposal(c, p.get("proposal_text") or "")
        link = link_requirements(c["text"], reqs)
        req = next((r for r in reqs if link and r.get("n") == link[0]["n"]), None)
        out.append({"id": f"C{i + 1}", "value": f"{c['frag']} {c['bound']}" if c["bound"] else c["frag"],
                    "frag": c["frag"], "unit": c["unit"], "bound": c["bound"], "rfp_quote": c["text"][:200],
                    "rfp_verified": llm.in_text(c["text"], texts.get("RFP", ""), 6),
                    "requirement": {"n": req["n"], "kind": req.get("kind"), "points": req.get("points")} if req else None,
                    "requirement_refs": link, "proposal": prop,
                    "margin": boundary_of(c, prop["value"]) if prop else "제안서에 없음",
                    "speech": find_speech(c["text"], sents, nums=[(c["value"], c["unit"])]),
                    "answer_30s": ""})
    return out


# ── 순서·이월 ────────────────────────────────────────────────
def _score(row, reqs):
    pts = next((r.get("points") for r in row["requirement_refs"] if r.get("points")), None)
    f = points_factor(pts, reqs)
    return {"score": round(f * row["_weight"], 3), "weight": row["_weight"], "points": pts, "points_factor": f}


def order_rows(rows):
    """순서: 이월(carried_from 있음) → 문서·발화 차이 재료(순서 점수 큰 순) → 전략 추정(estimated). 같은 점수면 발화 시각 순.
    결정기록 33: 추정 위험은 점수가 커도 문서 차이 재료 뒤."""
    return sorted(rows, key=lambda r: (r["carried_from"] is None, r["estimated"], -r["priority"]["score"],
                                       r["said_at"] if r["said_at"] is not None else 10 ** 9))


def carry_over(rows, prev_report):
    """I6 리허설 간 질문 이월: 이전 회차 qa_materials의 같은 key가 이번에도 나오면 "이월"(carried_from = 처음 나온 회차 id),
    이번에 안 나오면 "해소"(같은 차이가 다시 나오지 않음 = 말했거나 문서를 고침).
    출력: (rows, resolved [{key, type, question, carried_from}], prev_count). 이전 회차에 칸이 없으면(옛 리포트) prev_count None."""
    if not prev_report:
        return rows, [], None
    prev_rows = prev_report.get("qa_materials")
    if prev_rows is None:
        return rows, [], None
    pid = prev_report.get("id")
    # 한 행이 합친 재료의 key(merged_keys)로도 찾는다 — 1차엔 "숫자 차이 + 약속"이 한 행이었다가 2차에 숫자만 고쳐
    # "약속" 행만 남으면 주 key가 바뀌므로(_merge_same_spot), 주 key만 보면 해소 + 새 재료로 잘못 셈
    cur = {}
    for r in rows:
        for k in [r["key"]] + r.get("merged_keys", []):
            cur.setdefault(k, r)
    resolved = []
    for pr in prev_rows:
        origin = pr.get("carried_from") or pid
        hit = next((cur[k] for k in [pr["key"]] + pr.get("merged_keys", []) if k in cur), None)
        if hit is not None:
            # 여러 이전 행이 한 행으로 이어지면 처음 이은 것의 회차 id를 남긴다
            if hit.get("carried_from") is None:
                hit.update(carried_from=origin, status="이월", prev_id=pr.get("id"))
        else:
            # merged_keys: 이 행에 합쳐져 있던 재료(빠뜨린 메시지 등)도 함께 해소된 것 — 해소 목록에서 찾을 수 있게 남긴다(구현기록 171)
            resolved.append({"key": pr["key"], "type": pr.get("type"), "question": pr.get("question"),
                             "carried_from": origin, "prev_id": pr.get("id"), "merged_keys": pr.get("merged_keys", [])})
    return rows, resolved, len(prev_rows)


def rank_stability(rows, reqs, alt_weights, top=5):
    """가중을 바꿔도 상위 top개가 얼마나 남나(설계 3절 QM2 성공 기준 "표로 공개"). 출력: {이름: 겹친 개수}."""
    def tops(w):
        sc = []
        for r in rows:
            base = r["_weight"]
            wt = w.get(r["type"], base) if not (r["type"] == T_ALT and r.get("reason", {}).get("said")) else base
            f = r["priority"]["points_factor"]
            sc.append((r["carried_from"] is None, r["estimated"], -f * wt, r["key"]))
        return {x[3] for x in sorted(sc)[:top]}
    base = tops(WEIGHTS)
    return {name: len(base & tops(w)) for name, w in alt_weights.items()}


ALT_WEIGHTS = {"모두 1": {t: 1 for t in TYPES},
               "숫자·약속 2": {**WEIGHTS, T_NUM: 2, T_PROMISE: 2},
               "경계·산술 2": {**WEIGHTS, T_BOUND: 2, T_ARITH: 2}}


# ── QA1 평가위원 시선 · QA5 예비 장표 ─────────────────────────
def evaluator_view(reqs, rows, messages, sents, project):
    """QA1: 평가항목(RFP 요구사항) 순서로 두 줄 — "메모할 문장"(평가표에 옮겨 적을 수 있는 발화 한 문장 + 시각) /
    "물을 곳"(그 항목의 질문 재료 상위 2개). 등급·점수는 내지 않는다(하지 말 주장 2 "점수·등급 예측").
    메모할 문장: ① 그 항목과 이어진 전달된 메시지의 인용 ② 없으면 낱말 겹침 LINK_MIN 이상인 발화 문장 ③ 없으면 None"""
    msgs = {m.get("id"): m for m in (project or {}).get("messages", [])}
    out = []
    for r in sorted(reqs, key=lambda r: (r.get("pos", 10 ** 9), r.get("n") or 0)):
        memo = None
        for c in (messages or {}).get("checks", []):
            if not c.get("pass") or c.get("t") is None:
                continue
            m = msgs.get(c["id"], {})
            if any(x["n"] == r["n"] for x in link_requirements(c["text"] + " " + (m.get("quote") or ""), [r])):
                memo = {"quote": c["quote"][:120], "t": c["t"], "how": f"메시지 {c['id']} 인용"}
                break
        if memo is None:
            sp = find_speech(r["text"] + " " + (r.get("quote") or ""), sents)
            if sp["said"]:
                memo = {"quote": sp["quote"], "t": sp["t"], "how": f"낱말 겹침 {sp['overlap']}"}
        ask = [{"id": x["id"], "type": x["type"], "question": x["question"]}
               for x in rows if any(q.get("n") == r["n"] for q in x["requirement_refs"])][:2]
        lines = [f"메모할 문장: {memo['quote']} ({_mmss(memo['t'])})" if memo else "메모할 문장: 발표에서 찾지 못함",
                 "물을 곳: " + (" / ".join(a["question"] for a in ask) if ask else "질문 재료 없음")]
        out.append({"requirement": {"n": r["n"], "text": r["text"][:120], "points": r.get("points")},
                    "memo": memo, "ask": ask, "lines": lines})
    return out


def _slide_at(t, slides):
    for s in slides or []:
        if s.get("start") is not None and s.get("end") is not None and s["start"] <= t < s["end"]:
            return s["n"]
    return None


def backup_slides(rows, slides_info, project):
    """QA5: 슬라이드마다 걸린 질문 재료 수를 세어, BACKUP_MIN개 이상인 장 뒤에 "질의응답용 예비 장표(부록)" 후보와
    넣을 근거 문장(제안서·RFP 원문)을 추천. 재료의 장: 발표 자료 근거의 slide → 없으면 발화 시각이 든 장(report.slides).
    출력: [{after_slide, title, count, materials [id], evidence [{source, quote}] 최대 3, why}] 최대 BACKUP_TOP장."""
    titles = {s["n"]: s.get("title", "") for s in slides_info or []}
    per = {}
    for r in rows:
        n = next((e["slide"] for e in r["evidence_refs"] if e.get("slide")), None)
        if n is None and r["said_at"] is not None:
            n = _slide_at(r["said_at"], slides_info)
        if n is not None:
            per.setdefault(n, []).append(r)
    out = []
    for n, rs in per.items():
        if len(rs) < BACKUP_MIN:
            continue
        ev, seen = [], set()
        for r in rs:
            for e in r["evidence_refs"]:
                if e["source"] in ("제안서", "RFP") and llm.norm(e["quote"]) not in seen:
                    seen.add(llm.norm(e["quote"]))
                    ev.append({"source": e["source"], "quote": e["quote"]})
        out.append({"after_slide": n, "title": titles.get(n, ""), "count": len(rs), "materials": [r["id"] for r in rs],
                    "evidence": ev[:3], "score": round(sum(r["priority"]["score"] for r in rs), 3),
                    "why": f"질문 재료 {len(rs)}개가 걸린 장 — 뒤에 근거 장표를 준비"})
    out.sort(key=lambda x: (-x["count"], -x["score"], x["after_slide"]))
    return out[:BACKUP_TOP]


# ── 묶기 ────────────────────────────────────────────────────
def build(project, report, prev_report=None, msgs_in=None):
    """리포트 조각(숫자 대조·메시지·용어·규정 점검·슬라이드)에서 질문 재료와 딸린 칸을 만든다.

    입력: project 발표 건, report 지금까지 만든 리포트 dict(transcript·crosscheck·messages·terms·rule_checks·slides·coverage),
          prev_report 같은 발표 건의 앞 회차 리포트(I6 이월), msgs_in 꼭 전달할 메시지(발표 건, 인용·장 번호)
    출력: {"qa_materials": [행], "qa_materials_info": {...}, "qa_cards": [I7], "evaluator_view": [QA1], "backup_slides": [QA5]}
          발표 건이 없으면 qa_materials [] 등 빈 값
    근거 칸이 빈 행은 넣지 않는다(설계 QM4 성공 기준 "근거 칸이 빈 행 0") — 버린 수는 info.dropped_no_evidence
    """
    empty = {"qa_materials": [], "qa_materials_info": None, "qa_cards": [], "evaluator_view": [], "backup_slides": []}
    if not project:
        return empty
    sents = report.get("transcript") or []
    texts = _texts(project, sents)
    reqs = requirements(project)
    cards = number_cards(project, sents, reqs, texts)
    msgs_in = msgs_in if msgs_in is not None else (project.get("messages") or [])
    rows = (_from_numbers(report.get("crosscheck"), sents, texts, reqs)
            + _from_rules(report.get("rule_checks"), sents, texts, reqs)
            + _from_messages(report.get("messages"), project, texts, reqs, msgs_in)
            + _from_coverage(report.get("coverage"), reqs, texts, sents)
            + _from_documents(project, sents, texts, reqs, cards)
            + _from_terms(report.get("terms"), sents, texts, reqs)
            + _from_risks(project, texts, reqs))
    # 같은 key는 하나만(앞의 것 = 더 구체적인 출처가 먼저 오게 위 순서를 둠)
    seen, uniq = set(), []
    number_quotes = {}
    for r in rows:
        # 같은 제안서 수치를 여러 번 말했으면 검증된 인용 중 문맥 겹침이 큰 발화를 고른다.
        # key 중복 제거와 점수·순위 계산에는 기존 행을 그대로 쓴다.
        order = r.pop("_quote_order", None)
        if order is not None and (r["key"] not in number_quotes or order > number_quotes[r["key"]][0]):
            number_quotes[r["key"]] = (order, r)
        if r["key"] in seen:
            continue
        seen.add(r["key"])
        uniq.append(r)
    uniq = _merge_missed_number(_merge_same_spot(uniq))
    kept = [r for r in uniq if r["evidence_refs"]]
    dropped = len(uniq) - len(kept)
    people = qa.panel(project.get("bid_type", "모름"), project.get("domain"))[0]
    by_n = {r.get("n"): r for r in reqs}
    for r in kept:
        kind = r.pop("kind", None) or next((by_n.get(x["n"], {}).get("kind") for x in r["requirement_refs"]), None)
        r["question_type"] = _qtype(r["type"], kind)
        ps = _persona(people, kind, r["question_type"])
        r.update(persona=ps.get("id"), persona_name=ps.get("name"), parent_question_id=None, practice="안 물음",
                 status="새로 나옴", carried_from=None)
        r["priority"] = _score(r, reqs)
    kept, resolved, prev_count = carry_over(kept, prev_report)
    kept = order_rows(kept)
    stability = rank_stability(kept, reqs, ALT_WEIGHTS) if len(kept) > 5 else None
    kept = kept[:MAX_ROWS]
    for i, r in enumerate(kept):
        r["id"] = f"QM-{i + 1:03d}"
        r["rank"] = i + 1
        r.pop("_weight", None)
        # 다른 재료와 합쳐진 장면은 각 근거가 같은 시각을 가리켜야 한다.
        if r["key"] in number_quotes and not r.get("merged"):
            quote = number_quotes[r["key"]][1]
            for field in ("question", "detail", "speech_ref", "said_at", "evidence_refs"):
                r[field] = quote[field]
    # 행 안의 칸 순서를 형식 설명(모듈 맨 위) 순서로 맞춘다 — 사람이 report.json을 열어 읽기 쉽게
    order = ("id", "rank", "type", "question", "question_type", "requirement_refs", "evidence_refs", "speech_ref", "said_at",
             "status", "answer_status", "practice", "priority", "carried_from", "persona", "persona_name", "attitude",
             "parent_question_id", "estimated", "key", "also_types", "merged_keys", "merged")
    kept = [{**{k: r[k] for k in order if k in r}, **{k: v for k, v in r.items() if k not in order}} for r in kept]
    info = {"count": len(kept), "by_type": {t: sum(r["type"] == t for r in kept) for t in TYPES if any(r["type"] == t for r in kept)},
            "dropped_no_evidence": dropped, "max_rows": MAX_ROWS, "weights": dict(WEIGHTS), "reasoned_weight": REASONED_WEIGHT,
            "carried": sum(r["carried_from"] is not None for r in kept), "resolved": resolved,
            "prev_count": prev_count,
            "resolve_rate": round(len(resolved) / prev_count, 3) if prev_count else None,
            "top5_stability": stability, "estimated_last": True, "llm": False}
    out = {"qa_materials": kept, "qa_materials_info": info, "qa_cards": cards,
           "evaluator_view": evaluator_view(reqs, kept, report.get("messages"), sents, project),
           "backup_slides": backup_slides(kept, report.get("slides"), project)}
    if report.get("questions"):
        out["questions"] = link_questions(report["questions"], kept)
    return out



# 문서끼리 재료만 미리 (구현기록 184, 12/1 꼬리 질문 담당 요청): 리포트는 영상 받아 적기(4~5분 영상에 약 60초)가 끝나야 나오는데,
# 사용자가 리포트를 안 보고 바로 꼬리 질문으로 갈 수 있다. 요건 경계·RFP와 다른 제안(문서)·산술·위험한 곳은 발표 말이 필요 없으므로
# 자료(RFP·제안서·슬라이드)를 올린 직후에 만들 수 있다. 같은 build를 빈 리포트로 불러 계산 규칙을 한 곳에 둔다.
# key는 리포트의 qa_materials와 같은 규칙이라, 리포트가 오면 key로 같은 재료를 이어 붙일 수 있다(id·rank는 그때 다시 매겨짐)
DOC_STAGE = "documents"


def build_documents(project):
    """발표 전(영상 없이) 문서끼리 질문 재료: {stage, qa_materials, qa_materials_info, qa_cards}.

    발표를 아직 안 했으므로 speech_ref·said_at은 null(빈 전사로 만들면 '말하지 않음'으로 나와 틀린 정보가 된다).
    qa_cards의 speech도 같은 이유로 null. 발표 건이 없거나 문서가 없으면 빈 목록."""
    out = build(project, {}, msgs_in=[])
    rows = out.get("qa_materials") or []
    for r in rows:
        r["speech_ref"], r["said_at"] = None, None
    for c in out.get("qa_cards") or []:
        c["speech"] = None
    info = dict(out.get("qa_materials_info") or {})
    if info:
        info["stage"] = DOC_STAGE
    return {"stage": DOC_STAGE, "qa_materials": rows, "qa_materials_info": info or None, "qa_cards": out.get("qa_cards") or []}

QUESTION_LINK_MIN = 3  # 리포트 예상 질문 ↔ 질문 재료를 같은 질문으로 볼 낱말 겹침 수 [설계값 — 질문 글이 재료보다 길어 LINK_MIN 2보다 높게]


def link_questions(questions, materials):
    """리포트 예상 질문(코칭 LLM, questions[])마다 가장 가까운 질문 재료를 찾아 원문 확인된 근거를 붙인다 (결정 7·결정기록 40).

    왜: 예상 질문의 basis("재료2; 전사문 170초 …")는 LLM이 쓴 글이라 원문과 맞대 보지 않았다. 질문 재료는 근거마다 원문 일치를
        확인했으므로, 같은 주제의 재료가 있으면 그 근거를 쓰고, 없으면 "근거 확인 안 됨"으로 정직하게 표시한다.
    같은 질문: 질문 글 ↔ 재료 질문 글의 낱말 겹침이 QUESTION_LINK_MIN 이상(재료와 같은 숫자가 질문에 있으면 LINK_MIN 2 이상)인 것 중
      가장 많이 겹친 재료. 재료 질문에 숫자가 있으면 그 숫자가 질문에도 있어야 함. 근거 인용(긴 발화·문서 문장)은 겹침에 넣지 않는다 —
      11/30 데모 점검에서 인용까지 넣었더니 "개인정보 재식별" 질문이 "370통" 재료에 붙었다 (구현기록 172)
    출력: 질문 복사본에 material_id · evidence_refs(재료 것 그대로) · basis_status("질문 재료 근거" / "근거 확인 안 됨") 추가.
          원래 칸(perspective·stance·q·direction·basis)은 그대로 — 화면이 깨지지 않게 칸만 더함
    """
    out = []
    for q in questions or []:
        if not isinstance(q, dict):
            out.append(q)
            continue
        text = q.get("q") or ""
        qn = {(round(v, 6), u) for v, u, _ in C.numbers_in(text)}
        best, best_o = None, 0
        for m in materials or []:
            mn = {(round(v, 6), u) for v, u, _ in C.numbers_in(m.get("question", ""))}
            if mn and not (mn & qn):
                continue  # 재료가 숫자 질문인데 그 숫자가 이 질문에 없음 → 다른 질문
            o = _overlap(text, m.get("question", ""))
            need = LINK_MIN if (mn & qn) else QUESTION_LINK_MIN
            if o >= need and o > best_o:
                best, best_o = m, o
        if best is not None:
            out.append({**q, "material_id": best["id"], "evidence_refs": best.get("evidence_refs", []), "basis_status": "질문 재료 근거"})
        else:
            out.append({**q, "material_id": None, "evidence_refs": [], "basis_status": "근거 확인 안 됨"})
    return out
