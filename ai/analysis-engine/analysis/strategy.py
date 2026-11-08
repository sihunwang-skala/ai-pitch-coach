"""발표 전략 만들기 (검토 N1).

입력: RFP, 우리 회사 정보(강점·실적·협력 업체), 경쟁사 정보(공개 정보 수준), 제안서 요약(선택)
출력: 요구사항·배점, 충족 방법과 실적, 경쟁사 대비 차별점, 요구사항을 넘는 추가 제안, 위험한 곳, 꼭 전달할 메시지, 발표 흐름, 공식 용어

뽑는 항목은 방산 제안 실무자 인터뷰(11/4)의 제안 전략 순서를 따랐다:
RFP 요구사항 식별 → 어떤 강점으로 제시할지 → 실적으로 요구사항을 어떻게 충족하는지 → 경쟁사보다 나은 점 → 요구사항을 넘는 추가 충족·추가 제안.

두 단계로 묻는다.
1. RFP만 읽고 요구사항·배점·공식 용어를 뽑는다. RFP가 길면 묶음으로 나눠 묻고 합친다. 요구사항마다 RFP 원문 인용을 내게 하고 코드가 확인한다.
2. 1단계 요구사항 + 회사·경쟁사 정보로 전략을 짠다. 회사 정보에 없는 실적을 지어내지 않게, 근거는 회사 정보 인용으로 내게 하고 확인한다.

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
    출력: {requirements: [{n, text, kind, points, quote, verified}], terms, evaluation, customer_value: [{text, req}],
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
    reqs.sort(key=lambda r: -(r["points"] or 0))
    for i, r in enumerate(reqs):
        r["n"] = i + 1

    # ── 2단계: 전략 (요구사항 목록 + 평가 방법 + 관련 문단만 고른 회사·경쟁사·제안서)
    req_txt = "\n".join(f"{r['n']}. {r['text']}" + (f" (배점 {r['points']:g})" if r["points"] else "") for r in reqs)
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
