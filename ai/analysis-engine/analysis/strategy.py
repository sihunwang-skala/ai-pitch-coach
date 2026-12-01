"""발표 전략 만들기 (검토 N1).

입력: RFP, 우리 회사 정보(강점·실적·협력 업체), 경쟁사 정보(공개 정보 수준), 제안서 요약(선택)
출력: 요구사항·배점, 충족 방법과 실적, 경쟁사 대비 차별점, 요구사항을 넘는 추가 제안, 위험한 곳, 꼭 전달할 메시지, 발표 흐름, 공식 용어

뽑는 항목은 방산 제안 실무자 인터뷰(11/4)의 제안 전략 순서를 따랐다:
RFP 요구사항 식별 → 어떤 강점으로 제시할지 → 실적으로 요구사항을 어떻게 충족하는지 → 경쟁사보다 나은 점 → 요구사항을 넘는 추가 충족·추가 제안.

두 단계로 묻는다.
1. RFP만 읽고 요구사항·배점·공식 용어를 뽑는다. RFP가 길면 묶음으로 나눠 묻고 합친다. 요구사항마다 RFP 원문 인용을 내게 하고 코드가 확인한다.
2. 1단계 요구사항 + 회사·경쟁사 정보로 전략을 짠다. 회사 정보에 없는 실적을 지어내지 않게, 근거는 회사 정보 인용으로 내게 하고 확인한다.

1단계 보강(구현기록 132, 결정기록 33 검증 중심): 평가 항목 배점표는 LLM이 아니라 코드가 읽고(score_table — 서류·발표 열, 붙은 숫자 나누기,
합계 검사), RFP 요구사항 번호 줄(req_rows)로 LLM이 빠뜨린 요구사항을 채우고, 요구사항마다 평가 항목·배점을 잇는다(map_items).
추적 표·레지스트리(coverage·registry)는 rfp_basis로 같은 기준을 쓴다.

알려진 한계: 근거 인용은 "회사 정보에 그 구절이 있음"까지만 확인한다. 요구사항과 관련 있는지는 사람이 봐야 한다 (구현기록 16).
범위 (11/6, 결정기록 13): 지금 발표 코칭의 입력은 발표 영상·자료·스크립트이고 메시지는 messages.py가 자동 추출한다.
이 전략 만들기는 RFP가 있을 때 쓰는 선택 기능이다.

브리핑 업무 지도와의 대응 (결정기록 15):
- 1단계 = "4-2 RFP 분석". 요구사항마다 종류(kind)를 붙인다. 종류는 하위 항목 "4-2-3 기술 요구 분석", "4-2-4 운영 요구 분석",
  "4-2-5 보안 요구 분석", "4-2-6 제약 사항 분석"을 따랐고, 꼬리 질문에서 평가위원 관점별 재료로 쓴다(qa.py).
- 2단계 = "4-4 제안 전략 수립". "4-4-1 고객 가치 정의"(customer_value), "4-4-2 차별화 전략"(differentiators),
  "4-4-3 경쟁 대응 전략"(competitive), "4-4-4 메시지 전략"(messages).
"""
import re

from . import llm
from .retrieve import pick

# 요구사항 종류 ("4-2 RFP 분석"의 하위 항목을 따름). 기능·사업은 하위 항목에 없지만 RFP에 흔해서 더했다
REQ_KINDS = ["기능", "기술", "운영", "보안", "제약", "사업", "기타"]

# 1단계 답 형식: 요구사항(문장·종류·배점·RFP 인용), 공식 용어, 평가 방법(낙찰 방법·기술/가격 배점·발표 평가·평가위원)
REQ_SCHEMA = {"type": "object", "properties": {
    "requirements": {"type": "array", "items": {"type": "object", "properties": {
        "text": {"type": "string"}, "kind": {"type": "string", "enum": REQ_KINDS},
        "points": {"type": "number"}, "quote": {"type": "string"}},
        "required": ["text", "kind", "points", "quote"]}},
    "terms": {"type": "array", "items": {"type": "string"}},
    "evaluation": {"type": "object", "properties": {
        "found": {"type": "boolean"}, "method": {"type": "string"}, "tech_points": {"type": "number"},
        "price_points": {"type": "number"}, "presentation": {"type": "string"}, "evaluators": {"type": "string"},
        "quote": {"type": "string"}},
        "required": ["found", "method", "tech_points", "price_points", "presentation", "evaluators", "quote"]}},
    "required": ["requirements", "terms", "evaluation"]}
REQ_SYSTEM = """너는 공공·기업 사업 제안 전문가다. RFP(제안요청서) 일부를 받는다.
- requirements: 발주처가 요구하는 것을 하나씩 한 문장으로. 숫자 조건(기간, 비율, 성능)은 그대로 넣는다. 평가 배점이 적혀 있으면 points에, 없으면 0.
  quote에는 그 요구가 적힌 RFP 구절을 고치지 말고 그대로 복사한다(10~60자).
  kind: 기능(만들 기능·서비스) / 기술(성능·정확도·정답률·응답 속도 같은 수치 목표, 구조·연동·기술 방식) / 운영(유지보수·교육·장애 대응·운영 절차) / 보안(보안·개인정보·인증) /
  제약(기간·예산·인력·장소·법규처럼 지켜야 할 조건) / 사업(수행 실적·사업 관리·효과) / 기타.
- terms: 사업명·시스템명처럼 발표에서 그대로 써야 할 공식 용어 (최대 6개).
- evaluation: 이 부분에 평가 방법(낙찰자 결정 방법, 기술·가격 배점, 발표 평가 여부, 평가위원 구성)이 적혀 있으면 found=true와 내용을, 없으면 found=false.
  method 예: "협상에 의한 계약". tech_points·price_points는 적힌 숫자, 없으면 0. quote는 평가 방법이 적힌 구절 그대로(10~60자).
RFP에 없는 요구를 지어내지 마라. 한국어로 답한다."""

# 2단계 답 형식: 고객 가치, 충족 방법(+회사 정보 인용), 차별점, 경쟁 대응, 추가 제안, 위험한 곳, 꼭 전달할 메시지, 발표 순서
PLAN_SCHEMA = {"type": "object", "properties": {
    "customer_value": {"type": "array", "items": {"type": "object", "properties": {
        "text": {"type": "string"}, "req": {"type": "integer"}}, "required": ["text", "req"]}},
    "plans": {"type": "array", "items": {"type": "object", "properties": {
        "req": {"type": "integer"}, "how": {"type": "string"}, "evidence": {"type": "string"}},
        "required": ["req", "how", "evidence"]}},
    "differentiators": {"type": "array", "items": {"type": "object", "properties": {
        "text": {"type": "string"}, "vs": {"type": "string"}}, "required": ["text", "vs"]}},
    "competitive": {"type": "array", "items": {"type": "object", "properties": {
        "rival_strength": {"type": "string"}, "response": {"type": "string"}},
        "required": ["rival_strength", "response"]}},
    "extras": {"type": "array", "items": {"type": "object", "properties": {
        "text": {"type": "string"}, "req": {"type": "integer"}}, "required": ["text", "req"]}},
    "risks": {"type": "array", "items": {"type": "object", "properties": {
        "req": {"type": "integer"}, "text": {"type": "string"}, "why": {"type": "string"}},
        "required": ["req", "text", "why"]}},
    "messages": {"type": "array", "items": {"type": "object", "properties": {
        "text": {"type": "string"}, "why": {"type": "string"}}, "required": ["text", "why"]}},
    "flow": {"type": "array", "items": {"type": "string"}}},
    "required": ["customer_value", "plans", "differentiators", "competitive", "extras", "risks", "messages", "flow"]}
PLAN_SYSTEM = """너는 사업 제안 발표 전략가다. RFP 요구사항 목록(번호, 배점)과 우리 회사 정보, 경쟁사 정보를 받는다. 고객(발주처) 입장에서 생각한다.
- customer_value: 고객(발주처)이 이 사업으로 얻고 싶은 것 2~4개. RFP 요구사항에서 읽어 낸다(사업 목적, 해결하려는 문제, 기대 효과). 관련 요구사항 번호(req), 없으면 0.
- plans: 배점이 큰 요구사항부터, 요구사항 번호(req)마다 우리가 충족하는 방법(how)과 근거가 되는 실적(evidence). evidence는 회사 정보에 적힌 구절을 그대로 복사한다(10~60자). 회사 정보에 근거가 없으면 evidence는 빈 문자열.
- differentiators: 경쟁사보다 나은 점과 비교 대상(vs). 경쟁사 정보가 없으면 빈 목록.
- competitive: 경쟁사가 우리보다 강한 점(rival_strength)과 그것을 어떻게 메우거나 다른 장점으로 넘어설지(response). 예: "기술은 뒤지지만 대규모 운영 경험과 가격으로 넘어선다". 경쟁사 정보가 없으면 빈 목록.
- extras: 요구사항을 넘어서는 추가 충족·추가 제안 (회사 정보로 할 수 있는 것만). 관련 요구사항 번호(req), 없으면 0.
- risks: 평가위원이 따질 만한 위험한 곳. 요구사항과 다르게 제안하거나 덜 충족하는 곳, 근거(실적)가 없는 곳. 관련 요구사항 번호(req)와 이유(why).
- messages: 이 발표에서 꼭 전달할 메시지 3~7개. 한 문장씩, 숫자가 있으면 넣는다. 배점이 큰 요구사항과 차별점을 우선한다. why는 고른 이유.
- flow: 발표 순서 제안 (슬라이드 제목 수준, 5~10개).
회사 정보에 없는 실적·숫자를 지어내지 마라. 한국어로 짧게 쓴다."""


# ── 배점표 추출 (구현기록 132, 핵심메시지 고도화 3절 "배점표 추출", 결정기록 33) ─────────────────────────────
# 왜 코드로: 평가 항목 배점은 메시지 순위·배점 가중 커버리지·질문 우선순위가 모두 기대는 "점수 단위"다. LLM이 표를 읽어
#   points에 옮기면 숫자를 틀리거나 지어낼 수 있고 확인할 길이 없다 → 표의 줄을 코드로 찾아 숫자를 직접 읽고, 합계가 표의
#   계·총점과 맞는지 검사한다(맞지 않으면 경고). LLM 1단계(요구사항·용어·평가 방법)는 그대로 두고 결과에 배점을 붙인다.
# 붙은 숫자: pypdf로 서류·발표 두 배점 열이 있는 표를 뽑으면 "30 10"이 "3010"처럼 한 덩어리로 나오는 일이 있다(멘토 샘플 RFP에서
#   확인, 숫자는 내부 노트에만). 가능한 나누기를 모두 놓고 열 합계가 계 줄과 맞는 나누기가 하나뿐일 때만 나눈다(_solve_split).
# 형식: 줄마다 "평가 항목 이름 + 배점(1~2개) + 주요 평가 내용". PDF가 칸마다 줄을 바꾼 표("사업 이해도" / "15" / "현황…")도 받는다.
#   표가 없고 "(배점 15점)"처럼 줄 안에 적은 RFP(web/samples/hanbit_rfp.txt 꼴)는 그 줄들을 항목으로 본다.
DOC_COL = re.compile(r"서류|제안서\s*평가")            # 서류 배점 열 이름
PRES_COL = re.compile(r"발표|PT|프레젠테이션|구두")      # 발표 배점 열 이름
TOTAL_NAMES = ("합계", "총계", "총점", "계")            # 계 줄 (정확히 이 이름일 때만)
SUB_NAMES = ("소계",)
_NUM_TOK = r"(?:\d+(?:\.\d+)?|[-–—])"                  # 배점 칸: 숫자 또는 빈 칸 표시(-)
# 배점 숫자 바로 뒤가 단위면 배점이 아님("15분", "90%"). 단, 단위 글자 뒤에 한글이 이어지면 설명 글("15 분석의…")이라 배점으로 본다
_NOT_UNIT = r"(?!\s?(?:%|분|개월|명|시간|일|년|건|원|배|초|회|개|곳|쪽)(?![가-힣]))"
_ROW_RE = re.compile(
    r"^\s*(?:[①-⑳]|\(?\d{1,2}[.)]|[가-하][.)]|[-•·▪■□○●ŸüØ▶◆◇])?\s*"
    rf"(?P<name>[^\d\n]{{2,40}}?)\s*(?P<nums>{_NUM_TOK}(?:\s+{_NUM_TOK}){{0,2}}){_NOT_UNIT}(?:\s*(?P<jeom>점(?![가-힣])))?"
    r"(?P<gap>\s*)(?P<desc>[^\d\s].*)?$")


class _RowRe:
    """배점 줄 판정: 정규식(_ROW_RE) + 오탐 거르기. match()가 None이면 배점 줄이 아님.

    거르는 것 (실제 RFP 3개의 배점표 근처 줄 모양을 글자를 가린 채 보고 정함, 구현기록 132):
    ① 숫자 바로 뒤에 한글이 빈칸 없이 붙음("3개년", "2단계") — 낱말 속 숫자. 단, 줄 전체에 빈칸이 없으면(pypdf가 띄어쓰기를
       잃은 글 "사업이해도15현황…") 붙은 것을 허용 ② 설명이 ) , ~ . 같은 문장부호로 시작("1)", "9,999") ③ 이름이 -·~·(로 끝나거나
       ※가 있음(요구사항 번호 "SFR-001"의 "SFR-", 주석 줄)
    """

    def match(self, s):
        m = _ROW_RE.match(s)
        if not m:
            return None
        name, desc = m.group("name").strip(), m.group("desc") or ""
        if desc and not m.group("gap") and not m.group("jeom") and re.match(r"[가-힣]", desc) and " " in s.strip():
            return None
        if desc and re.match(r"[),~.\]:%/]", desc):
            return None
        if re.search(r"[-~(]$", name) or "※" in name:
            return None
        return m


ROW_RE = _RowRe()
INLINE_RE = re.compile(r"배점\s*(\d+(?:\.\d+)?)\s*점")
# 표 앞 제목의 총점("5. 평가 기준 (기술 80점)"), 문서 전체의 기술 배점("기술평가 90점", "기술 80점+가격 20점")
DECLARED_RE = re.compile(r"기술\s*(?:평가|능력\s*평가)?\s*(?:점수)?\s*[:：]?\s*(\d+(?:\.\d+)?)\s*점")
NEAR_TOTAL_RE = re.compile(r"(\d+(?:\.\d+)?)\s*점\s*(?:만점)?\s*\)?\s*$|총\s*(\d+(?:\.\d+)?)\s*점|(\d+(?:\.\d+)?)\s*점\s*만점")
# 공공 SW 사업 요구사항 번호의 분류 머리(행정안전부 제안요청서 작성 안내의 요구사항 분류). 종류(kind)와 검색 보충 낱말로 쓴다
ID_RE = re.compile(r"\b([A-Z]{3})\s*-\s*(\d{2,4})\b")
ID_KIND = {"SFR": "기능", "PER": "기술", "INR": "기술", "DAR": "기술", "TER": "기술", "ECR": "기술", "QUR": "기술",
           "SER": "보안", "COR": "제약", "PMR": "사업", "PSR": "운영", "SIR": "기술"}
# 보충 낱말 [설계값]: 기능·성능·보안 요구는 평가표에서 보통 "기술 방안·기술 및 기능" 같은 기술 항목으로 평가하고,
# 관리·지원 요구는 "수행 계획·프로젝트 관리·지원" 항목으로 평가한다. BM25가 "개인정보 보호" ↔ "보안"처럼 낱말이 다른 짝을
# 놓치지 않게 요구사항 글에 덧붙여 평가 항목을 찾는다(요구사항 글 자체는 바꾸지 않음)
ID_HINTS = {"SFR": "기능 기술", "PER": "성능 기술", "INR": "인터페이스 연계 기술", "DAR": "데이터 기술", "TER": "테스트 시험 품질",
            "ECR": "장비 구성 기술", "QUR": "품질 기술", "SER": "보안 기술", "COR": "제약 관리", "PMR": "수행 관리 일정 계획",
            "PSR": "지원 교육 운영 유지", "SIR": "시스템 기술"}


def _clean(text):
    """PDF 글의 제어 문자(띄어쓰기 자리에 남은 \\x01 등)를 빈칸으로. 쪽 경계 \\f는 남긴다(search.pages_of가 씀)."""
    return re.sub(r"[\x00-\x08\x0b\x0e-\x1f]", " ", text or "")


def _num(tok):
    """배점 칸 글자 → 숫자. 빈 칸 표시(-)는 None."""
    return None if tok in "-–—" else float(tok)


def _splits(tok, total=None):
    """붙은 숫자 한 덩어리를 두 칸으로 나누는 모든 방법 [(서류, 발표)].

    앞자리 0은 숫자 "0" 하나일 때만(“05”는 안 됨), 각 칸은 total(알면) 이하. 소수점은 칸 안에만("102.5" → 10 / 2.5).
    """
    out = []
    for i in range(1, len(tok)):
        a, b = tok[:i], tok[i:]
        if any(not re.fullmatch(r"0|[1-9]\d*(?:\.\d+)?|0\.\d+", x) for x in (a, b)):
            continue
        va, vb = float(a), float(b)
        if total is not None and (va > total or vb > total):
            continue
        out.append((va, vb))
    return out


def _solve_split(rows, targets):
    """두 열 표에서 숫자가 한 덩어리로 붙은 줄을 열 합계에 맞게 나눈다.

    입력: rows [{"opts": [(서류, 발표, 붙었나)], …}], targets [(서류 합계, 발표 합계), …] (계 줄이 붙어 나오면 나누기 후보 여럿)
    출력: (고른 [(서류, 발표, 붙었나)] 또는 None, 해의 수(2 이상이면 2로 셈), 고른 목표)
    방법: 줄마다 고를 수 있는 값으로 열 합계를 쌓는 동적 계획법. 0.1점 단위 정수로 바꿔 더한다(소수 배점 2.5 등).
    해가 정확히 하나일 때만 믿는다 — 둘 이상이면 어느 나누기가 맞는지 표만으로 알 수 없어 사람이 보게 한다
    """
    best, count, goal = None, 0, None
    for td, tp in targets:
        t = (round(td * 10), round(tp * 10))
        states = {(0, 0): (1, None)}  # (서류 합, 발표 합) → (해의 수, 거꾸로 따라갈 고른 값 목록)
        for r in rows:
            nxt = {}
            for (sd, sp), (c, path) in states.items():
                for d, p, j in r["opts"]:
                    k = (sd + round((d or 0) * 10), sp + round((p or 0) * 10))
                    if k[0] > t[0] or k[1] > t[1]:
                        continue
                    pc, pp = nxt.get(k, (0, None))
                    nxt[k] = (min(2, pc + c), pp if pp is not None else (path, (d, p, j)))
            states = nxt
        if t in states:
            c, path = states[t]
            count += c
            if best is None:
                seq = []
                while path:
                    path, v = path
                    seq.append(v)
                best, goal = list(reversed(seq)), (td, tp)
    return best, min(count, 2), goal


def _table_zone(lines, h):
    """h번째 줄(배점 머리글) 아래로 표 줄을 모은다. 칸마다 줄이 바뀐 표는 "이름 줄 + 숫자만 있는 줄"을 한 줄로 붙인다.

    출력: [(원문 줄 번호, 글)] — 숫자만 있는 줄을 앞 줄에 붙였으면 앞 줄 번호. 끝: 새 절 제목("6. 제안 발표"),
    또는 표 줄이 아닌 줄이 4개 이어질 때(설명 글이 2~3줄 넘게 이어지는 표는 드묾 [설계값]).
    """
    out, misses = [], 0
    i = h + 1
    while i < len(lines):
        s = lines[i].strip()
        i += 1
        if not s:
            continue
        nums_only = re.fullmatch(rf"{_NUM_TOK}(?:\s+{_NUM_TOK}){{0,2}}\s*점?", s)
        if nums_only and out and not ROW_RE.match(out[-1][1]):
            out[-1] = (out[-1][0], out[-1][1] + " " + s)  # "사업 이해도" / "15" → "사업 이해도 15"
            misses = 0
            continue
        if ROW_RE.match(s):
            out.append((i, s))
            misses = 0
            continue
        if out and re.match(r"^\d{1,2}\.\s*[가-힣]", s) and any(ROW_RE.match(x) for _, x in out):
            break  # 다음 절 제목
        out.append((i, s))
        misses += 1
        if misses >= 4 and any(ROW_RE.match(x) for _, x in out):
            break
    while out and not ROW_RE.match(out[-1][1]):
        out.pop()  # 표 뒤에 붙은 글 줄
    return out


def _declared_near(lines, h, text):
    """표의 총점 표시: 머리글 위 6줄 안의 "(기술 80점)"·"총 100점", 없으면 문서 전체의 "기술평가 90점". 출력: (값, 근거 글) 또는 (None, "")."""
    for j in range(h, max(-1, h - 7), -1):
        s = lines[j].strip()
        m = DECLARED_RE.search(s) or NEAR_TOTAL_RE.search(s)
        if m:
            v = next(g for g in m.groups() if g)
            return float(v), s
    m = DECLARED_RE.search(text or "")
    return (float(m.group(1)), m.group(0)) if m else (None, "")


def score_table(text):
    """RFP 글에서 평가 항목 배점표를 코드로 읽는다 (LLM 안 씀, 매번 같은 답).

    출력: {"items": [{id E1…, name, parent, points_doc, points_pres, points, desc, quote, line, page, joined, kind}],
           "columns": 1|2, "total_doc", "total_pres", "declared", "declared_quote", "sum_doc", "sum_pres",
           "sum_ok": True/False/None(비교할 총점 없음), "source": "표"|"줄 안 배점"|None, "warnings": [문장]}
      - points_doc: 서류(배점 열이 하나면 그 열), points_pres: 발표 배점 열(열이 하나면 None — 배점표_정답 규칙 3과 같음)
      - points: 그 항목 배점 합(서류 + 발표, 하나뿐이면 그 값). 큰 항목(부모)은 items에 남기되 parent 칸으로 아래 항목과 잇고
        합계에서는 뺀다(leaf=False)
      - joined: 붙은 숫자를 나눴으면 원래 글자("3010"), 아니면 None
    합계 검사: 아래 항목(leaf) 합 vs 계 줄(있으면) → 없으면 표 위 총점("기술 80점") → 없으면 None.
      두 열이면 열마다. 맞지 않으면 warnings에 "배점 합계 … ≠ …" (사람이 표를 다시 보게)
    한계: 머리글에 "배점"이 없는 표, 한 줄에 항목이 둘 이상인 표, 세 열 이상(서류·발표·정량 따로)은 못 읽거나 앞 두 열만 읽는다.
          쪽 번호는 글에 쪽 경계(\\f)가 있을 때만(search.pages_of)
    """
    from .search import pages_of
    text = _clean(text)
    lines = text.replace("\f", "\n").split("\n")
    page_at = pages_of(text)
    starts = [0]
    for ln in lines:
        starts.append(starts[-1] + len(ln) + 1)
    res = {"items": [], "columns": 1, "total_doc": None, "total_pres": None, "declared": None, "declared_quote": "",
           "sum_doc": None, "sum_pres": None, "sum_ok": None, "source": None, "warnings": []}
    heads = [i for i, ln in enumerate(lines) if "배점" in ln and re.search(r"평가|항목|구분", ln) and len(ln.strip()) <= 80
             and not INLINE_RE.search(ln)]
    best = None
    for h in heads:
        zone = _table_zone(lines, h)
        rows = [(n, s, ROW_RE.match(s)) for n, s in zone]
        # 배점 줄이 가장 많은 머리글. 같으면 뒤 머리글(제목 줄 "평가 항목 및 배점 (총 60점)" 바로 아래 진짜 머리글 줄)
        n_rows = sum(1 for _, _, m in rows if m)
        if n_rows >= 2 and (best is None or n_rows >= best[2]):
            best = (h, rows, n_rows)
    if best is None:
        return _inline_points(text, lines, page_at, starts, res)
    h, rows, _ = best
    head_zone = " ".join(lines[h:h + 3])
    declared, dq = _declared_near(lines, h, text)
    res["declared"], res["declared_quote"], res["source"] = declared, dq, "표"
    # ── 1) 줄 → 항목 후보 (이름·배점 글자·설명). 숫자 없는 줄은 앞 항목 설명에 잇거나(설명이 줄 바꿈됨) 다음 항목들의 부모 이름
    parsed, pending_parent = [], None
    for k, (n, s, m) in enumerate(rows):
        if not m:
            nxt = rows[k + 1][2] if k + 1 < len(rows) else None
            if nxt and len(s) <= 25 and not re.search(r"[.,·]", s) and not re.search(r"배점|평가\s*항목|구분", s):
                pending_parent = s
            elif parsed:
                parsed[-1]["desc"] = (parsed[-1]["desc"] + " " + s).strip()
            continue
        # 표가 "사업 이해도 | 15 | 설명"처럼 | 칸 나눔으로 들어오면 이름·설명 끝에 |가 남는다(11/30 한빛시 전체 실행에서
        # "사업 이해도 |"로 확인) → 이름·설명 양끝의 |도 뗀다 (구현기록 162)
        name = m.group("name").strip(" :·-|\t")
        toks = m.group("nums").split()
        parsed.append({"name": name, "toks": toks, "desc": (m.group("desc") or "").strip(" |\t"), "quote": s, "line": n,
                       "parent_label": pending_parent})
    two_head = bool(DOC_COL.search(head_zone) and PRES_COL.search(head_zone))
    two_rows = sum(1 for p in parsed if len(p["toks"]) >= 2) * 2 >= len(parsed)
    cols = 2 if (two_head or two_rows) else 1
    res["columns"] = cols
    totals = [p for p in parsed if p["name"].replace(" ", "") in TOTAL_NAMES]
    subs = [p for p in parsed if p["name"].replace(" ", "") in SUB_NAMES]
    leaves = [p for p in parsed if p not in totals and p not in subs]
    # ── 2) 배점 숫자 읽기
    if cols == 1:
        for p in leaves:
            p["doc"], p["pres"], p["joined"] = _num(p["toks"][0]), None, None
        total = _num(totals[-1]["toks"][0]) if totals else None
        res["total_doc"] = total
    else:
        # 한 칸 값의 상한: 표 위 총점(없으면 100). 계 줄 자체는 상한 없이(서류 + 발표 합이 총점을 넘을 수 있음)
        cap = declared if declared else 100.0

        def opts(toks, limit=cap):
            """배점 칸 글자 → 고를 수 있는 (서류, 발표, 붙은 글자) 목록. 두 토큰이면 하나뿐, 한 토큰이면 서류만·발표만·나누기."""
            if len(toks) >= 2:
                return [(_num(toks[0]), _num(toks[1]), None)]
            v = toks[0]
            if v in "-–—":
                return [(None, None, None)]
            o = [(x, y, None) for x, y in ((_num(v), None), (None, _num(v))) if limit is None or (x or y) <= limit]
            return o + ([(a, b, v) for a, b in _splits(v, limit)] if len(v) >= 2 else [])
        for p in leaves:
            p["opts"] = opts(p["toks"])
        targets = []
        if totals:
            targets = [(d or 0.0, pr or 0.0) for d, pr, _ in opts(totals[-1]["toks"], None)]
        elif declared:
            # 계 줄이 없으면 서류 + 발표 = 표 위 총점인 경우만 찾는다(0.1점 단위로 모든 나눔, 해가 하나일 때만 믿음)
            targets = [(d / 10, declared - d / 10) for d in range(0, int(declared * 10) + 1)]
        fixed = all(len(p["opts"]) == 1 for p in leaves)
        if fixed:
            # 줄마다 두 칸이 따로 나왔다 → 나눌 것 없음. 계 줄이 붙어 나왔으면 열 합계와 같은 나누기를 고른다
            for p in leaves:
                p["doc"], p["pres"], p["joined"] = p["opts"][0]
            sd = round(sum(p["doc"] or 0 for p in leaves), 2)
            sp = round(sum(p["pres"] or 0 for p in leaves), 2)
            if totals:
                tops = opts(totals[-1]["toks"], None)
                hit = [t for t in tops if (t[0] or 0) == sd and (t[1] or 0) == sp]
                d, pr, _ = hit[0] if hit else (tops[0] if len(tops) == 1 else (None, None, None))
                res["total_doc"], res["total_pres"] = d, pr
                if not hit and len(tops) > 1:
                    res["warnings"].append(f"계 줄 숫자 '{totals[-1]['toks'][0]}'를 서류·발표로 나누지 못함(열 합계와 맞는 나누기 없음)")
        else:
            pick, count, goal = _solve_split(leaves, targets) if targets else (None, 0, None)
            if pick is not None and count == 1:
                for p, (d, pr, j) in zip(leaves, pick):
                    p["doc"], p["pres"], p["joined"] = d, pr, j
                res["total_doc"], res["total_pres"] = goal
                n_join = sum(1 for p in leaves if p["joined"])
                if n_join:
                    res["warnings"].append(f"서류·발표 배점이 붙어 나온 숫자 {n_join}개를 열 합계에 맞춰 나눔 "
                                           f"(예: '{next(p['joined'] for p in leaves if p['joined'])}') — 표를 한 번 확인해 주세요")
            else:
                why = "맞는 나누기가 여럿" if count >= 2 else "열 합계에 맞는 나누기가 없음"
                res["warnings"].append(f"서류·발표 배점이 붙어 나온 숫자를 나누지 못함({why}) — 그 항목 배점은 비워 둠, 표를 확인해 주세요")
                for p in leaves:
                    if len(p["opts"]) == 1:
                        p["doc"], p["pres"], p["joined"] = p["opts"][0]
                    else:
                        p["doc"], p["pres"], p["joined"] = None, None, p["toks"][0]
                if totals and len(totals[-1]["toks"]) >= 2:
                    res["total_doc"], res["total_pres"] = _num(totals[-1]["toks"][0]), _num(totals[-1]["toks"][1])
    # ── 3) 큰 항목(부모) 찾기: 숫자 없는 이름 줄 아래 항목들, 또는 바로 아래 항목들의 합과 배점이 같은 줄.
    #     뒤의 것은 "15, 5, 10"처럼 우연히 맞을 수 있어서, 부모로 보면 합계 검사가 맞고 안 보면 틀릴 때만 받아들인다
    for p in leaves:
        p["leaf"], p["parent"] = True, p.get("parent_label")
    target_doc = res["total_doc"] if res["total_doc"] is not None else (declared if cols == 1 else None)

    def leaf_sum(key):
        vals = [p[key] for p in leaves if p["leaf"] and p.get(key) is not None]
        return round(sum(vals), 2) if vals else None
    if cols == 1 and target_doc is not None and leaf_sum("doc") != target_doc:
        trial = [dict(p) for p in leaves]
        for i, p in enumerate(trial):
            if not p["leaf"] or p["doc"] is None:
                continue
            acc, j = 0.0, i + 1
            while j < len(trial) and acc < p["doc"] and trial[j]["doc"] is not None:
                acc += trial[j]["doc"]
                j += 1
            if j - i - 1 >= 2 and abs(acc - p["doc"]) < 1e-6:
                p["leaf"] = False
                for c in trial[i + 1:j]:
                    c["parent"] = p["name"]
        if round(sum(p["doc"] for p in trial if p["leaf"] and p["doc"] is not None), 2) == target_doc:
            leaves[:] = trial
    # ── 4) 합계 검사
    res["sum_doc"], res["sum_pres"] = leaf_sum("doc"), leaf_sum("pres")
    checks = []
    if cols == 1:
        if target_doc is not None:
            checks.append(("배점", res["sum_doc"], target_doc))
    else:
        if res["total_doc"] is not None:
            checks.append(("서류 배점", res["sum_doc"] or 0.0, res["total_doc"]))
        if res["total_pres"] is not None:
            checks.append(("발표 배점", res["sum_pres"] or 0.0, res["total_pres"]))
    if checks:
        res["sum_ok"] = all(a is not None and abs(a - b) < 1e-6 for _, a, b in checks)
        for nm, a, b in checks:
            if a is None or abs(a - b) >= 1e-6:
                res["warnings"].append(f"{nm} 합계 {a:g}점 ≠ 표의 총점 {b:g}점 — 빠진 항목이나 잘못 읽은 숫자가 있을 수 있음")
    # 표의 총점과 문서 전체의 기술 배점("기술 80점+가격 20점")이 다르면 알림(계 줄이 있을 때만 — 없으면 같은 값을 본 것)
    glob = DECLARED_RE.search(text)
    if totals and glob and cols == 1 and res["total_doc"] is not None and float(glob.group(1)) != res["total_doc"]:
        res["warnings"].append(f"표의 계 {res['total_doc']:g}점과 문서의 '{glob.group(0)}'이 다름")
    kind_of = lambda p: next((k for k in ("정량", "정성") if k in (p.get("parent") or "") + p["name"] + p["desc"]), None)
    for i, p in enumerate(leaves, 1):
        d, pr = p.get("doc"), p.get("pres")
        pos = starts[p["line"] - 1] if 0 < p["line"] <= len(lines) else 0
        res["items"].append({"id": f"E{i}", "name": p["name"], "parent": p.get("parent"), "leaf": p["leaf"],
                             "points_doc": d, "points_pres": pr if cols == 2 else None,
                             "points": None if d is None and pr is None else round((d or 0) + (pr or 0), 2),
                             "desc": p["desc"], "quote": p["quote"], "line": p["line"], "page": page_at(pos),
                             "joined": p.get("joined"), "kind": kind_of(p), "source": "표"})
    return _trust(res)


def _trust(res, strict=True):
    """trust: 이 배점표로 가중해도 되나. 합계 검사를 통과하고(sum_ok True) 아래 항목이 2개 이상일 때만 True.

    왜: 실제 RFP 3개(U-LMS·전남·수출입은행)의 평가표는 세로 글자·칸 섞임이라 코드가 몇 줄만 엉뚱하게 읽었다(항목 2~6개,
    합계 4~197점, 총점과 안 맞음). 이런 표로 배점 가중을 하면 틀린 순위를 확신 있게 보여 준다 → 합계가 맞을 때만 믿고,
    아니면 coverage가 같은 무게로 계산하며 "배점표를 확실히 읽지 못함"을 경고한다. 사람이 넣은 배점표(manual_score_table)는 늘 믿는다
    """
    leaf = [i for i in res["items"] if i.get("leaf", True)]
    res["trust"] = (bool(res.get("sum_ok")) or not strict) and len(leaf) >= 2
    if res["items"] and not res["trust"]:
        res["warnings"].append("배점표를 확실히 읽지 못함(합계가 총점과 맞지 않거나 총점을 못 찾음) — 배점 가중에 쓰지 않음. "
                               "발표 건에 배점표를 직접 넣으면 그것을 씀")
    return res


def manual_score_table(text):
    """사람이 넣은 배점표 글 → score_table과 같은 모양. 한 줄에 "평가 항목 | 서류 배점 | 발표 배점"(| · 탭 · 쉼표로 나눔).

    예: "사업 이해도 | 15" (열 하나), "기술 방안 | 30 | 10" (두 열), 큰 항목은 "전략 > 사업 이해도 | 15"처럼 > 앞에 부모 이름.
    "계 | 80" 줄이 있으면 합계 검사에 쓴다. 배점을 못 읽은 줄은 경고만 남기고 건너뜀.
    왜 이 칸: 실제 RFP 평가표는 코드가 못 읽는 모양이 많다(_trust 설명). 배점표_정답(사람이 만든 정답)과 같은 양식으로 넣으면
    엔진이 그 배점으로 가중한다 — 발표 건 입력칸(score_items)은 서버 PROJECT_FIELDS에 더해야 저장된다(엔진 API, 다른 담당과 맞춤)
    """
    res = {"items": [], "columns": 1, "total_doc": None, "total_pres": None, "declared": None, "declared_quote": "",
           "sum_doc": None, "sum_pres": None, "sum_ok": None, "source": "직접 입력", "warnings": []}
    for n, ln in enumerate((text or "").splitlines(), 1):
        if not ln.strip():
            continue
        cells = [c.strip() for c in re.split(r"\s*[|\t,]\s*", ln.strip()) if c.strip()]
        name = cells[0] if cells else ""
        try:
            vals = [None if c in "-–—" else float(c.rstrip("점")) for c in cells[1:3]]
        except ValueError:
            res["warnings"].append(f"배점표 {n}번째 줄의 배점을 읽지 못함: {ln.strip()[:40]}")
            continue
        if not vals:
            res["warnings"].append(f"배점표 {n}번째 줄에 배점이 없음: {ln.strip()[:40]}")
            continue
        parent = None
        if ">" in name:
            parent, name = [x.strip() for x in name.split(">", 1)]
        d, p = vals[0], vals[1] if len(vals) > 1 else None
        if name.replace(" ", "") in TOTAL_NAMES:
            res["total_doc"], res["total_pres"] = d, p
            continue
        if len(vals) > 1:
            res["columns"] = 2
        res["items"].append({"id": f"E{len(res['items']) + 1}", "name": name, "parent": parent, "leaf": True,
                             "points_doc": d, "points_pres": p,
                             "points": None if d is None and p is None else round((d or 0) + (p or 0), 2),
                             "desc": "", "quote": ln.strip(), "line": n, "page": None, "joined": None, "kind": None,
                             "source": "직접 입력"})
    if res["columns"] == 1:
        for i in res["items"]:
            i["points_pres"] = None
    leaf = res["items"]
    res["sum_doc"] = round(sum(i["points_doc"] or 0 for i in leaf), 2) if leaf else None
    res["sum_pres"] = round(sum(i["points_pres"] or 0 for i in leaf), 2) if leaf and res["columns"] == 2 else None
    checks = [(nm, a, b) for nm, a, b in (("서류 배점", res["sum_doc"], res["total_doc"]), ("발표 배점", res["sum_pres"], res["total_pres"]))
              if b is not None]
    if checks:
        res["sum_ok"] = all(a is not None and abs(a - b) < 1e-6 for _, a, b in checks)
        for nm, a, b in checks:
            if a is None or abs(a - b) >= 1e-6:
                res["warnings"].append(f"넣은 배점표의 {nm} 합계 {a or 0:g}점 ≠ 계 {b:g}점")
    res["trust"] = len(leaf) >= 1  # 사람이 넣은 표는 합계가 틀려도 가중에 쓴다(경고는 남김)
    return res


def _inline_points(text, lines, page_at, starts, res):
    """표가 없을 때: "(배점 15점)"이 적힌 줄을 항목으로. 이름은 줄 머리 "요구사항 1 (서비스 채널):"의 괄호 안 → 쌍점 앞 → 앞 20자."""
    for n, ln in enumerate(lines, 1):
        m = INLINE_RE.search(ln)
        if not m:
            continue
        s = ln.strip()
        nm = re.search(r"\(([^()]{2,20})\)\s*[:：]", s) or re.search(r"^[-•·*\s]*([^:：]{2,30})[:：]", s)
        name = (nm.group(1) if nm else s[:20]).strip()
        res["items"].append({"id": f"E{len(res['items']) + 1}", "name": name, "parent": None, "leaf": True,
                             "points_doc": float(m.group(1)), "points_pres": None, "points": float(m.group(1)),
                             "desc": re.sub(r"\(?\s*배점\s*\d+(?:\.\d+)?\s*점\s*\)?", "", s).strip(), "quote": s,
                             "line": n, "page": page_at(starts[n - 1]), "joined": None, "kind": None, "source": "줄 안 배점"})
    if not res["items"]:
        return res
    res["source"] = "줄 안 배점"
    res["sum_doc"] = round(sum(i["points_doc"] for i in res["items"]), 2)
    m = DECLARED_RE.search(text)
    if m:
        res["declared"], res["declared_quote"] = float(m.group(1)), m.group(0)
        res["sum_ok"] = abs(res["sum_doc"] - res["declared"]) < 1e-6
        if not res["sum_ok"]:
            res["warnings"].append(f"줄마다 적힌 배점 합계 {res['sum_doc']:g}점 ≠ 문서의 '{m.group(0)}' — "
                                   "배점이 기술 배점과 다른 기준(100점 환산 등)일 수 있음, RFP를 확인해 주세요")
    # 줄마다 "배점 N점"이라고 글로 적은 값은 표 읽기 오류가 날 자리가 없다 → 합계가 총점과 달라도(환산 기준 차이일 수 있음)
    # 서로의 비율로는 믿고 가중에 쓴다. 합계 경고는 그대로 남긴다
    return _trust(res, strict=False)


def req_rows(text):
    """RFP의 요구사항 번호 줄(SFR-001 …)을 코드로 모은다 (LLM 안 씀). 공공 SW RFP의 요구사항 목록·상세 표 꼴.

    출력: [{req_id "SFR-001", kind(ID_KIND), title(번호 뒤 앞 두 낱말, 어림), text(번호 뒤 내용, 줄 바꿈 이어 붙임), quote(원문 줄),
            line, page}] 번호 순서가 아니라 RFP에 나온 순서. 같은 번호가 여러 번 나오면(목록 표 + 상세 표) 첫 줄을 쓰고 내용을 잇는다(400자까지)
    줄 바꿈 이어 붙이기는 search.segments 규칙(다음 줄이 번호로 시작하지 않고 앞 줄이 마침표 없이 끝나면)
    """
    from .search import segments
    out, seen = [], {}
    for seg in segments(_clean(text), "RFP", max_chars=400):
        m = ID_RE.match(seg["text"].strip())
        if not m:
            continue
        rid = f"{m.group(1)}-{m.group(2)}"
        body = seg["text"].strip()[m.end():].strip(" :·-")
        if rid in seen:
            r = seen[rid]
            if body and body not in r["text"] and len(r["text"]) < 400:
                r["text"] = (r["text"] + " " + body)[:400]
            continue
        words = body.split()
        r = {"req_id": rid, "kind": ID_KIND.get(m.group(1), "기타"), "title": " ".join(words[:2])[:16], "text": body,
             "quote": seg["text"].strip(), "line": seg["line"], "page": seg["page"]}
        seen[rid] = r
        out.append(r)
    return out


def map_items(reqs, items):
    """요구사항마다 평가 항목(배점표의 아래 항목)을 BM25로 이어 eval_item·eval_name·points_doc·points_pres를 붙인다(그 자리에서 고침).

    질의 = 요구사항 글 + 요구사항 번호 분류의 보충 낱말(ID_HINTS) / 문서 = 평가 항목 이름 + 주요 평가 내용
    eval_sure: 1위 점수가 2위보다 20% 넘게 높으면 True [설계값 — 1·2위가 비슷하면 어느 항목인지 글만으로 확실하지 않다는 표시]
    points_doc·points_pres는 "그 요구사항이 속한 평가 항목의 배점"이다(요구사항마다 나눈 값이 아님 — 같은 항목의 요구사항들이
    같은 값을 가짐). 합계·가중은 coverage가 항목 단위로 묶어 계산한다(같은 배점을 여러 번 세지 않게)
    """
    from .search import BM25
    leaf = [i for i in items if i.get("leaf", True)]
    if not leaf:
        for r in reqs:
            r.update(eval_item=None, eval_name=None, points_doc=None, points_pres=None, eval_sure=False)
        return reqs
    idx = BM25([f"{i['name']} {i.get('desc', '')}" for i in leaf])
    for r in reqs:
        rid = r.get("req_id") or ""
        q = f"{r.get('text', '')} {ID_HINTS.get(rid[:3], '')}"
        top = idx.top(q, k=2)
        if not top:
            r.update(eval_item=None, eval_name=None, points_doc=None, points_pres=None, eval_sure=False)
            continue
        it = leaf[top[0][0]]
        sure = len(top) == 1 or top[0][1] > top[1][1] * 1.2
        r.update(eval_item=it["id"], eval_name=it["name"], points_doc=it["points_doc"], points_pres=it["points_pres"],
                 eval_sure=sure)
    return reqs


def rfp_basis(rfp_text, st=None, manual=None):
    """추적 표·레지스트리가 쓰는 RFP 기준: 배점표 + 요구사항(평가 항목 연결까지). LLM 안 씀.

    입력: RFP 글, st 발표 건에 저장된 전략(있으면 그 requirements·score_table을 씀 — 예전 전략은 score_table이 없어 여기서 읽음),
          manual 사람이 넣은 배점표 글(발표 건 score_items, manual_score_table 양식) — 있으면 그것이 가장 앞
    출력: {"score_table": 배점표(manual → 전략에 저장된 것 → RFP에서 코드로 읽은 것 순), "requirements": [{n, req_id, text, kind,
           quote, eval_item, …}], "req_source"}
      requirements: 전략 요구사항(LLM이 뽑고 인용 확인한 것)이 있으면 그것 + 전략에 없는 번호 줄, 없으면 번호 줄(req_rows)만
    """
    st = st or {}
    man = manual_score_table(manual) if (manual or "").strip() else None
    use_man = bool(man and man["items"])
    tab = man if use_man else (st.get("score_table") or score_table(rfp_text))
    if man and not use_man:
        tab = {**tab, "warnings": man["warnings"] + ["넣은 배점표에서 항목을 하나도 읽지 못해 RFP에서 읽은 표를 씀"] + tab.get("warnings", [])}
    if use_man:
        st = {**st, "requirements": [{k: v for k, v in r.items() if k not in ("eval_item", "eval_name", "points_doc",
                                                                          "points_pres", "eval_sure")}
                                     for r in st.get("requirements") or []]}  # 사람이 넣은 표로 다시 잇는다
    reqs = [dict(r) for r in st.get("requirements") or []]
    src = "전략" if reqs else "요구사항 번호 줄"
    have = {r.get("req_id") for r in reqs if r.get("req_id")}
    code_rows = req_rows(rfp_text)
    for r in reqs:
        if not r.get("req_id"):
            m = ID_RE.search(r.get("quote", "") + " " + r.get("text", ""))
            # LLM 요구사항의 인용이 번호 줄 안에 있으면 그 번호(같은 요구사항을 두 번 세지 않게 — LLM은 번호를 빼고 인용하는 일이 많음)
            q = llm.norm(r.get("quote", ""))
            hit = next((c for c in code_rows if len(q) >= 6 and q in llm.norm(c["quote"])), None) if not m else None
            if m or hit:
                r["req_id"] = f"{m.group(1)}-{m.group(2)}" if m else hit["req_id"]
                have.add(r["req_id"])
    for r in code_rows:
        if r["req_id"] not in have:
            reqs.append({**r, "points": 0, "verified": True, "source": "요구사항 번호 줄"})
    for i, r in enumerate(reqs, 1):
        r.setdefault("n", i)
    if any("eval_item" not in r for r in reqs):
        map_items(reqs, tab.get("items", []))  # 예전 전략·번호 줄은 연결이 없다 → 모두 같은 규칙으로 다시 잇는다
    return {"score_table": tab, "requirements": reqs, "req_source": src if reqs else None}


def _split_doc(text, max_tokens):
    """긴 RFP를 줄 단위로 이어 붙여 max_tokens 안의 묶음들로 나눈다(묶음 사이 겹침 없음). 출력: [글, ...]"""
    paras, out, cur = [p for p in re.split(r"\n\s*\n|\n", text) if p.strip()], [], ""
    for p in paras:
        if cur and llm.est_tokens(cur + p) > max_tokens:
            out.append(cur)
            cur = ""
        cur += p + "\n"
    if cur:
        out.append(cur)
    return out


def build(rfp, company="", competitor="", proposal="", warn=None):
    """RFP·회사 정보·경쟁사 정보·제안서로 발표 전략을 만든다.

    입력: RFP 글(필수, 비면 ValueError), 회사 정보, 경쟁사 정보, 제안서(모두 선택), warn
    출력: {requirements: [{n, text, kind, points, quote, verified, req_id(번호 줄이 있으면), eval_item·eval_name(속한 평가 항목),
                           points_doc·points_pres(그 평가 항목의 서류·발표 배점), eval_sure, source(코드로 더한 줄이면 "요구사항 번호 줄")}],
           score_table(배점표, score_table 설명), terms, evaluation, customer_value: [{text, req}],
           plans: [{req, how, evidence, evidence_ok}], differentiators, competitive: [{rival_strength, response}], extras, risks, messages: [{id: M1…, text, why, source="전략"}], flow, warnings, model}

    AI 호출: 1단계는 RFP 묶음마다 한 번(temperature 0), 2단계는 한 번(temperature 0.2). 다수결 아님.
    코드가 확인하는 것
    - 요구사항: RFP 인용이 원문에 있어야 남김(6글자 이상). 같은 문장은 하나만. 배점 큰 순으로 번호를 다시 매김
    - 공식 용어: RFP에 실제로 있는 것만, 최대 6개 / 평가 방법: 인용이 RFP에 있는 첫 묶음 것만
    - 충족 방법: 요구사항 번호가 맞아야 남김. 근거 인용이 회사 정보에 없으면 evidence_ok=False이고 "위험한 곳"에도 자동으로 올림
    - 요구사항 종류는 REQ_KINDS 안의 것만(밖이면 "기타"), 고객 가치는 요구사항 번호가 맞거나 0일 때만, 최대 4개
    - 차별점·경쟁 대응은 경쟁사 정보가 있을 때만, 메시지는 최대 7개, 발표 순서는 최대 10개
    실패하면: call_llm 예외가 그대로 올라간다(서버가 strategy_status를 실패로 둔다).
    """
    warn = warn if warn is not None else []
    # 발표 건 JSON에 칸이 null로 저장돼 있으면 None이 들어온다(예전엔 competitor.strip()에서 오류, 구현기록 45)
    company, competitor, proposal = company or "", competitor or "", proposal or ""
    if not (rfp or "").strip():
        raise ValueError("RFP 내용이 없습니다")
    # ── 1단계: 요구사항 (RFP가 길면 묶음마다 묻고 합친다)
    room = llm.budget(2048, REQ_SYSTEM) - 100
    parts = _split_doc(rfp, max(room, 800))
    if len(parts) > 1:
        warn.append(f"RFP가 길어 {len(parts)}묶음으로 나눠 요구사항을 뽑음")
    reqs, terms, evaluation = [], [], None
    for p in parts:
        out = llm.call_llm(REQ_SYSTEM, "RFP:\n" + p, REQ_SCHEMA, temperature=0, warn=warn)
        ev = out.get("evaluation") or {}
        if not evaluation and ev.get("found") and llm.in_text(ev.get("quote", ""), rfp, 6):
            evaluation = {k: ev.get(k) for k in ("method", "tech_points", "price_points", "presentation", "evaluators", "quote")}
        for r in out.get("requirements", []):
            ok = llm.in_text(r.get("quote", ""), rfp, 6)
            if not r.get("text"):
                continue
            if any(llm.norm(r["text"]) == llm.norm(x["text"]) for x in reqs):
                continue
            reqs.append({"text": r["text"], "kind": r.get("kind") if r.get("kind") in REQ_KINDS else "기타",
                         "points": r.get("points") or 0, "quote": r.get("quote", ""), "verified": ok})
        terms += [t for t in out.get("terms", []) if t and llm.in_text(t, rfp, 2) and t not in terms]
    # RFP 원문에서 인용을 못 찾은 요구사항은 지어냈을 수 있어 뺀다
    dropped = [r for r in reqs if not r["verified"]]
    reqs = [r for r in reqs if r["verified"]]
    if dropped:
        warn.append(f"RFP 원문에서 인용을 찾지 못한 요구사항 {len(dropped)}개는 뺌")
    # ── 1단계 보강 (구현기록 132, 결정기록 33 "검증의 기준이라 더 강하게"): LLM 없이
    #   ① 평가 항목 배점표를 코드로 읽고 합계 검사(score_table) ② RFP의 요구사항 번호 줄(SFR-001 …) 중 LLM이 빠뜨린 것을 더함
    #   (번호 줄은 RFP 원문 그대로라 인용 확인이 필요 없음 — 그래도 verified는 in_text로 다시 확인) ③ 요구사항마다 속한 평가 항목과
    #   그 항목의 서류·발표 배점(points_doc·points_pres)을 붙임(map_items). LLM이 적은 points는 그대로 둔다(요구사항 자체 배점)
    tab = score_table(rfp)
    warn += [f"배점표: {w}" for w in tab["warnings"]]
    basis = rfp_basis(rfp, {"requirements": reqs, "score_table": tab})
    reqs = [r for r in basis["requirements"] if r.get("source") != "요구사항 번호 줄" or llm.in_text(r["quote"], rfp, 6)]
    added = sum(1 for r in reqs if r.get("source") == "요구사항 번호 줄")
    if added:
        warn.append(f"RFP 요구사항 번호 줄 중 LLM이 뽑지 않은 {added}개를 코드로 더함")
    # 순서: 요구사항 자체 배점 → 속한 평가 항목의 발표 배점(없으면 서류 배점) 큰 순. 같으면 원래 순서(정렬이 안정적)
    reqs.sort(key=lambda r: (-(r["points"] or 0), -((r.get("points_pres") or r.get("points_doc")) or 0)))
    for i, r in enumerate(reqs):
        r["n"] = i + 1

    # ── 2단계: 전략 (요구사항 목록 + 평가 방법 + 관련 문단만 고른 회사·경쟁사·제안서)
    def _req_line(r):
        s = f"{r['n']}. {r['text']}" + (f" (배점 {r['points']:g})" if r["points"] else "")
        ip = r.get("points_pres") or r.get("points_doc")
        return s + (f" [평가 항목: {r['eval_name']} {ip:g}점]" if r.get("eval_name") and ip and tab.get("trust") else "")
    req_txt = "\n".join(_req_line(r) for r in reqs)
    ev_txt = ""
    if evaluation:
        ev_txt = (f"\n\n평가 방법 (RFP): {evaluation['method']}"
                  + (f", 기술 {evaluation['tech_points']:g}점·가격 {evaluation['price_points']:g}점" if evaluation.get("tech_points") else "")
                  + (f", 발표: {evaluation['presentation']}" if evaluation.get("presentation") else "")
                  + (f", 평가위원: {evaluation['evaluators']}" if evaluation.get("evaluators") else "")
                  + "\n배점이 큰 평가 항목을 메시지에서 우선한다.")
    # 회사 정보·제안서가 길면 요구사항과 관련 있는 문단만 넣는다 (제안서는 150~500쪽)
    room = llm.budget(3500, PLAN_SYSTEM) - llm.est_tokens(req_txt + ev_txt) - 200
    queries = [r["text"] for r in reqs]
    comp, c1 = pick(company, queries, max(room // 2, 300))
    rival, c2 = pick(competitor, queries, max(room // 5, 200))
    prop, c3 = pick(proposal, queries, max(room // 3, 200))
    if c1 or c2 or c3:
        warn.append("회사·경쟁사·제안서 정보가 길어 요구사항과 관련 있는 문단만 골라 넣음")
    user = (f"RFP 요구사항:\n{req_txt}{ev_txt}\n\n우리 회사 정보:\n{comp or '(없음)'}\n\n경쟁사 정보:\n{rival or '(없음)'}"
            + (f"\n\n제안서:\n{prop}" if prop else ""))
    out = llm.call_llm(PLAN_SYSTEM, user, PLAN_SCHEMA, temperature=0.2, out_tokens=3500, warn=warn)
    # ── 3단계: 답 확인 (요구사항 번호가 맞나, 근거가 회사 정보에 있나)
    valid = lambda n: isinstance(n, int) and 1 <= n <= len(reqs)
    plans = []
    for p in out.get("plans", []):
        if not valid(p.get("req")):
            continue
        ev = p.get("evidence", "")
        plans.append({"req": p["req"], "how": p.get("how", ""), "evidence": ev,
                      "evidence_ok": bool(ev) and llm.in_text(ev, company, 6)})
    has_rival = bool(competitor.strip())
    strategy = {
        "customer_value": [c for c in out.get("customer_value", []) if c.get("text")
                           and (valid(c.get("req")) or c.get("req") == 0)][:4],
        "competitive": [c for c in out.get("competitive", []) if c.get("rival_strength") and c.get("response")][:4]
        if has_rival else [],
        "requirements": reqs, "terms": terms[:6], "plans": plans, "evaluation": evaluation,
        "score_table": tab,  # 배점표(코드로 읽음, 합계 검사·trust 포함). coverage·registry가 다시 읽지 않고 쓴다 (구현기록 132)
        "differentiators": [d for d in out.get("differentiators", []) if d.get("text")] if has_rival else [],
        "extras": [e for e in out.get("extras", []) if e.get("text")],
        "risks": [r for r in out.get("risks", []) if r.get("text") and (valid(r.get("req")) or r.get("req") == 0)],
        "messages": [{"id": f"M{i + 1}", "text": m["text"], "why": m.get("why", ""), "source": "전략"}
                     for i, m in enumerate(out.get("messages", [])[:7]) if m.get("text")],
        "flow": out.get("flow", [])[:10], "warnings": warn, "model": llm.LLM_MODEL,
    }
    # 근거가 확인되지 않은 충족 방법은 위험한 곳으로도 올린다 (평가위원이 "근거가 뭐냐"고 물을 곳)
    for p in plans:
        if not p["evidence_ok"] and not any(r.get("req") == p["req"] for r in strategy["risks"]):
            strategy["risks"].append({"req": p["req"], "text": f"요구사항 {p['req']}의 충족 방법에 회사 정보 근거가 없음",
                                      "why": "실적으로 뒷받침하지 못하면 질문이 나온다", "auto": True})
    return strategy
