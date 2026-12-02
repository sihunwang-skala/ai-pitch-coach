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
# [E5] 칸 나눔 표의 구역 칸 "정성적 평가 (65) | 사업 이해도 | 10 | …" — 이름(숫자·괄호 없음, 20자 이내) (배점) | 나머지
_PIPE_SEC_RE = re.compile(r"^\s*(?P<name>[^\d()|]{1,20}?)\s*\(\s*\d{1,3}(?:\.\d+)?\s*점?\s*\)\s*\|\s*(?P<rest>.+)$")
# [E5] PDF 글의 구역 칸: 괄호 배점만 있는 줄 "(65)", 줄 앞에 붙은 구역 "입찰가격(20) 입찰가격 20 …"
_BARE_SEC_RE = re.compile(r"\(\s*\d{1,3}(?:\.\d+)?\s*점?\s*\)")
_INLINE_SEC_RE = re.compile(r"^\s*(?P<name>[^\d()|\s][^\d()|]{0,19}?)\s*\(\s*\d{1,3}(?:\.\d+)?\s*점?\s*\)\s+(?P<rest>\S.*\d.*)$")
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


def score_table(text, llm_fallback=False, warn=None):
    """RFP 글에서 평가 항목 배점표를 읽는다. 기본은 코드만(LLM 안 씀, 매번 같은 답).

    차례 (구현기록 195): ① 줄 읽기(_line_table, 아래 설명) → trust False면 ② 구역 읽기·칸 위치 읽기(_extra_rules) →
      그래도 못 믿고 llm_fallback=True면 ③ LLM 표 추출 + 코드 검증(_llm_table). 앞에서 믿을 수 있게 읽으면 뒤는 하지 않는다.
    llm_fallback: 전략 만들기(build)만 True — 전략에 저장된 표를 추적 표·레지스트리가 다시 쓰므로 LLM은 RFP당 한 번.
      메시지 추출의 참고 글(messages._rfp_reference)·rfp_basis는 지금처럼 코드만
    warn: LLM 경로의 경고를 쌓을 리스트(call_llm에 넘김)
    출력: 아래 _line_table과 같은 칸 + "reader"(줄|구역|칸 위치|LLM), "sections"(구역 읽기의 구역 [{name, points, sum, ok, kind,
      parent, sub}], 없으면 []), 항목마다 "verified"(합계 검사를 통과한 표의 항목인가). source는 규칙이면 "표"·"줄 안 배점", LLM이면 "LLM"
    """
    res = _col_order(_line_table(text), text)
    res.setdefault("trust", False)  # 줄 읽기가 항목을 하나도 못 찾으면 trust 칸이 없었다 → 늘 둔다(없음 = 믿지 않음과 같은 뜻)
    res.setdefault("reader", "줄" if res.get("source") != "줄 안 배점" else "줄 안 배점")
    res.setdefault("sections", [])
    if res.get("trust"):
        return res
    clean = _clean(text)
    lines = clean.replace("\f", "\n").split("\n")
    from .search import pages_of
    page_at = pages_of(clean)
    starts = [0]
    for ln in lines:
        starts.append(starts[-1] + len(ln) + 1)
    base = {"declared": res.get("declared"), "declared_quote": res.get("declared_quote", ""), "warnings": []}
    alt, zones = _extra_rules(clean, lines, page_at, starts, base)
    alt = _col_order(alt, text) if alt is not None else None
    if alt is not None:
        alt["warnings"].insert(0, f"배점표를 {alt['reader']} 읽기로 읽음(구역·총점 합계가 맞음)")
        return alt
    if llm_fallback:
        got, why = _llm_table(lines, zones, page_at, starts, base, warn)
        if got is not None:
            return got
        if why:
            res["warnings"].append(f"LLM 표 읽기도 확인을 통과하지 못함({why}) — 배점 가중에 쓰지 않음")
    return res


def _col_order(res, text):
    """두 열 표의 열 순서를 머리글로 맞춘다 (지원 님 #216 재리뷰 P1, 구현기록 204).

    규칙 읽기(줄·구역·칸 위치)는 숫자 둘 중 앞을 서류, 뒤를 발표로 읽는다. "평가항목 | 발표 배점 | 서류 배점"처럼 발표가 앞인 표는
    거꾸로 읽혀 발표 배점이 배점 지도·질문 순위에 잘못 들어갔다. 첫 항목 줄 앞 8줄 안에서 "서류"·"발표"가 같이 있는 머리글 줄을 찾아
    발표가 앞이면 두 열을 바꾼다. 머리글을 못 찾으면 그대로 둔다(예전과 같음 — 실제 RFP 4건은 모두 서류 → 발표 순서 [실측])
    """
    if not res or res.get("columns") != 2 or not res.get("items"):
        return res
    lines = _clean(text).replace("\f", "\n").split("\n")
    first = min((i.get("line") or 0) for i in res["items"]) - 1
    for ln in reversed(lines[max(0, first - 8):max(0, first)]):
        md, mp = DOC_COL.search(ln), PRES_COL.search(ln)
        if md and mp:
            if mp.start() < md.start():
                for i in res["items"]:
                    i["points_doc"], i["points_pres"] = i.get("points_pres"), i.get("points_doc")
                for a, b in (("total_doc", "total_pres"), ("sum_doc", "sum_pres")):
                    res[a], res[b] = res.get(b), res.get(a)
                res.setdefault("warnings", []).append("머리글이 발표 → 서류 순서라 두 열을 바꿔 읽음")
            break
    return res


def _line_table(text):
    """줄 읽기: RFP 글에서 평가 항목 배점표를 코드로 읽는다 (LLM 안 씀, 매번 같은 답).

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
    parsed, pending_parent, doubt = [], None, False
    for k, (n, s, m) in enumerate(rows):
        # [E5] 칸 나눔(|) 표의 구역 칸: "정성적 평가 (65) | 사업 이해도 | 10 | 설명" 첫 줄에 구역 이름·구역 배점이 붙고, 다음 줄은
        #   " | 기술 방안 | 30 | …"처럼 첫 칸이 빔(칸 합치기 rowspan을 글로 뽑은 꼴). 예전에는 첫 줄의 구역 배점(65)을 항목 배점으로
        #   읽고 항목 이름이 한 칸씩 밀렸다(데모 한빛시 RFP 12/2 확인, 구현기록 200). → 구역 이름은 다음 항목들의 부모(종류 정성·정량·가격을
        #   여기서 앎), 줄은 구역 칸을 떼고 다시 읽는다. 빈 첫 칸은 떼기만. 구역 배점은 버린다(항목 합계 검사가 그대로 지킴)
        mp = _PIPE_SEC_RE.match(s)
        if mp:
            pending_parent, s = mp.group("name").strip(), mp.group("rest")
            m = ROW_RE.match(s)
        elif s.lstrip().startswith("|") and pending_parent:
            s = s.lstrip()[1:].strip()
            m = ROW_RE.match(s)
        # [E5] PDF 글(pypdf)에서 칸 합치기 구역 칸이 두 줄("정성적평가" / "(65)")로, 또는 줄 앞에 붙어("입찰가격(20) 입찰가격 20 …")
        #   나온다(데모 한빛시 RFP PDF 12/2, 구현기록 200). 구역 이름은 다음 항목들의 부모로, 괄호 배점 줄은 버린다
        nxt_s = rows[k + 1][1].strip() if k + 1 < len(rows) else ""
        if not m and _BARE_SEC_RE.fullmatch(nxt_s) and len(s.strip()) <= 20 and not re.search(r"\d", s):
            pending_parent = s.strip()
            continue
        if not m and _BARE_SEC_RE.fullmatch(s.strip()):
            continue
        mi = None if mp else _INLINE_SEC_RE.match(s)
        if mi:
            pending_parent, s = mi.group("name").strip(), mi.group("rest")
            m = ROW_RE.match(s)
        if not m:
            nxt = rows[k + 1][2] if k + 1 < len(rows) else None
            if nxt and len(s) <= 25 and not re.search(r"[.,·]", s) and not re.search(r"배점|평가\s*항목|구분", s):
                # "과업 이해 ㆍ과업 목표…"처럼 줄 가운데 항목 표시가 있는 줄은 큰 항목 이름이 아니라 배점 없는 세부 항목 줄 →
                # 다음 배점이 어느 이름 것인지 표만으로 모름(구현기록 195 — 합계가 맞아도 믿지 않게)
                doubt = doubt or bool(_ITEM_BULLET.search(s[1:]))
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
    if doubt and res["sum_ok"]:
        res["sum_ok"] = False
        res["warnings"].append("배점 줄 앞에 배점 없는 세부 항목 줄이 있어 어느 항목 배점인지 확실하지 않음")
    # 표의 총점과 문서 전체의 기술 배점("기술 80점+가격 20점")이 다르면 알림(계 줄이 있을 때만 — 없으면 같은 값을 본 것)
    glob = DECLARED_RE.search(text)
    if totals and glob and cols == 1 and res["total_doc"] is not None and float(glob.group(1)) != res["total_doc"]:
        res["warnings"].append(f"표의 계 {res['total_doc']:g}점과 문서의 '{glob.group(0)}'이 다름")
    # 종류: 정량·정성에 "가격"(입찰가격 칸)을 더함 (구현기록 195)
    kind_of = lambda p: next((k for k in ("정량", "정성", "가격") if k in (p.get("parent") or "") + p["name"] + p["desc"]), None)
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
    # 구역 소계가 하나라도 틀렸으면 전체 합이 맞아도 믿지 않는다(틀린 두 곳이 서로 메워 합만 맞는 경우를 막음, 구현기록 195)
    if res.get("sections") and not all(s["ok"] for s in res["sections"]):
        res["trust"] = False
    if res["items"] and not res["trust"]:
        res["warnings"].append("배점표를 확실히 읽지 못함(합계가 총점과 맞지 않거나 총점을 못 찾음) — 배점 가중에 쓰지 않음. "
                               "발표 건에 배점표를 직접 넣으면 그것을 씀")
    return res


# ── 배점표 읽기 보강: 구역(소계) 읽기 · 칸 위치 읽기 · LLM 표 추출 + 코드 검증 (구현기록 195) ─────────────────────────
# 왜: 실제 공개 RFP 4건(U-LMS·전남 AI 플랫폼·수출입은행·디지털새싹)에서 위의 줄 읽기(score_table)로 쓸 수 있게 읽은 표가 0/4였다
#   (06 docs/배점표읽기_실제RFP_1202.md). 실패 모양: ① 총점이 "1 00점"으로 끊겨 뽑힘 ② 큰 항목 이름이 세로 글자(한 줄에 한 글자)
#   ③ 설명이 여러 줄이고 배점이 설명 끝 줄이나 따로 떨어진 줄에 ④ 배점이 이름 앞("5 경영 및 재무상태") ⑤ 배점이 큰 부문에만
#   ⑥ 머리글 "배점 / 서류 발표"가 두 줄이고 배점 숫자가 설명 줄 사이에(칸을 빈칸으로 맞춘 글)
# 방법: 줄 읽기가 trust False일 때만 아래 읽기를 차례로 해 보고, 합계 검사를 통과한 것만 쓴다(통과 못 하면 줄 읽기 결과 그대로).
#   1. 구역 읽기(_section_table): 표 안의 "(95)"·"(20)" 같은 구역 배점과 "소 계 20"을 구역으로 잡고, 그 아래 항목 배점 합이 구역
#      배점과 맞는지 구역마다 검사한다. 구역 이름의 "정량·정성·가격"으로 항목 종류(kind)를 붙인다
#   2. 칸 위치 읽기(_layout_table): 빈칸으로 칸을 맞춘 글(pdftotext -layout 꼴)에서 맨 왼쪽 칸의 큰 항목 이름과 줄 끝 배점을 줄
#      거리로 짝짓는다(서류·발표 두 열)
#   3. LLM 표 추출(_llm_table, 전략 만들기에서만): 1·2도 못 믿으면 배점표 구역 글을 LLM에 주고 항목·배점 JSON을 받아 코드가
#      원문·숫자·합계를 확인한다. 통과할 때만 trust True
# 원칙: 잘못 믿는 표 0(fail-closed). 하나라도 어긋나면 믿지 않고 지금처럼 같은 무게 + 경고. 못 읽는 것이 틀리게 믿는 것보다 낫다
_PAGE_RE = re.compile(r"^(?:-\s*)+\d{1,3}(?:\s*-)*$")  # 쪽 번호 줄 "- 76 -", "- -69" (앞 줄표 필수 — 숫자만 있는 "10"은 배점 줄)
# 표가 끝난 뒤 이어지는 글의 머리(항목을 하나라도 읽은 뒤에만 멈춤): □ ○ ※ 【 < 주1) 로마 숫자 "3. 제목" [별표
_STOP_RE = re.compile(r"^(?:[□○※【<〈]|주\s*\d\)|[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]|\d{1,2}\.\s*[가-힣]|\[\s*별표)")
# 등급 구간 줄("5건 이상 5점", "4건 이상 ~ 5건 미만 4점", "50점 이상 3.0") — 배점이 아니라 정량 평가의 점수 매기는 기준
_SCALE_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:건|억|만|명|개|년|점|%)\s*(?:이상|미만|초과|이하)|(?:이상|미만)\s*~")
# 감점 줄("회사명 표기 -1점", "감점부분") — 평가 항목이 아니라 합계에 넣지 않는다
_PENALTY_RE = re.compile(r"(?:^|\s|\))[-–]\s?\d+(?:\.\d+)?\s*점|감점")
# 구역 머리 "(95)", "방법론(9)", "입찰가격(10)   입찰가격 평점…" — 괄호 앞 이름은 숫자 없는 20자 이내
_SEC_RE = re.compile(r"^(?P<name>[^\d()]{0,20}?)\s*\(\s*(?P<n>\d{1,3}(?:\.\d+)?)\s*점?\s*\)\s*(?P<rest>.*)$")
# 줄 끝 배점 "기술상태 기술인력 보유현황 3", "Ÿ 시스템 구축 능력의 충족도 25점", 두 열 "… 30 10"
_TAIL_RE = re.compile(r"^(?P<pre>.*?[^\d\s.,~(\-–])\s*(?P<nums>\d{1,3}(?:\.\d+)?(?:\s+\d{1,3}(?:\.\d+)?)?)\s*(?P<jeom>점)?\s*$")
# 이름 앞 배점 "5 경영 및 재무상태주1) ㆍ…", "5점 객관적서류"(배점 칸 뒤에 근거 칸)
_LEAD_RE = re.compile(r"^(?P<n>\d{1,3}(?:\.\d+)?)\s*(?P<jeom>점)?\s+(?P<rest>[가-힣].*)$")
_BARE_RE = re.compile(r"^\d{1,3}(?:\.\d+)?(?:\s+\d{1,3}(?:\.\d+)?)?\s*점?$")  # 숫자만 있는 줄 "10", "30 10"
_TOTAL_RE = re.compile(r"^(?P<name>총\s*계|합\s*계|총\s*점|계)\s+(?P<rest>\d[\d\s.]*?)\s*점?\s*(?:\(.*)?$")
_ITEM_BULLET = re.compile(r"[ŸㆍØü▪•]")  # 줄 가운데의 항목 표시(앞은 구분 칸, 뒤가 세부 평가항목). "·"는 이름 안에도 써서 뺌
_HEAD_WORDS = re.compile(r"(?:평가|항목|내용|배점|서류|발표|구분|방법|근거|비고|요소|부문|세부|및|의|기관|점수|분야|별)+")
# 이 읽기들이 믿으려면 아래 항목이 몇 개 이상이어야 하나 [설계값]: 3. 본문의 "기술능력평가 90점 + 입찰가격평가 10점" 같은
#   두 덩어리도 합 100이 맞아 버린다 → 평가표라면 항목이 셋 이상이라는 것으로 거른다(실제 4건 모두 5개 이상 [실측])
MIN_LEAVES_EXTRA = 3


def _ds(s):
    """빈칸을 모두 뺀 글(세로 글자·"구   분"처럼 띄어 뽑힌 머리글을 비교할 때)."""
    return re.sub(r"\s+", "", s or "")


def _join_total(rest):
    """총점 칸 글자 → 숫자 목록. 끊겨 뽑힌 "1 00"은 100으로 붙인다(0으로 시작하는 두 자리 이상 조각은 배점일 수 없음 — "00"점 칸은
    없다). U-LMS "총 계 1 00점"에서 확인 [실측] (구현기록 195)."""
    out = []
    for t in rest.split():
        if out and re.fullmatch(r"0\d+", t):
            out[-1] = out[-1] + t
        else:
            out.append(t)
    try:
        return [float(x) for x in out]
    except ValueError:
        return []


def _kind_of(name):
    """구역 이름 → 항목 종류. 표 안 "정량적 평가·정성적 평가·입찰가격" 같은 구역 머리를 따른다. 없으면 None."""
    d = _ds(name)
    for k in ("정량", "정성", "가격"):
        if k in d:
            return k
    return None


def _join_heads(parts):
    """이름 칸 조각 → 이름. 한 글자 조각이 이어지면(세로 글자 "기/술/능/력") 붙이고, 나머지는 빈칸으로 잇는다.
    "평  가"처럼 글자마다 띄어 뽑힌 조각도 붙인다."""
    out, prev1 = "", False
    for p in parts:
        p = p.strip()
        if re.fullmatch(r"(?:[가-힣]\s+)+[가-힣]", p):
            p = _ds(p)
        one = len(p) == 1
        out += p if (one and prev1) or not out else " " + p
        prev1 = one
    return out.strip()


def _is_label(s):
    """이름 칸 조각처럼 보이는 짧은 줄인가: 빈칸 뺀 10자 이내 [설계값 — 실제 4건의 큰 항목 이름 조각은 2~7자, 설명 줄은 12자 이상],
    숫자 없음, 항목 표시·문장부호로 시작하지 않음."""
    d = _ds(s)
    return (0 < len(d) <= 10 and not re.search(r"\d", d) and re.search(r"[가-힣]", d) is not None
            and s.strip()[0] not in "-ㆍŸ•·▪■□○●▶◆◇*√※(" and not re.search(r"[,.]$", d))


def _head_lines(lines):
    """배점표 머리글 후보 줄 번호. 빈칸을 뺀 글로 본다("구   분 평    가    항    목 배점")·위아래 한 줄까지 같이 봄
    (머리글이 "배점 / 평가항목 평가내용 / 서류 발표" 세 줄로 나뉜 표)."""
    out = []
    for i, ln in enumerate(lines):
        d = _ds(ln)
        if "배점" not in d or len(ln.strip()) > 100 or INLINE_RE.search(ln):
            continue
        win = _ds(" ".join(lines[max(0, i - 1):i + 3]))
        if re.search(r"평가항목|평가부문|평가내용|구분|항목", win):
            out.append(i)
    return out


def _body_start(lines, h):
    """머리글 다음, 머리글 낱말만 있는 줄("평가항목 평가내용", "서류 발표")을 건너뛴 첫 줄 번호."""
    j = h + 1
    while j < len(lines) and j <= h + 3 and _ds(lines[j]) and _HEAD_WORDS.fullmatch(_ds(lines[j])):
        j += 1
    return j


def _item(name, doc, pres, desc, quote, line, parent, kind, verified=None):
    return {"name": name.strip(" :·-|\t"), "parent": parent, "leaf": True, "points_doc": doc, "points_pres": pres,
            "desc": desc.strip(), "quote": quote.strip(), "line": line, "kind": kind, "joined": None, "verified": verified}


def _section_table(lines, h, cols):
    """구역 읽기: 배점표 머리글(h) 아래를 줄마다 보며 구역(괄호 배점)·항목·총점을 모은다.

    출력: {"items", "sections": [{name, points, sum, ok, kind, parent, sub}], "total": [서류, 발표] 또는 [], "end": 멈춘 줄 번호}
    줄 종류(위에서부터 먼저 맞는 것): 쪽 번호 → 표 끝 머리(항목을 읽은 뒤) → 총점 "총 계 1 00점" → 소계 "소 계 20" → 감점 →
      등급 구간 → 세로 글자(한 글자 줄) → 구역 머리 "(95)" → 이름 앞 배점 "5 경영…" → 줄 끝 배점 → 숫자만 있는 줄 → 이름 칸 조각·설명
    항목 이름: 줄 가운데 Ÿ 뒤 글 > 앞에 모아 둔 이름 칸 조각(heads) > 앞 설명의 첫 줄 > 그 줄의 배점 앞 글
    구역: 새 구역이 들어올 때 열린 구역에 남은 배점이 새 구역 배점보다 크거나 같으면 그 안(하위 구역), 아니면 닫고 위로.
      항목 배점은 열린 구역 모두에 더하고, 다 찬 구역은 닫는다. 끝에서 구역마다 합 = 구역 배점인지(ok) 본다
    """
    items, secs, stack = [], [], []
    heads, descs, group = [], [], None
    total, end = [], h
    # sector: 큰 부문에만 배점이 있는 표("프로/젝트/관리/25" 뒤에 배점 없는 세부 항목 줄)에 들어섰나. 들어서면 배점 없는 세부 항목
    #   줄은 설명으로 모으지 않고 버린다 — 모으면 다음 부문 배점 줄이 앞 부문의 세부 항목 이름을 달게 된다(가짜 부문 꼴 시험에서 확인)
    # doubt: 이름을 확실히 못 붙인 배점이 있었나(있으면 합계가 맞아도 믿지 않음)
    flags = {"sector": False, "doubt": False}

    def reset():
        heads.clear()
        descs.clear()

    def open_sec(name, n, ln):
        while stack and stack[-1]["points"] - stack[-1]["sum"] < n - 1e-6:
            stack.pop()  # 남은 배점이 모자라면 그 구역은 끝난 것(합이 안 맞으면 끝 검사에서 ok False)
        par = stack[-1] if stack else None
        sec = {"name": name, "points": n, "sum": 0.0, "kind": _kind_of(name) or (par["kind"] if par else None),
               "parent": par["name"] if par else None, "line": ln, "sub": None}
        secs.append(sec)
        stack.append(sec)

    def add(name, nums, desc, quote, ln, sector_leaf=False):
        nonlocal group
        vals = [float(x) for x in nums]
        doc, pres = vals[0], (vals[1] if len(vals) > 1 else None)
        if cols == 1 and pres is not None:
            return  # 열이 하나인 표에서 숫자 둘 — 배점 줄이 아닐 수 있어 넣지 않음(합계가 모자라 믿지 않게 됨)
        if sector_leaf:
            par, kind = (stack[-1]["name"] if stack else None), (stack[-1]["kind"] if stack else None) or _kind_of(name)
            group = None  # 새 부문이 시작됨 — 앞 부문 묶음 이름("일반 부문 정량 지표")을 잇지 않음
        else:
            if not stack and heads and not group:
                group = _join_heads(heads)
            par = stack[-1]["name"] if stack else group
            kind = (stack[-1]["kind"] if stack else None) or _kind_of(group or "")
        items.append(_item(name, doc, pres, desc, quote, ln, par, kind))
        for s in stack:
            s["sum"] += doc
        while stack and stack[-1]["sum"] >= stack[-1]["points"] - 1e-6:
            stack.pop()

    def handle(s, ln):
        nonlocal total, group
        d = _ds(s)
        mt = _TOTAL_RE.match(s)
        if mt:
            total = _join_total(mt.group("rest"))
            reset()
            return "stop" if items else None
        if d.startswith("소계"):
            m = re.match(r"소계(\d+(?:\.\d+)?)", d)
            if m and stack:
                stack[-1]["sub"] = float(m.group(1))
            reset()
            return None
        if _PENALTY_RE.search(s):
            reset()
            return None
        if _SCALE_RE.search(s):
            return None
        if re.fullmatch(r"[가-힣]", s) and not descs:
            heads.append(s)
            return None
        ms = _SEC_RE.match(s)
        if ms and (heads or ms.group("name").strip()):
            name = _join_heads(heads + [ms.group("name")])
            if len(heads) >= 3 and all(len(x.strip()) == 1 for x in heads):
                # 세로 글자가 큰 칸 둘을 이어 붙인 것("기술능력평가" + "정량평가") → 구역 이름은 뒤의 "정량평가" 꼴만
                m2 = re.search(r"(?:정량|정성)적?평가$|입찰가격$", _ds(name))
                name = m2.group(0) if m2 else name
            open_sec(name, float(ms.group("n")), ln)
            group = None
            reset()
            rest = ms.group("rest").strip()
            return handle(rest, ln) if rest else None
        ml = _LEAD_RE.match(s)
        if ml and (not descs or ml.group("jeom")):
            rest = ml.group("rest")
            if ml.group("jeom") and heads:
                name, desc = _join_heads(heads), " ".join(descs + [rest])
            else:
                name, desc = re.split(r"\s*(?:주\s*\d\)|[ㆍ·•Ÿ])", rest)[0], rest
            if len(re.findall(r"[가-힣]", name)) >= 2:
                add(name, [ml.group("n")], desc, s, ln)
            reset()
            return None
        mt2 = _TAIL_RE.match(s)
        if mt2 and len(re.findall(r"[가-힣]", mt2.group("pre"))) >= 2:
            pre = mt2.group("pre").strip(" |:")
            mb = _ITEM_BULLET.search(pre)
            if mb:
                name, desc = pre[mb.end():].strip(), " ".join(heads + [pre[:mb.start()].strip()])
            elif heads:
                name, desc = _join_heads(heads), " ".join(descs + [pre])
            elif descs:
                name, desc = descs[0][:30], " ".join(descs + [pre])
            else:
                name, desc = (pre if len(_ds(pre)) <= 20 else pre[:20]), pre
            add(name, mt2.group("nums").split(), desc, s, ln)
            reset()
            return None
        if _BARE_RE.match(s):
            nums = s.replace("점", "").split()
            if descs:
                if not heads and sum(1 for x in descs if _ITEM_BULLET.search(x[1:])) >= 2:
                    # 앞 설명 줄이 "이름 ㆍ설명" 꼴로 둘 이상 = 배점 없는 세부 항목 여럿 → 이 배점이 어느 이름 것인지 모름
                    flags["doubt"] = True
                add(_join_heads(heads) if heads else descs[0][:30], nums, " ".join(descs), s, ln)
            elif heads:
                # 설명 없이 이름 칸 조각 바로 뒤의 숫자 = 큰 부문에만 배점이 있는 표("프로/젝트/관리/25") → 부문 자체를 항목으로
                add(_join_heads(heads), nums, "", s, ln, sector_leaf=True)
                flags["sector"] = True
            reset()
            return None
        if not descs and _is_label(s):
            heads.append(s)
        elif not flags["sector"]:
            descs.append(s)
        return None

    i = _body_start(lines, h)
    limit = min(len(lines), h + 220)  # 표 하나가 220줄을 넘는 일은 드묾 [설계값 — 실제 4건 표는 50~90줄]
    while i < limit:
        s = lines[i].strip()
        i += 1
        if not s or _PAGE_RE.match(s):
            continue
        if items and _STOP_RE.match(s):
            break
        end = i
        if handle(s, i) == "stop":
            break
    for s in secs:
        s["ok"] = abs(s["sum"] - s["points"]) < 1e-6 and (s["sub"] is None or abs(s["sub"] - s["points"]) < 1e-6)
    return {"items": items, "sections": secs, "total": total, "end": end, "doubt": flags["doubt"]}


def _layout_table(lines, h, cols):
    """칸 위치 읽기: 빈칸으로 칸을 맞춘 글에서 맨 왼쪽 칸(앞 빈칸 1칸 이하)의 짧은 이름 줄 묶음 = 큰 항목, 줄 끝에 빈칸 두 칸 이상
    뒤 숫자 1~2개 = 배점. 배점 줄마다 줄 거리가 가장 가까운(3줄 이내 [설계값 — 디지털새싹 꼴은 0~2줄 [실측]]) 이름 묶음에 붙인다.
    이름 묶음이 남거나 배점 줄이 남으면 읽지 못한 것으로 본다(빈 items)."""
    blocks, pts, total, end = [], [], [], h
    i = _body_start(lines, h)
    limit = min(len(lines), h + 200)
    while i < limit:
        raw = lines[i].rstrip()
        i += 1
        s = raw.strip()
        if not s or _PAGE_RE.match(s):
            continue
        end = i
        cells = re.split(r"\s{2,}", s)
        if _ds(cells[0]) in TOTAL_NAMES:
            total = _join_total(" ".join(cells[1:]).replace("점", ""))
            break
        if (blocks or pts) and _STOP_RE.match(s) and len(raw) - len(raw.lstrip()) <= 1:
            break
        m = re.search(r"\s{2,}(\d{1,3}(?:\.\d+)?)(?:\s+(\d{1,3}(?:\.\d+)?))?\s*$", raw)
        if m and (re.search(r"[가-힣]", raw[:m.start()]) or not raw[:m.start()].strip()):
            pts.append((i, [g for g in m.groups() if g]))  # 설명 줄 끝의 배점, 또는 숫자만 있는 줄("            20   10")
        lead = len(raw) - len(raw.lstrip(" "))
        c0 = cells[0]
        if (lead <= 1 and 2 <= len(_ds(c0)) <= 12 and not re.search(r"\d", c0) and re.search(r"[가-힣]{2}|[가-힣]", c0)
                and c0[0] not in "-ㆍŸ•·▪■□○●▶◆◇*√※("):
            if blocks and blocks[-1]["last"] == i - 1:
                blocks[-1]["last"] = i
                blocks[-1]["parts"].append(c0)
            else:
                blocks.append({"first": i, "last": i, "parts": [c0], "pts": None})
    out = {"items": [], "sections": [], "total": total, "end": end}
    for ln, nums in pts:
        dist = lambda b: 0 if b["first"] <= ln <= b["last"] else min(abs(ln - b["first"]), abs(ln - b["last"]))
        free = [b for b in blocks if b["pts"] is None and dist(b) <= 3]
        if not free:
            return out
        b = min(free, key=dist)
        b["pts"] = (ln, nums)
    if any(b["pts"] is None for b in blocks):
        return out
    for b in blocks:
        ln, nums = b["pts"]
        if cols == 2 and len(nums) != 2:
            return {**out, "items": []}
        vals = [float(x) for x in nums]
        out["items"].append(_item(_join_heads(b["parts"]), vals[0], vals[1] if len(vals) > 1 else None, "",
                                  lines[ln - 1], ln, None, _kind_of(" ".join(b["parts"]))))
    return out


def _finish_extra(got, cols, lines, page_at, starts, base, reader):
    """구역·칸 위치 읽기 결과 → score_table 모양 + 합계 검사. 합계가 총점과 맞고 구역 소계가 모두 맞을 때만 sum_ok True.
    총점 줄이 없으면 맨 위 구역들의 배점 합을 총점으로 본다(모든 항목이 어느 구역 안에 있을 때만)."""
    items = got["items"]
    res = {**base, "items": [], "columns": cols, "sum_doc": None, "sum_pres": None, "sum_ok": None,
           "warnings": list(base.get("warnings", [])), "sections": [], "reader": reader, "source": "표"}
    sd = round(sum(i["points_doc"] or 0 for i in items), 2)
    sp = round(sum(i["points_pres"] or 0 for i in items), 2) if cols == 2 else None
    res["sum_doc"], res["sum_pres"] = sd, sp
    tot = got["total"]
    secs = got["sections"]
    top = [s for s in secs if s["parent"] is None]
    td = tot[0] if tot else None
    tp = tot[1] if len(tot) > 1 else None
    if td is None and top and all(any(_under(i, s, secs) for s in top) for i in items):
        td = round(sum(s["points"] for s in top), 2)
    res["total_doc"], res["total_pres"] = td, (tp if cols == 2 else None)
    checks = [("배점" if cols == 1 else "서류 배점", sd, td)] + ([("발표 배점", sp, tp)] if cols == 2 else [])
    ok = len(items) >= MIN_LEAVES_EXTRA and all(b is not None and abs(a - b) < 1e-6 for _, a, b in checks)
    ok = ok and all(s["ok"] for s in secs) and not got.get("doubt")
    if got.get("doubt"):
        res["warnings"].append("배점 줄 앞에 배점 없는 세부 항목이 여럿이라 어느 항목 배점인지 확실하지 않음")
    res["sum_ok"] = ok
    for nm, a, b in checks:
        if b is not None and abs(a - b) >= 1e-6:
            res["warnings"].append(f"{nm} 합계 {a:g}점 ≠ 표의 총점 {b:g}점 — 빠진 항목이나 잘못 읽은 숫자가 있을 수 있음")
    res["sections"] = [{k: s[k] for k in ("name", "points", "sum", "ok", "kind", "parent", "sub")} for s in secs]
    for s in secs:
        if not s["ok"]:
            res["warnings"].append(f"구역 '{s['name']}' 배점 {s['points']:g}점 ≠ 그 아래 항목 합 {s['sum']:g}점")
    for k, it in enumerate(items, 1):
        pos = starts[it["line"] - 1] if 0 < it["line"] <= len(lines) else 0
        it.update({"id": f"E{k}", "page": page_at(pos), "source": "표",
                   "points": round((it["points_doc"] or 0) + (it["points_pres"] or 0), 2),
                   "verified": ok, "points_pres": it["points_pres"] if cols == 2 else None})
        res["items"].append(it)
    return _trust(res)


def _under(item, sec, secs):
    """item이 sec 구역(또는 그 하위 구역) 안에 있나 — parent 이름을 따라 올라가며 본다."""
    name, seen = item.get("parent"), 0
    while name and seen < 10:
        if name == sec["name"]:
            return True
        name = next((s["parent"] for s in secs if s["name"] == name), None)
        seen += 1
    return False


def _extra_rules(text, lines, page_at, starts, base):
    """줄 읽기가 못 믿을 때 해 보는 규칙 읽기(구역·칸 위치). 머리글 후보마다 둘 다 해 보고 trust True인 첫 결과, 없으면 None.
    함께 돌려주는 zones는 LLM 표 추출이 쓸 배점표 구역 후보 [(머리글 줄, 끝 줄, 읽은 항목 수)]."""
    zones = []
    # 칸 맞춘 글: 구역 안 글 줄의 40% 이상이 앞에 빈칸 4칸 이상이거나 줄 가운데 빈칸 4칸 이상 [설계값 — 디지털새싹 txt는 90% 이상,
    # PDF에서 뽑은 U-LMS·전남·수출입은행은 0% [실측]]
    layout_like = lambda a, b: sum(1 for ln in lines[a:b] if re.search(r"^\s{4,}\S|\S\s{4,}\S", ln)) >= 0.4 * max(
        1, sum(1 for ln in lines[a:b] if ln.strip()))
    for h in _head_lines(lines):
        win = " ".join(lines[max(0, h - 1):h + 3])
        cols = 2 if (DOC_COL.search(win) and PRES_COL.search(win)) else 1
        # 칸을 빈칸으로 맞춘 글이면 칸 위치 읽기만 한다: 구역 읽기는 줄 순서로 이름을 짝짓는데, 칸 맞춘 글은 한 줄에 여러 칸 글이
        # 섞여 이름을 설명 첫 줄로 잘못 붙이고도 합계는 맞아 버린다(디지털새싹 꼴에서 확인 [실측] — 잘못 믿음을 막음)
        readers = [("칸 위치", _layout_table)] if layout_like(h, h + 60) else [("구역", _section_table)]
        for nm, fn in readers:
            got = fn(lines, h, cols)
            if got["items"]:
                res = _finish_extra(got, cols, lines, page_at, starts, base, nm)
                if res["trust"]:
                    return res, zones
            zones.append((h, got["end"], len(got["items"])))
    return None, zones


# ── LLM 표 추출 + 코드 검증 (구현기록 195) ─────────────────────────────────────────────
# 왜 LLM: 표 모양이 기관마다 달라(세로 글자, 쪽을 넘는 표, 칸이 섞여 뽑힌 글) 규칙만으로는 다 못 읽는다. LLM은 표를 사람처럼
#   읽지만 숫자를 틀리거나 지어낼 수 있다 → 메시지 추출과 같은 "LLM 후보 + 코드 확인" 모양: LLM 답을 코드가 원문·숫자·합계로
#   하나라도 어긋나면 버린다(fail-closed). 실제 자료는 로컬 Ollama로만 시험한다(외부 LLM 금지)
LLM_TABLE_SCHEMA = {"type": "object", "properties": {
    "items": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "parent": {"type": "string"},
        "kind": {"type": "string", "enum": ["정성", "정량", "가격", "없음"]},
        "points_doc": {"type": "number"}, "points_pres": {"type": "number"}, "quote": {"type": "string"}},
        "required": ["name", "parent", "kind", "points_doc", "points_pres", "quote"]}},
    "total_doc": {"type": "number"}, "total_pres": {"type": "number"}},
    "required": ["items", "total_doc", "total_pres"]}
LLM_TABLE_SYSTEM = """너는 공공 사업 제안요청서(RFP)의 제안서 평가표를 읽는다. PDF에서 뽑은 글이라 칸이 섞이거나, 큰 항목 이름이 한 줄에 한 글자씩(세로 글자)
나오거나, 배점이 설명 끝 줄·이름 앞·따로 떨어진 줄에 있을 수 있다.
- items: 배점이 적힌 평가 항목을 표 순서대로. name은 원문에 있는 항목 이름 그대로(세로 글자는 붙여서). parent는 그 항목이 속한 큰 항목 이름(없으면 "").
  배점 숫자는 표에 적힌 자리 그대로 쓴다. 큰 항목(부문)에만 배점이 있고 세부 항목 칸에는 숫자가 없으면 그 큰 항목만 item으로 넣고
  세부 항목은 넣지 않는다. 큰 항목의 배점을 세부 항목에 옮겨 적지 마라.
  예) "가나 부문 40 / 세부A ㆍ설명 / 세부B ㆍ설명" → items: [{name:"가나 부문", points_doc:40}] (세부A·세부B는 넣지 않음)
  예) "다라 구역(20) / 세부C 12 / 세부D 8" → items: [{name:"세부C", parent:"다라 구역", points_doc:12}, {name:"세부D", parent:"다라 구역", points_doc:8}]
  kind: 정량(정량적 평가 구역), 정성(정성적 평가 구역), 가격(입찰가격), 모르면 "없음".
  points_doc: 배점(서류·발표 두 열이면 서류 열). points_pres: 발표 열 배점, 발표 열이 없으면 0.
  quote: 그 항목 이름이나 배점이 적힌 원문 구절을 고치지 말고 그대로(5~40자).
- 합계·소계·총계 줄, 감점 항목(예: -1점), 등급별 점수 기준(예: 5건 이상 5점)은 items에 넣지 않는다.
- total_doc: 표의 합계·총계 숫자(서류 열), 없으면 0. total_pres: 발표 열 합계, 없으면 0.
표에 없는 항목이나 숫자를 지어내지 마라."""
# 출력 토큰 상한 [실측]: 1500이면 항목 21개 표(전남 꼴)에서 JSON이 중간에 끊겨(JSONDecodeError) 2500으로. 항목당 약 80토큰
LLM_TABLE_OUT = 2500
LLM_ZONE_MAX_LINES = 160   # 배점표 구역 최대 줄 수 [설계값 — 실제 4건 표는 50~90줄 [실측], 쪽을 넘는 표(수출입은행) 65줄]
# 항목 이름 위치에서 배점 숫자를 찾는 줄 범위: 이름 줄부터 뒤로 LLM_NEAR_AFTER줄 안의 "첫 배점 꼴 숫자 줄", 없으면 앞 LLM_NEAR_BEFORE줄
#   [설계값 — 여러 줄 설명 끝의 배점은 이름 뒤 최대 6줄(전남 꼴), 칸 맞춘 표의 배점은 이름 묶음 뒤 0~2줄(디지털새싹 꼴) [실측]]
LLM_NEAR_BEFORE, LLM_NEAR_AFTER = 2, 8
# 배점 꼴 숫자: 단위가 붙은 숫자("3개월", "100%", "10억", "3년간")·각주 번호("1)")·쉼표 숫자("9,999")는 배점이 아님
_PTS_TOK = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d+)?)(?![\d,]|\s?(?:개월|년|%|명|시간|일|건|원|억|만|차|단계|호|조|월|등급|개|곳|쪽|분|초|배|회|\)))")


def _grand_subtotal(ln):
    """표 끝의 "소 계 100"(기술평가 전체 소계)인가 — 부문 소계("소 계 20")와 가르려고 숫자가 50 이상일 때만 (구현기록 205).
    한국보건사회연구원 RFP(E6 독립 검증)는 배점표가 쪽을 넘고 끝 줄이 "소 계 100"이라 구역이 첫 쪽에서 끊겨 합계가 85로 모자랐다"""
    d = _ds(ln)
    m = re.match(r"소계(\d+(?:\.\d+)?)", d)
    return bool(m) and float(m.group(1)) >= 50


def _llm_zone(lines, zones):
    """LLM에 줄 배점표 구역: 머리글 후보 중 "끝 줄(합계 줄, 없으면 규칙 읽기가 멈춘 줄)까지의 숫자 줄"이 가장 많은 것.
    합계 줄은 머리글 3줄 뒤부터 찾는다(전남 꼴처럼 "계 100"이 머리글 바로 아래 있으면 규칙 읽기가 멈춘 줄까지).
    출력: (시작 줄, 끝 줄) 0부터, 또는 None"""
    best = None
    for h, rule_end, _n in zones:
        tot = next((j for j in range(h + 4, min(len(lines), h + LLM_ZONE_MAX_LINES))
                    if _TOTAL_RE.match(lines[j].strip()) or _ds(re.split(r"\s{2,}", lines[j].strip())[0]) in ("합계", "총계")
                    and re.search(r"\d", lines[j]) or _grand_subtotal(lines[j])), None)
        end = max(rule_end, (tot + 1) if tot is not None else 0)
        end = min(end, h + LLM_ZONE_MAX_LINES)
        start = max(0, h - 1)  # 머리글 위 제목 한 줄까지만 — 더 위의 본문("입찰가격평가 : 10점")은 보내지 않음
        # 머리글 줄이 머리글 낱말로만 된 줄("평가부문 배점 평가항목 평가요소")인 후보를 먼저, 같으면 숫자 줄이 많은 것.
        # 본문 문장("기술능력평가 배점한도를 10점 가산 조정")도 "배점"이 있어 후보가 되는데, 그 구역은 표 앞 설명 글이 많다
        # (수출입은행 꼴 [실측]) — 표 앞의 "입찰가격 10점·기술능력 90점"을 LLM이 표로 읽지 않게
        is_head = bool(_HEAD_WORDS.fullmatch(re.sub(r"[^가-힣]", "", lines[h])))
        score = (is_head, sum(1 for ln in lines[start:end] if re.search(r"\d", ln)))
        if end > h + 2 and (best is None or score > best[2]):
            best = (start, end, score)
    return (best[0], best[1]) if best else None


def _llm_table(lines, zones, page_at, starts, base, warn=None):
    """배점표 구역 글을 LLM에 주고 받은 표를 코드가 검증한다. 출력: (score_table 모양 결과 또는 None, 실패 이유 글).

    검증 (하나라도 어긋나면 None — 지금처럼 가중 끔 + 경고):
      ① 항목 이름이 구역 원문에 있음(빈칸·문장부호 무시, 세로 글자는 이어 붙인 글에서). 이름이 그대로 없으면 이름의 두 글자 이상
         낱말이 모두 원문에 있고 quote가 원문에 있어야 함
      ② 배점 숫자가 그 이름 위치 앞 LLM_NEAR_BEFORE줄 ~ 뒤 LLM_NEAR_AFTER줄 안에 숫자로 있음 ("1 00"처럼 끊긴 숫자도 붙여 봄)
      ③ 총점이 원문에 있는 숫자이고 아래 항목(다른 항목의 parent가 아닌 것) 배점 합 = 총점 (발표 열이 있으면 열마다)
      ④ parent로 가리킨 항목이 배점을 가지면 그 아래 항목 합 = 그 배점(소계 검사)
      ⑤ 아래 항목 MIN_LEAVES_EXTRA개 이상, 같은 이름·같은 parent 항목이 두 번 나오지 않음
    LLM이 꺼져 있거나 실패하면(연결 오류·시간 초과·JSON 오류) (None, 이유) — 오류를 올리지 않는다
    """
    zone = _llm_zone(lines, zones)
    if zone is None:
        return None, "배점표 구역을 찾지 못함"
    a, b = zone
    zl = lines[a:b]
    # 칸 맞춤 빈칸이 긴 글은 토큰만 먹으므로 세 칸 이상 빈칸을 두 칸으로 줄여 보낸다(칸 구분은 남김)
    body = "\n".join(re.sub(r" {3,}", "  ", ln.rstrip()) for ln in zl)
    room = llm.budget(LLM_TABLE_OUT, LLM_TABLE_SYSTEM) - 50
    while llm.est_tokens(body) > room and "\n" in body:
        body = body.rsplit("\n", 1)[0]  # 길면 뒤를 잘라 맞춘다(잘리면 합계 검사가 실패해 믿지 않음)
    try:
        out = llm.call_llm(LLM_TABLE_SYSTEM, "평가표 구역:\n" + body, LLM_TABLE_SCHEMA, temperature=0, out_tokens=LLM_TABLE_OUT,
                           warn=warn, seed=getattr(llm, "SEED", None))
    except Exception as e:  # LLM이 꺼져 있거나 실패 → 규칙 결과 그대로 (구현기록 195)
        return None, f"LLM 호출 실패: {type(e).__name__}"
    raw = out.get("items") if isinstance(out, dict) else None
    if not isinstance(raw, list) or not raw:
        return None, "LLM이 항목을 내지 않음"
    # 원문 대조 준비: 줄마다 정규화 글과 누적 위치(세로 글자처럼 줄을 넘는 이름도 찾게 이어 붙인 글에서 찾고 줄 번호로 되돌림)
    # 둘째 색인: 칸 맞춘 글의 맨 왼쪽 칸만 이어 붙인 글 — "추진  · 목표와…" / "계획"처럼 큰 항목 이름이 설명 칸과 섞여 끊긴 표에서
    # 이름("추진계획")을 찾게 (디지털새싹 꼴 [실측])
    def col0(ln):
        return re.split(r"\s{2,}", ln.strip())[0] if ln.strip() and len(ln) - len(ln.lstrip(" ")) <= 1 else ""
    indexes = []
    for norms in ([llm.norm(ln) for ln in zl], [llm.norm(col0(ln)) for ln in zl]):
        offs, acc = [], 0
        for n in norms:
            offs.append(acc)
            acc += len(n)
        indexes.append(("".join(norms), offs))
    nums_at, pts_at = [], []
    for ln in zl:
        toks = re.findall(r"\d+(?:\.\d+)?", ln)
        vals = {float(t) for t in toks}
        for x, y in zip(toks, toks[1:]):
            if re.fullmatch(r"0\d+", y):
                vals.add(float(x + y))  # "1 00" → 100
        nums_at.append(vals)
        pts_at.append([float(t) for t in _PTS_TOK.findall(ln)])
    import bisect

    def anchors(key):
        """key(정규화한 이름)가 나온 줄 번호들(구역 안 0부터). 두 색인 모두에서 찾는다"""
        out_ = []
        for text_, offs_ in indexes:
            k = text_.find(key)
            while k >= 0 and len(out_) < 20:
                out_.append(bisect.bisect_right(offs_, k) - 1)
                k = text_.find(key, k + 1)
        return out_

    def pts_line(vals, lns):
        """기준 줄마다: 그 줄부터 뒤로 처음 나오는 배점 꼴 숫자 줄(없으면 바로 앞 줄들)에 vals가 모두 있으면 그 줄 번호. 없으면 None.
        "가장 가까운 배점 줄"만 보므로 이웃 항목의 배점을 바꿔 적은 답(품질 30 ↔ 보안 20)은 걸린다"""
        for L in lns:
            fwd = next((j for j in range(L, min(len(zl), L + LLM_NEAR_AFTER + 1)) if pts_at[j]), None)
            back = next((j for j in range(L - 1, max(-1, L - LLM_NEAR_BEFORE - 1), -1) if pts_at[j]), None)
            for j in (fwd, back):
                if j is not None and all(v in pts_at[j] for v in vals):
                    return j
        return None

    def num_in_zone(v):  # 총점: 구역 어디든 숫자로 있으면 됨("1 00" 붙인 것 포함)
        return any(v in s for s in nums_at)

    items, why = [], None
    for r in raw:
        name = str(r.get("name") or "").strip()
        nn = llm.norm(name)
        q = llm.norm(str(r.get("quote") or ""))
        try:
            d = float(r.get("points_doc") or 0)
            p = float(r.get("points_pres") or 0)
        except (TypeError, ValueError):
            return None, f"배점이 숫자가 아님: {name[:20]}"
        if len(nn) < 2:
            return None, "이름이 빈 항목"
        # 배점 숫자를 찾을 기준 줄: 이름이 나온 곳 + (원문에 있는) quote가 나온 곳. 쪽을 넘는 표는 이름과 배점이 다른 쪽에 있어
        # quote 자리("지표 30 …")가 기준이 된다(수출입은행 꼴 [실측])
        qa = anchors(q) if len(q) >= 4 else []
        lns = anchors(nn)
        if not lns:
            toks = [llm.norm(t) for t in re.split(r"\s+|[·및,]", name) if len(llm.norm(t)) >= 2]
            if toks and all(anchors(t) for t in toks) and qa:
                lns = [x for t in toks for x in anchors(t)]
        lns = lns + qa if lns else []
        if not lns:
            return None, f"항목 이름이 원문에 없음: {name[:20]}"
        if d <= 0 and p <= 0:
            continue  # 배점 없는 줄(LLM이 덧붙인 설명 칸)은 합계에 영향이 없어 버리기만 한다
        at = pts_line([v for v in (d, p) if v > 0], lns)
        if at is None:
            return None, f"배점 {d:g}{'/' + format(p, 'g') if p else ''}이 항목 '{name[:20]}' 가까운 배점 줄에 없음"
        kind = r.get("kind") if r.get("kind") in ("정성", "정량", "가격") else None
        items.append({"name": name, "parent": str(r.get("parent") or "").strip() or None, "kind": kind, "doc": d, "pres": p,
                      "quote": str(r.get("quote") or "").strip(), "line": a + lns[0] + 1, "at": at})
    keys = [(llm.norm(i["name"]), llm.norm(i["parent"] or "")) for i in items]
    if len(set(keys)) != len(keys):
        return None, "같은 항목이 두 번 나옴"
    parents = {llm.norm(i["parent"]) for i in items if i["parent"]}
    leaves = [i for i in items if llm.norm(i["name"]) not in parents]
    for i in items:
        if llm.norm(i["name"]) in parents:  # 배점이 있는 큰 항목: 아래 항목 합이 맞아야(소계 검사)
            kids = [x for x in items if x["parent"] and llm.norm(x["parent"]) == llm.norm(i["name"])]
            if abs(sum(x["doc"] for x in kids) - i["doc"]) >= 1e-6 or abs(sum(x["pres"] for x in kids) - i["pres"]) >= 1e-6:
                return None, f"큰 항목 '{i['name'][:20]}' 배점 ≠ 아래 항목 합"
    if len(leaves) < MIN_LEAVES_EXTRA:
        return None, f"아래 항목이 {len(leaves)}개뿐"
    # 한 배점 줄을 두 항목이 같이 쓰면 안 됨(줄의 배점 숫자 수 ÷ 열 수까지만) — 같은 숫자를 두 이름에 붙인 답을 거름
    from collections import Counter
    for j, c in Counter(i["at"] for i in leaves).items():
        if c > max(1, len(pts_at[j]) // (2 if any(i["pres"] > 0 for i in leaves) else 1)):
            return None, "한 배점 줄을 여러 항목이 같이 씀"
    try:
        td, tp = float(out.get("total_doc") or 0), float(out.get("total_pres") or 0)
    except (TypeError, ValueError):
        return None, "총점이 숫자가 아님"
    cols = 2 if (tp > 0 or any(i["pres"] > 0 for i in leaves)) else 1
    sd = round(sum(i["doc"] for i in leaves), 2)
    sp = round(sum(i["pres"] for i in leaves), 2)
    if td <= 0 or not num_in_zone(td):
        return None, "총점이 원문에 없음"
    if abs(sd - td) >= 1e-6:
        return None, f"배점 합계 {sd:g} ≠ 총점 {td:g}"
    if cols == 2 and (tp <= 0 or not num_in_zone(tp) or abs(sp - tp) >= 1e-6):
        return None, f"발표 배점 합계 {sp:g} ≠ 총점 {tp:g}"
    if cols == 2:
        # 열 확인 (지원 님 #216 리뷰 P1, 구현기록 203): 값이 줄 어딘가에 있고 열 합계가 맞아도 서류·발표가 뒤바뀐 답
        #   ("서비스 운영 20 40" ↔ LLM 40/20)이 통과했다. 발표 배점은 배점 지도·질문 순위에 들어가므로 원문 줄의 숫자 순서로 열을 확정한다.
        #   그 줄 배점 숫자가 두 개면 [서류, 발표] 순서와 같아야 하고(같은 값 50/50은 순서 무관), 하나뿐이면 어느 열인지 모르므로 믿지 않는다
        # 열 순서는 머리글에서 정한다(지원 님 재리뷰 P1, 구현기록 204): "평가항목 | 발표 배점 | 서류 배점"처럼 발표가 앞인 표가 있다.
        #   첫 배점 줄 앞의 머리글 줄 중 "서류"·"발표"(DOC_COL·PRES_COL)가 같이 있는 줄에서 먼저 나온 쪽이 첫 열. 그런 줄이 없으면 순서를
        #   모르므로 믿지 않는다(가중 끔) — 모르는 순서로 발표 배점을 쓰면 배점 지도·질문 순위가 틀린다
        first_pts = next((k for k, x in enumerate(pts_at) if x), len(zl))
        order = None
        for ln in zl[:first_pts]:
            md, mp_ = DOC_COL.search(ln), PRES_COL.search(ln)
            if md and mp_:
                order = "doc_first" if md.start() < mp_.start() else "pres_first"
                break
        if order is None:
            return None, "머리글에서 서류·발표 열 순서를 찾지 못함"
        for i in leaves:
            got = pts_at[i["at"]]
            if len(got) != 2:
                return None, f"'{i['name'][:20]}' 배점 줄에서 서류·발표 열을 확정할 수 없음(숫자 {len(got)}개)"
            want = (i["doc"], i["pres"]) if order == "doc_first" else (i["pres"], i["doc"])
            if (got[0], got[1]) != want:
                return None, f"'{i['name'][:20]}' 서류·발표 열이 원문 순서와 다름(원문 {got[0]:g}/{got[1]:g}, 답 {i['doc']:g}/{i['pres']:g})"
    res = {**base, "items": [], "columns": cols, "total_doc": td, "total_pres": tp if cols == 2 else None,
           "sum_doc": sd, "sum_pres": sp if cols == 2 else None, "sum_ok": True, "source": "LLM", "reader": "LLM",
           "sections": [], "warnings": ["배점표를 규칙으로 읽지 못해 LLM이 읽고 코드가 원문·숫자·합계를 확인함 — 표를 한 번 확인해 주세요"]}
    for k, i in enumerate(items, 1):
        leaf = i in leaves
        pos = starts[i["line"] - 1] if 0 < i["line"] <= len(lines) else 0
        pres = i["pres"] if cols == 2 else None
        res["items"].append({"id": f"E{k}", "name": i["name"], "parent": i["parent"], "leaf": leaf,
                             "points_doc": i["doc"], "points_pres": pres, "points": round(i["doc"] + (pres or 0), 2),
                             "desc": "", "quote": i["quote"], "line": i["line"], "page": page_at(pos), "joined": None,
                             "kind": i["kind"], "source": "LLM", "verified": True})
    return _trust(res), None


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
    tab = score_table(rfp, llm_fallback=True, warn=warn)  # 규칙으로 못 믿으면 LLM이 읽고 코드가 확인 (구현기록 195)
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


# ── [E3] 공식 용어 자동 후보 (구현기록 201) ─────────────────────
# 왜: 용어 점검(RC6·crosscheck.check_terms)은 발표 건의 terms 칸이나 전략(build, LLM)의 terms가 있어야 돈다. 팀 앱은 terms를 보내지
#     않고 전략도 만들지 않아 팀 앱 분석에서는 RC6가 늘 "확인 안 함"이었다(계획 9-2). → RFP 글에서 코드로 후보를 뽑는다(LLM 없음, 매번 같음).
# 방법: ① 「」·『』 안 이름(시스템·플랫폼 이름 — 전남 RFP「AI 오픈 플랫폼」) ② "사업명" 줄의 값에서 앞 연도("2026년")와 뒤 꼬리
#     ("구축 사업"·"사업"·"용역"·"구축")를 뗀 핵심 이름. 「」가 사업명 안에 있으면 그 이름만 쓴다(사업명 전체는 발표에서 줄여 말함).
#     ①은 글 앞 HEAD_CHARS 안에서만, 법령·규정·가이드 이름은 뺌. 실제 RFP 4건 + 한빛시로 확인: 한빛시 → "한빛시 AI 민원 안내 서비스"(엔진 예시 세트에 사람이 넣은 값과 같음)
# 한계: 사업명이 쪽 머리말 목차("1. 사업명· · · 2")에만 있으면 건너뜀. 공식 용어가 RFP 본문 다른 곳에만 있으면 못 찾음
_QUOTE_NAME = re.compile(r"[「『]\s*([^」』\n]{2,30}?)\s*[」』]")
_BIZ_LINE = re.compile(r"(?:사|과)\s*업\s*명\s*\)?\s*[:：|]?\s*(?P<v>[^\n|·]{4,80})")  # 과업명(연구 용역 RFP, 수협 E6)
# 사업명 칸이 아니라 실적·인력 표 머리글("사업명 | 사업개요 용역금액(천원) 참여기간 … 발주처 비고")인 줄 — 머리글 낱말이 둘 이상이면 건너뜀
_TABLE_HEAD_WORDS = re.compile(r"사업개요|용역금액|참여기간|발주처|비고|담당업무|계약금액|수행기간|직위")
# pypdf가 숫자를 줄 끝으로 옮긴 사업명("년 년 정보시스템 … 사업 : 2027 ~2028 □") — 앞 짝 잃은 "년"·뒤 ": 숫자…" 꼬리를 뗀다 (구현기록 205)
_ORPHAN_HEAD = re.compile(r"^(?:\s*(?:년|월|차|회)\s+)+")
_MOVED_TAIL = re.compile(r"\s*[:：]\s*[\d\s~.년월□]*$|\s*□\s*$")
_BIZ_TAIL = re.compile(r"\s*(?:구축\s*)?(?:사업|용역)\s*$|\s*구축\s*$")
MAX_AUTO_TERMS = 3
HEAD_CHARS = 3000  # 「」 이름은 앞부분(표지·사업 개요)에서만 — 뒤쪽 「」는 서식·참고 문서 이름이 많음(U-LMS·수출입은행에서 확인)
# 「」 안의 법령·규정 이름은 공식 용어가 아님(디지털새싹「고등교육법」, 수출입은행「…보안 가이드라인」에서 확인)
_LAW_NAME = re.compile(r"(?:법|법률|령|규칙|규정|기준|지침|가이드라인|가이드|조건|고시|훈령|조례|조|항|호)(?:\s*제?\s*\d+\s*(?:조|항|호)(?:의\s*\d+\s*항?)?)?\s*(?:\([^)]*\))?\s*$")


def auto_terms(rfp_text):
    """RFP 글 → [{term, quote}] (최대 3개, 원문에 그대로 있는 말만). 글이 없으면 []."""
    text = rfp_text or ""
    out = []

    def add(t, quote):
        t = re.sub(r"\s+", " ", t).strip(" :：|-·")
        t = re.sub(r"^\d{4}\s*년\s*", "", t)  # 앞 연도("2025년 지역 주도형 …")
        t = re.sub(r"\s+[가-힣]$", "", t)  # 줄이 끊긴 끝 글자 하나("… 시스템 구", U-LMS)
        if _LAW_NAME.search(t):
            return
        if any(t in x["term"] or x["term"] in t for x in out):
            return  # 이미 뽑은 이름과 겹침("…컨설팅" ↔ "…컨설팅 용역")
        if len(t) >= 3 and t in re.sub(r"\s+", " ", text):
            out.append({"term": t, "quote": quote.strip()[:80]})
    for m in _BIZ_LINE.finditer(text):
        v = m.group("v").strip()
        if len(_TABLE_HEAD_WORDS.findall(v)) >= 2:
            continue  # 실적·인력 표 머리글
        v = _MOVED_TAIL.sub("", _ORPHAN_HEAD.sub("", v)).strip()
        if re.search(r"[·.]{3,}|\d+\s*$", v) and len(re.sub(r"[·.\s\d]", "", v)) < 4:
            continue  # 목차 줄
        inner = _QUOTE_NAME.findall(v)
        if inner:
            for t in inner:
                add(t, m.group(0))
        else:
            core = _BIZ_TAIL.sub("", re.sub(r"^\s*\d{4}\s*년\s*", "", v))
            add(core, m.group(0))
        break  # 사업명은 첫 줄만(뒤의 "사업명"은 실적 표 머리 등)
    for m in _QUOTE_NAME.finditer(text[:HEAD_CHARS]):
        if len(out) >= MAX_AUTO_TERMS:
            break
        add(m.group(1), text[max(0, m.start() - 20):m.end() + 10])
    return out[:MAX_AUTO_TERMS]

