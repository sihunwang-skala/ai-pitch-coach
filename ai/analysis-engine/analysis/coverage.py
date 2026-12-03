"""차별점 ③ — RFP 배점 항목 커버리지: 추적 매트릭스 · 배점 가중 커버리지 · 메시지 중요도(S7) · 요건 경계·산술 (구현기록 135~138).

왜 (핵심메시지 고도화 3절, 결정기록 33): 발표가 움직일 수 있는 점수는 RFP 정성 평가 항목뿐이고 평가위원은 항목마다 등급을 매긴다.
  팀 전략이 약한 곳은 AI가 새로 쓰는 대신 점검으로 잡는다 — 배점 큰 항목이 제안서·슬라이드·스크립트·발화 어디에도 없으면 "빠짐".
  현업 표준 산출물(조견표·요구대응표)과 같은 모양의 추적 표에 네 번째 축(리허설 발화)을 더한 것이 차별점이다.

무엇 (report.coverage):
  rows[]: 추적 매트릭스 한 행 = 요구사항(없으면 평가 항목) ↔ 제안서 / 슬라이드 / 스크립트 / 발화, 칸마다 충족·부분·누락 + 인용·위치
  items[]: 평가 항목별 묶음 — 배점(서류·발표), 칸별 커버 비율, 발표 시간·시간 비율 vs 배점 비율
  weighted: 칸별 배점 가중 커버리지(0~1), alerts[]: 배점 큰 항목 빠짐을 맨 위로, 배점 대비 짧게·길게 말한 항목
  messages[]: 메시지 중요도(S7, 코드 점수·순위), boundaries[]: 요건 경계(여유 0·못 미침·넘음), arithmetic[]: 산술 검사
  map: 배점 지도 — 평가 항목 한 행에 칸 4개·예상/발화 시간·대표 지표(evidence_points). 리허설 전 API(build_map)와 같은 모양 (구현기록 196)
방법: 요구사항마다 칸별 BM25 후보 3개(search.py) → LLM이 "요구사항 1 + 후보 조각"만 보고 칸마다 충족·부분·누락과 인용 → 코드가 인용이
  그 후보 조각에 실제로 있는지 확인(없으면 누락으로 내림). LLM을 못 쓰면(use_llm False, COVERAGE_LLM=off, 호출 실패) 낱말 비율로 코드 판정.
  긴 문서를 통째로 넣지 않는 이유: 로컬 qwen3:8b 8,192토큰, 긴 입력 가운데를 놓침(lost in the middle). 짧은 쌍 판정이 그 대안
요건 경계·산술 함수(bounds_in·check_bound·boundary_checks·arithmetic_in)는 질의응답 재료(QM3)와 같이 쓰는 공용 함수다
"""
import math
import os
import re

from . import crosscheck, llm, search, strategy
from .messages import parse_slides_text, script_by_slide, slide_titles
from .registry import numbers_with_context, expand_ids, quote_prob

SOURCES = ("제안서", "슬라이드", "스크립트", "발화")
COL_KEY = {"제안서": "proposal", "슬라이드": "slides", "스크립트": "script", "발화": "speech"}
STATUS_SCORE = {"충족": 1.0, "부분": 0.5, "누락": 0.0, "확인 필요": 0.0}
JUDGED = ("충족", "부분", "누락")  # LLM이 고를 수 있는 판정. "확인 필요"는 코드만 붙인다(아래 _needs_check)
# 부정·조건 확인 (12/3 지원 님, 구현기록 217): 낱말이 겹친 조각을 근거로 "충족"이라 했는데 그 조각이 "개인정보 암호화 의무를 지키지 않는다"였다.
# 근거 조각에 요구사항에 없는 부정 표현(않·못·아니·미흡·위반·불가·제외)이나 범위를 좁히는 조건·예외(~경우에만·~때만·단,·예외·제외하고)가 있으면 충족·부분 대신 "확인 필요"
# (점수 0, 배점 지도에 따로 표시). 요구사항 자체에 같은 표현이 있으면("외부로 전송하지 않을 것") 그대로 둔다.
# 평범한 "~면"(바뀌면 바로 반영)은 동작 설명이라 조건으로 안 본다(한빛시 시험에서 2건 오탐). 한계: 낱말 목록으로 본다 —
# 긍정 뜻의 부정어는 확인 필요로 뜰 수 있다(틀린 충족보다 한 번 더 보는 쪽)
NEGATION = re.compile(r"지\s*(않|못)|하지\s*않|않(는|았|습|음|다|고)|못\s*(하|했|합)|아니(다|며|고|라|ㅂ|오)|아닌|미흡|미준수|위반|불가|제외(한|하|됨|되)")
CONDITION = re.compile(r"경우에만|경우에\s*한|때에?만|에\s*한해|한하여|(?<![가-힣])단[,\s]|예외|조건부|제외하고|를\s*빼고")

# 요구사항 쪽 금지 표현("…하지 말 것", "금지") — 이런 요구사항에는 "…하지 않습니다"가 오히려 충족 근거다
REQ_NEGATIVE = re.compile(r"말\s*(것|아야)|금지|불허|해서는\s*안")


def _needs_check(req_text, frag):
    """근거 조각에 요구사항에 없는 부정·조건이 있으면 그 이유 글, 없으면 None."""
    req, frag = req_text or "", frag or ""
    if NEGATION.search(frag) and not (NEGATION.search(req) or REQ_NEGATIVE.search(req)):
        return "근거 문장에 부정 표현이 있음: " + NEGATION.search(frag).group(0)
    if CONDITION.search(frag) and not CONDITION.search(req):
        return "근거 문장에 조건·예외가 있음: " + CONDITION.search(frag).group(0).strip()
    return None
# 칸마다 후보 수 [설계값]: 핵심메시지 3절 "3~5개"의 아래쪽 — 4칸 × 3개 × 조각 ≤220자 ≈ 2,700자로 8B 모델 한 번에 충분히 짧게
TOP_K = 3
# LLM 없이 판정할 때 낱말 비율 기준 [설계값]: 요구사항 조각의 절반 이상이 한 조각에 있으면 충족, 1/4 이상이면 부분.
# 사람이 채운 추적 표와 셀 일치율(성공 기준)을 재기 전의 출발값이다. LLM 판정이 기본이고 이것은 대비책
CODE_FULL, CODE_PART = 0.5, 0.25
# 배점 대비 시간 [설계값]: 시간 비율이 배점 비율의 절반 아래면 "짧게", 두 배 넘으면 "길게". 항목 배점 비율이 15%이면 7.5% 아래(15분 발표의
# 67초)나 30% 위. 실무 권고는 "배점 비율대로 시간 배분"(멘토링 대체 기록 Q0)이고 폭은 근거가 없어 넉넉히 잡음
TIME_SHORT, TIME_LONG = 0.5, 2.0
# 평가 항목과 이어진 발화 시간이 전체 말한 시간의 30% 아래면 시간 비율은 참고만 [설계값]: 대부분이 인사·일반 설명이면 비율이 흔들린다
TIME_MIN_LINKED = 0.3
# 문장·슬라이드를 평가 항목에 이을 때 겹쳐야 하는 서로 다른 조각 수 [설계값]: 1개는 "사업"·"시스템" 같은 낱말 하나로 우연히 이어짐
LINK_MIN_TOKENS = 2
COVER_SYSTEM = """너는 제안 평가 보조다. RFP 요구사항(또는 평가 항목) 하나와, 출처별 후보 조각(제안서·슬라이드·스크립트·발화)을 받는다.
출처마다 그 요구사항을 다루는 조각이 있는지 판정한다.
- 충족: 요구사항의 핵심(무엇을 어떻게 하는지, 숫자 조건이 있으면 그 숫자)을 구체적으로 다룬다
- 부분: 일부만 다루거나 이름만 언급한다
- 누락: 후보 조각 중 그 요구사항을 다루는 것이 없다
출처마다 한 줄씩 답한다. cand는 근거 조각 번호(누락이면 0), quote는 그 조각에서 고치지 말고 그대로 복사한 구절(10~60자, 누락이면 빈 문자열).
후보에 없는 내용을 지어내지 마라. 한국어로 답한다."""
COVER_SCHEMA = {"type": "object", "properties": {"cells": {"type": "array", "items": {"type": "object", "properties": {
    "source": {"type": "string", "enum": list(SOURCES)}, "status": {"type": "string", "enum": list(JUDGED)},
    "cand": {"type": "integer"}, "quote": {"type": "string"}}, "required": ["source", "status", "cand", "quote"]}}},
    "required": ["cells"]}


# ── 요건 경계 · 산술 (공용, QM3와 같이 씀) ─────────────────────────────────────────
def bounds_in(text):
    """글 속 한도: [{v, unit, op, frag, a, b, subject}] — "정답률 90% 이상"(>=), "3분 이내"(<=), "6개월 안에"(<=), "최대 20명"(<=).
    숫자 읽기·한도 표시는 registry.numbers_with_context와 같다(그 함수의 op가 있는 것만)."""
    return [x for x in numbers_with_context(text) if x["op"]]


# 요구로 읽는 RFP 한도 낱말 [설계값]: 문서체(이상·이내·이하·미만·초과·안에·까지·최소·최대·넘지 않)만. 말투(넘는·넘고·안쪽)와 "+" 표기는 뺀다
FORMAL_BOUNDS = {"이상", "이내", "이하", "미만", "초과", "안에", "까지", "최소", "최대", "최고", "넘지않"}


def check_bound(value, unit, bound):
    """값 하나를 한도 하나에 맞대 본다. 단위가 다르면 None.

    출력: {"status": "못 미침"|"넘음"|"여유 0"|"여유 있음", "margin": 유리한 쪽으로 남은 값(음수면 어김), "limit", "op"}
    "여유 0"은 한도에 딱 붙은 값(최소 90% 이상인데 90%, 6개월 안에인데 6개월째 끝) — 멘토 샘플 보고서가 서면에서 짚는 "여유 0".
    어긴 것은 아니지만 평가위원이 "일정이 밀리면?"·"90%를 못 넘으면?"을 물을 곳이다
    """
    if unit != bound["unit"]:
        return None
    lim, op = bound["v"], bound["op"]
    margin = value - lim if op in (">=", ">") else lim - value
    if op in (">=", "<="):
        status = "못 미침" if margin < 0 and op == ">=" else "넘음" if margin < 0 else "여유 0" if margin == 0 else "여유 있음"
    else:
        status = ("못 미침" if op == ">" else "넘음") if margin <= 0 else "여유 있음"
    return {"status": status, "margin": round(margin, 3), "limit": lim, "op": op}


def boundary_checks(rfp_text, claims):
    """RFP 한도마다 같은 항목의 값(제안서·슬라이드·발화)을 맞대 본다.

    입력: rfp_text, claims [{text 문장, source "제안서"|"슬라이드"|"스크립트"|"발화", t(발화면), line, slide}]
    같은 항목: 단위가 같고 RFP 한도 문장과 값 문장의 낱말(crosscheck.stems 앞 2글자)이 1개 이상 겹침 — 숫자 대조(check_numbers)와 같은 기준
    값 문장에도 같은 방향·같은 값의 한도가 붙어 있으면("정답률 90% 이상 항목만") RFP 기준을 그대로 옮겨 적은 것 → "기준 그대로"
    출력: [{status, margin, limit, op, unit, value, said_frag, rfp_frag, rfp_text, source, text, t, line, slide}]
          "못 미침"·"넘음" → "여유 0" → "여유 있음" → "기준 그대로" 순. "여유 있음"·"기준 그대로"도 남겨 둔다(질문 재료가 고름)
    """
    bounds = []
    for seg in search.segments(rfp_text, "RFP"):
        # RFP 쪽 한도는 문서체 한도 낱말만: "7분을 넘고"(현황 설명)는 요구가 아니다 — 한빛시 RFP "평일 오후 평균 대기 시간이 7분을 넘고"
        for b in [b for b in bounds_in(seg["text"]) if b["op_word"] in FORMAL_BOUNDS]:
            bounds.append({**b, "text": seg["text"], "stems": crosscheck.stems(seg["text"]), "line": seg.get("line")})
    out, seen = [], {}
    up = lambda op: op in (">=", ">")  # noqa: E731 — 한도 방향(아래 한도인가)
    for c in claims:
        st = crosscheck.stems(c["text"])
        for x in numbers_with_context(c["text"]):
            # 지금 상태·출발값은 약속한 값이 아니다 → 맞대지 않음 (한빛시 제안서 표 "7분 이상 → 3분 이내", 대본 "7분에서 3분 안쪽으로"):
            # ① 숫자 바로 뒤 "에서·부터"(출발값) ② 같은 문장에서 숫자 앞에 "현재·지금·기존·현황"("지금은 평일 오후 평균 대기 시간이 7분")
            # ③ 값에 붙은 한도가 RFP 한도와 반대 방향("7분 이상" ↔ "3분 이내")
            if re.match(r"^\s*(에서|부터)", c["text"][x["b"]:]) or re.search(r"현재|지금|기존|현황", c["text"][:x["a"]]):
                continue
            for b in bounds:
                if b["unit"] != x["unit"] or not (st & b["stems"]):
                    continue
                if x["op"] and up(x["op"]) != up(b["op"]):
                    continue
                r = check_bound(x["v"], x["unit"], b)
                if r is None:
                    continue
                if x["op"] and x["v"] == b["v"]:
                    r["status"] = "기준 그대로"  # "정답률 90% 이상 항목만"·"90%가 넘는 항목만": RFP 기준을 옮겨 말함
                # 같은 출처에서 같은 값·같은 한도는 한 줄로(첫 위치를 남기고 count에 횟수) — 슬라이드마다 "6개월"이 되풀이되어 목록이 길어졌다
                k = (c.get("source"), x["v"], x["unit"], b["v"], b["op"])
                if k in seen:
                    seen[k]["count"] += 1
                    continue
                row = {**r, "unit": x["unit"], "value": x["v"], "said_frag": x["frag"], "rfp_frag": b["frag"],
                       "rfp_text": b["text"][:160], "rfp_line": b["line"], "source": c.get("source"),
                       "text": c["text"][:160], "t": c.get("t"), "line": c.get("line"), "slide": c.get("slide"), "count": 1}
                seen[k] = row
                out.append(row)
    order = {"못 미침": 0, "넘음": 0, "여유 0": 1, "여유 있음": 2, "기준 그대로": 3}
    return sorted(out, key=lambda r: (order[r["status"]], r.get("t") or 0))


# 산술 검사 표현 [설계값]: 제안 문서·발표에서 흔한 꼴만 — "A 중 P%(약 B)", "A → B (C 감소)", "A에서 B로 P% 단축", "A × B = C"
_DOWN = re.compile(r"^\s*\)?\s*(?:로|으로|가|이|씩)?\s*(감소|줄|절감|단축|낮|증가|늘|향상|높|개선)")
_TIMES = re.compile(r"^\s*(?:×|x|X|\*|곱하기)\s*$")
_EQUALS = re.compile(r"^\s*=\s*(?:총|모두|합계)?\s*(?:약\s*)?$")


def _close(stated, expected, approx):
    """말한(적은) 값이 계산 값과 같다고 볼 수 있나: 어림 표시(약·정도)면 ±5%, 아니면 반올림 차이(±0.5 또는 ±0.5%) 안.
    ±0.5: 정수로 반올림한 값(1,234 × 15% = 185.1 → "185건")은 맞게, "2 × 2 = 5"는 틀리게 (±1이면 5도 맞음이 됨 — 시험으로 확인)"""
    if approx:
        return abs(stated - expected) <= abs(expected) * crosscheck.APPROX_TOL
    return abs(stated - expected) <= max(0.5, abs(expected) * 0.005)


def arithmetic_in(text):
    """한 문장(조각) 안의 산술 표현을 계산해 본다. 출력: [{kind, expr, expected, stated, ok, frags}]

    ① 비율 "1,200건 … 그중 62%(약 744건)": A × P% = B  ② 차이 "1,200건 → 약 830건 (하루 370통 감소)": |A − B| = C
    ③ 변화율 "7분에서 3분으로 57% 단축": |A − B| ÷ A = P%  ④ 곱 "상담사 2명 × 주 2시간 = 4시간": A × B = C
    숫자는 crosscheck 규칙으로 읽고(통 → 건 같은 단위 묶음), 같은 단위끼리만 잇는다(①의 A·B, ②의 A·B·C, ③의 A·B).
    확인 못 하는 것: 문장을 넘는 계산, 단위 바꿈(분 ↔ 시간), "절반"처럼 글로 쓴 비율
    """
    nums = numbers_with_context(text)
    out = []
    for i, a in enumerate(nums):
        # ① 비율: A(단위 u) 다음 P%가 20자 안, 그다음 B(u)가 12자 안
        if i + 2 < len(nums) and a["unit"] != "%":
            p, b = nums[i + 1], nums[i + 2]
            if (p["unit"] == "%" and b["unit"] == a["unit"] and p["a"] - a["b"] <= 20 and b["a"] - p["b"] <= 12):
                exp = a["v"] * p["v"] / 100
                out.append({"kind": "비율", "expr": f"{a['frag']} × {p['frag']} = {b['frag']}", "expected": round(exp, 2),
                            "stated": b["v"], "ok": _close(b["v"], exp, b["approx"]), "frags": [a["frag"], p["frag"], b["frag"]]})
                continue
            # ③ 변화율: A(u)·B(u) 다음 P% + 줄·단축·향상
            if (p["unit"] == a["unit"] and b["unit"] == "%" and a["unit"] != "%" and p["a"] - a["b"] <= 12
                    and b["a"] - p["b"] <= 12 and _DOWN.match(text[b["b"]:])) and a["v"]:
                exp = abs(a["v"] - p["v"]) / a["v"] * 100
                out.append({"kind": "변화율", "expr": f"{a['frag']} → {p['frag']} = {b['frag']}", "expected": round(exp, 1),
                            "stated": b["v"], "ok": abs(b["v"] - exp) <= (exp * crosscheck.APPROX_TOL if b["approx"] else 1.0),
                            "frags": [a["frag"], p["frag"], b["frag"]]})
                continue
            # ② 차이: A(u)·B(u)·C(u) + C 뒤 감소·증가 (사이 간격 각 20자 안)
            if (p["unit"] == a["unit"] == b["unit"] and p["a"] - a["b"] <= 20 and b["a"] - p["b"] <= 20
                    and _DOWN.match(text[b["b"]:])):
                exp = abs(a["v"] - p["v"])
                out.append({"kind": "차이", "expr": f"{a['frag']} − {p['frag']} = {b['frag']}", "expected": round(exp, 2),
                            "stated": b["v"], "ok": _close(b["v"], exp, b["approx"]), "frags": [a["frag"], p["frag"], b["frag"]]})
                continue
        # ④ 곱: A × B = C (곱하기 기호와 = 가 글에 있을 때만 — 말로 한 곱셈은 표현이 너무 다양해 이번엔 안 봄)
        if i + 2 < len(nums):
            p, b = nums[i + 1], nums[i + 2]
            if _TIMES.match(text[a["b"]:p["a"]]) and _EQUALS.match(text[p["b"]:b["a"]]):
                exp = a["v"] * p["v"]
                out.append({"kind": "곱", "expr": f"{a['frag']} × {p['frag']} = {b['frag']}", "expected": round(exp, 2),
                            "stated": b["v"], "ok": _close(b["v"], exp, b["approx"]), "frags": [a["frag"], p["frag"], b["frag"]]})
    return out


def arithmetic_checks(sources):
    """조각 목록(제안서·슬라이드·발화)마다 arithmetic_in. 입력 [{text, source, t, line, slide}] / 출력: 틀린 것 먼저."""
    out = []
    for s in sources:
        for r in arithmetic_in(s["text"]):
            out.append({**r, "source": s.get("source"), "text": s["text"][:160], "t": s.get("t"), "line": s.get("line"),
                        "slide": s.get("slide")})
    return sorted(out, key=lambda r: (r["ok"], r.get("t") or 0))


# ── 추적 매트릭스 ─────────────────────────────────────────────────────────
def _columns(project, sents):
    """칸별 조각 [{text, …위치}]: 제안서 줄 조각, 슬라이드(장마다 글자), 스크립트(장마다 대사 문장), 발화(전사 문장)."""
    prop = search.segments(project.get("proposal_text") or "", "제안서")
    slides = [{"text": s["text"].replace("\n", " "), "slide": s["n"], "source": "슬라이드"}
              for s in parse_slides_text(project.get("slides_text") or "") if s["text"].strip()]
    script = []
    by = script_by_slide(project.get("script_text") or "")
    for n, body in sorted(by.items()):
        for sent in re.split(r"(?<=[.!?다요])\s+", body):
            if sent.strip():
                script.append({"text": sent.strip(), "slide": n or None, "source": "스크립트"})
    speech = [{"text": s["text"], "t": s["start"], "end": s.get("end", s["start"]), "source": "발화"} for s in sents or []]
    return {"제안서": prop, "슬라이드": slides, "스크립트": script, "발화": speech}


# RFP 절 제목: "1. 사업 개요", "Ⅱ. 추진 배경", "제2장 사업 목표". 절차 절(평가·배점·요구사항 목록·제출·입찰)은 평가 항목 내용이 아니라 뺀다 [설계값]
SECTION_RE = re.compile(r"^\s*(?:[IVXⅠ-Ⅹ]+\.|\d{1,2}\.|제\s*\d+\s*[장절])\s*(\S.{0,38})$")
PROCEDURAL = re.compile(r"평가|배점|요구\s*사항|제안\s*발표|제출|입찰|일반\s*사항|계약|유의|붙임|서식")
SECTION_MAX = 600  # 항목마다 붙일 RFP 본문 글자 수 상한 [설계값]: LLM에 보여 줄 "관련 RFP 내용"이 후보 조각보다 길어지지 않게


def rfp_sections(rfp_text):
    """RFP를 절 제목으로 나눈다: [{head, body}] (절차 절 제외). 제목 줄은 짧고(40자 안) 문장 끝(다.)으로 끝나지 않는 번호 줄."""
    out, cur = [], None
    for ln in (rfp_text or "").replace("\f", "\n").split("\n"):
        m = SECTION_RE.match(ln)
        if m and not re.search(r"다\.?\s*$", ln):
            cur = {"head": m.group(1).strip(), "body": ""}
            out.append(cur)
        elif cur is not None and ln.strip():
            cur["body"] = (cur["body"] + " " + ln.strip()).strip()
    return [x for x in out if not PROCEDURAL.search(x["head"])]


def item_context(items, rfp_text):
    """평가 항목마다 관련 RFP 본문: 절 제목이 그 항목 이름·주요 평가 내용과 낱말을 나누면 그 절 본문을 붙인다. 출력 {항목 id: 글}.

    왜: "사업 이해도: 현황·문제와 사업 목표 이해" 같은 항목은 요구사항 번호 줄과 이어지지 않고, 발표는 항목 낱말 대신 내용
    ("하루 1,200건", "대기 7분")을 말한다. RFP의 "추진 배경과 현황"·"사업 목표" 절 본문을 항목 글에 더하면 그 숫자·낱말로
    발화 후보를 찾을 수 있다(한빛시 가상 RFP로 확인 — 붙이기 전엔 사업 이해도 발화 후보 0개). 제목 1개가 여러 항목과 비슷하면 BM25 1위 하나에만
    """
    if not items:
        return {}
    idx = search.BM25([f"{i['name']} {i.get('desc', '')}" for i in items])
    toks = [set(search.tokens(f"{i['name']} {i.get('desc', '')}")) for i in items]
    out = {}
    for sec in rfp_sections(rfp_text):
        top = idx.top(sec["head"], k=1)
        if top and set(search.tokens(sec["head"])) & toks[top[0][0]]:
            iid = items[top[0][0]]["id"]
            out[iid] = (out.get(iid, "") + f" [{sec['head']}] {sec['body']}").strip()[:SECTION_MAX]
    return out


def _rows(basis, context=None):
    """추적 표의 행: 요구사항마다 한 행 + 요구사항이 하나도 이어지지 않은 평가 항목은 항목 자체를 한 행으로(배점이 있는데 점검을 빠뜨리지 않게).
    평가 항목 행은 관련 RFP 본문(item_context)을 검색 질의와 LLM 입력("관련 RFP 내용")에 같이 쓴다."""
    context = context or {}
    items = [i for i in basis["score_table"].get("items", []) if i.get("leaf", True)]
    rows = []
    for r in basis["requirements"]:
        rid = r.get("req_id")
        rows.append({"id": rid or f"R{r.get('n')}", "req_id": rid, "kind": r.get("kind"), "text": r["text"],
                     "query": f"{r['text']} {strategy.ID_HINTS.get((rid or '')[:3], '')}".strip(),
                     "eval_item": r.get("eval_item"), "eval_name": r.get("eval_name"), "eval_sure": r.get("eval_sure"),
                     "points_doc": r.get("points_doc"), "points_pres": r.get("points_pres"), "row_type": "요구사항"})
    linked = {r["eval_item"] for r in rows if r["eval_item"]}
    for i in items:
        if i["id"] not in linked:
            rows.append({"id": i["id"], "req_id": None, "kind": "평가 항목", "text": f"{i['name']}: {i.get('desc', '')}".strip(": "),
                         "query": f"{i['name']} {i.get('desc', '')} {context.get(i['id'], '')}".strip(),
                         "context": context.get(i["id"], "")[:300], "eval_item": i["id"], "eval_name": i["name"],
                         "eval_sure": True, "points_doc": i.get("points_doc"), "points_pres": i.get("points_pres"),
                         "row_type": "평가 항목"})
    return rows


def _cands(row, cols, idx):
    """칸마다 BM25 후보 TOP_K개. 제안서 조각 중 그 요구사항 번호를 적은 조각("SFR-002·003")은 맨 앞에 넣는다(명시적 연결)."""
    out = {}
    for src in SOURCES:
        segs = cols[src]
        if not segs:
            out[src] = None  # 자료 없음 (칸 자체가 비어 판정하지 않음)
            continue
        top = [i for i, _ in idx[src].top(row["query"], k=TOP_K)]
        if src == "제안서" and row.get("req_id"):
            named = [i for i, s in enumerate(segs) if row["req_id"] in expand_ids(s["text"])]
            top = list(dict.fromkeys(named[:2] + top))[:TOP_K + 1]
        out[src] = [segs[i] for i in top]
    return out


def _fmt_t(t):
    return f"{int(t // 60)}분 {int(t % 60)}초"


def _ask(row, cands, warn):
    """LLM 한 번: 요구사항 1 + 칸별 후보 → {출처: (상태, 후보 번호, 인용)}. 실패하면 예외(부르는 쪽이 코드 판정으로)."""
    lines = []
    for src in SOURCES:
        cs = cands.get(src)
        if not cs:
            continue
        lines.append(f"[{src}]")
        for k, c in enumerate(cs, 1):
            where = f"({_fmt_t(c['t'])}) " if src == "발화" else (f"(장 {c['slide']}) " if c.get("slide") else "")
            lines.append(f"{k}. {where}{c['text']}")
    ctx = f"\n관련 RFP 내용: {row['context']}" if row.get("context") else ""
    user = f"요구사항: {row['text']}{ctx}\n\n후보 조각:\n" + "\n".join(lines)
    out = llm.call_llm(COVER_SYSTEM, user, COVER_SCHEMA, temperature=0, out_tokens=600, warn=warn, seed=llm.SEED)
    got = {}
    for c in out.get("cells", []):
        if c.get("source") in SOURCES and c["source"] not in got:
            got[c["source"]] = (c.get("status"), c.get("cand") or 0, c.get("quote") or "")
    return got


def _cell(src, cs, status, cand, quote, method, sents=None, words=None, req_text=""):
    """칸 하나: 인용 확인 → 위치·확신값 붙이기. 인용이 후보에 없으면 "누락"으로 내리고 rejected에 이유."""
    cell = {"status": status, "quote": "", "method": method, "rejected": "", "cand": None}
    if status in ("충족", "부분"):
        k = cand - 1 if isinstance(cand, int) and 1 <= cand <= len(cs) else None
        hit = k if k is not None and llm.in_text(quote, cs[k]["text"], 6) else next(
            (j for j, c in enumerate(cs) if llm.in_text(quote, c["text"], 6)), None)
        if hit is None:
            cell.update(status="누락", rejected="인용이 후보 조각에 없음")
            return cell
        c = cs[hit]
        cell.update(quote=quote, cand=hit + 1)
        for key in ("line", "page", "slide", "t"):
            if c.get(key) is not None:
                cell[key] = c[key]
        if src == "발화" and words:
            cell["prob"] = quote_prob(quote, c["t"], sents, words)
        why = _needs_check(req_text, c["text"])  # 부정·조건이 있는 조각이면 판정 보류(구현기록 217)
        if why:
            cell.update(status="확인 필요", judged=status, check_reason=why)
    return cell


def _code_cell(src, row, cs):
    """LLM 없이: 후보 중 낱말 비율이 가장 높은 조각으로 충족(≥0.5)·부분(≥0.25)·누락.

    낱말 비율의 방향 [설계값]: 요구사항 행은 "요구사항 조각 중 후보에 있는 비율"(요구사항 글만, 보충 낱말 빼고 — 보충 낱말은 검색용).
    평가 항목 행은 질의가 RFP 본문까지 붙어 길어서 그 비율이 늘 낮다 → "후보 조각 중 항목 글에 있는 비율"(그 조각이 이 항목 내용을 말하나)
    """
    if not cs:
        return {"status": "누락", "quote": "", "method": "낱말 겹침", "rejected": "겹치는 조각 없음", "cand": None, "overlap": 0.0}
    if row.get("row_type") == "평가 항목":
        ov = [(search.overlap(c["text"], row["query"]), j) for j, c in enumerate(cs)]
    else:
        ov = [(search.overlap(row["text"], c["text"]), j) for j, c in enumerate(cs)]
    best, j = max(ov, key=lambda x: (x[0], -x[1]))
    status = "충족" if best >= CODE_FULL else "부분" if best >= CODE_PART else "누락"
    cell = {"status": status, "quote": cs[j]["text"][:80] if status != "누락" else "", "method": "낱말 겹침", "rejected": "",
            "cand": j + 1 if status != "누락" else None, "overlap": round(best, 2)}
    if status != "누락":
        for key in ("line", "page", "slide", "t"):
            if cs[j].get(key) is not None:
                cell[key] = cs[j][key]
        why = _needs_check(row.get("text", ""), cs[j]["text"])  # 낱말이 겹쳐도 부정·조건이 있으면 확인 필요(구현기록 217)
        if why:
            cell.update(status="확인 필요", judged=status, check_reason=why)
    return cell


# LLM으로 판정할 행 수 상한 [설계값]: 실제 RFP는 요구사항 번호 줄이 60~100개(U-LMS 98·전남 64, 숫자만 셈)라 행마다 묻으면
# 로컬 qwen3:8b(한 번 5~10초 어림)로 10분이 넘는다. 무게(배점) 큰 평가 항목의 행부터 40행만 LLM, 나머지는 낱말 겹침(칸마다 method로 표시)
MAX_LLM_ROWS = int(os.environ.get("COVERAGE_LLM_ROWS", "40"))


def matrix(rows, cols, use_llm=True, warn=None, sents=None, words=None, weights=None):
    """추적 매트릭스: 행마다 칸 4개 판정. 출력 rows(그 자리에서 cells·method를 붙임), 쓴 방법("llm"/"code"/"code+llm").

    LLM: 행마다 한 번(_ask). 행이 MAX_LLM_ROWS보다 많으면 weights(평가 항목 무게) 큰 항목의 행부터 그만큼만 묻고 경고.
    llm.PARALLEL이 off가 아니면 행들을 동시에 묻는다(전체 동시 요청은 llm.MAX_CONCURRENCY 자리가 막음 — 구현기록 89).
    """
    idx = {src: search.BM25([s["text"] for s in cols[src]]) for src in SOURCES if cols[src]}
    want_llm = use_llm and os.environ.get("COVERAGE_LLM", "on").strip().lower() not in ("off", "0", "false")
    cands = [_cands(row, cols, idx) for row in rows]
    ask = []
    if want_llm:
        order = sorted(range(len(rows)), key=lambda k: (-((weights or {}).get(rows[k].get("eval_item")) or 0), k))
        ask = [k for k in order if any(cands[k].values())][:MAX_LLM_ROWS]
        if len([k for k in order if any(cands[k].values())]) > MAX_LLM_ROWS and warn is not None:
            warn.append(f"추적 표: 행이 {len(rows)}개라 배점 큰 항목의 {MAX_LLM_ROWS}행만 LLM으로, 나머지는 낱말 겹침으로 판정")
    got, errors = {}, []

    def one(k):
        try:
            return k, _ask(rows[k], cands[k], warn), None
        except Exception as e:  # 한 행이 실패해도 다른 행·리포트는 나온다
            return k, None, e
    if ask and llm.PARALLEL != "off" and len(ask) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(llm.MAX_CONCURRENCY, len(ask))) as ex:
            results = list(ex.map(one, ask))
    else:
        results = [one(k) for k in ask]
    for k, g, e in results:
        if e is not None:
            errors.append(e)
        else:
            got[k] = g
    if errors and warn is not None:
        warn.append(f"추적 표 LLM 판정 실패(그 행은 낱말 겹침으로 판정): {errors[0]}")
        if len(errors) > 1:
            warn.append(f"추적 표 LLM 판정 {len(errors)}행 실패 — 그 행들은 낱말 겹침으로 판정")
    used = set()
    for k, row in enumerate(rows):
        cells = {}
        for src in SOURCES:
            cs = cands[k][src]
            if cs is None:
                cells[COL_KEY[src]] = None
                continue
            if k in got:
                st, cand, q = got[k].get(src, ("누락", 0, ""))
                cells[COL_KEY[src]] = _cell(src, cs, st if st in JUDGED else "누락", cand, q, "llm", sents, words,
                                                req_text=row.get("text", ""))
                used.add("llm")
            else:
                cells[COL_KEY[src]] = _code_cell(src, row, cs)
                used.add("code")
        row["cells"] = cells
        row["candidates"] = {COL_KEY[s]: len(cands[k][s] or []) for s in SOURCES}
    return rows, "+".join(sorted(used)) or None


# ── 배점 가중 커버리지 · 항목별 시간 ───────────────────────────────────────────
def _weights(tab):
    """평가 항목 무게: 배점표를 믿을 수 있으면 발표 배점(열이 없으면 서류 배점), 아니면 모두 1(같은 무게). 출력: ({id: 무게}, 근거 이름)."""
    items = [i for i in tab.get("items", []) if i.get("leaf", True)]
    if not items:
        return {}, None
    if tab.get("trust"):
        if any(i.get("points_pres") for i in items):
            return {i["id"]: i.get("points_pres") or 0.0 for i in items}, "발표 배점"
        return {i["id"]: i.get("points_doc") or 0.0 for i in items}, "서류 배점(발표 배점 열 없음)"
    return {i["id"]: 1.0 for i in items}, "같은 무게(배점표를 확실히 읽지 못함)"


def _item_docs(items, rows, context=None):
    """평가 항목마다 잇기용 글: 이름 + 주요 평가 내용 + 그 항목에 이어진 요구사항 글 + 관련 RFP 본문(item_context)."""
    context = context or {}
    return [f"{i['name']} {i.get('desc', '')} " + " ".join(r["text"] for r in rows if r.get("eval_item") == i["id"])
            + " " + context.get(i["id"], "") for i in items]


def _link(texts, items, docs, titles=None):
    """조각(문장·슬라이드)마다 가장 가까운 평가 항목 id (BM25 1위 + 서로 다른 조각 LINK_MIN_TOKENS개 이상 겹침). 없으면 None.

    titles(슬라이드 제목)가 주어지면 제목에 평가 항목 이름이 그대로 있는 장("05 기대 효과")은 그 항목으로 먼저 잇는다 —
    제안 발표 장 제목은 평가 항목 순서를 따르는 관행(PMR "평가항목 순서")이 있고, 낱말 잇기보다 확실하다
    """
    if not items:
        return [None] * len(texts)
    idx = search.BM25(docs)
    toks = [set(search.tokens(d)) for d in docs]
    out = []
    for k, t in enumerate(texts):
        title = llm.norm(titles[k]) if titles and k < len(titles) and titles[k] else ""
        named = [i["id"] for i in items if title and len(llm.norm(i["name"])) >= 2 and llm.norm(i["name"]) in title]
        if len(named) == 1:
            out.append(named[0])
            continue
        top = idx.top(t, k=1)
        if top and len(set(search.tokens(t)) & toks[top[0][0]]) >= LINK_MIN_TOKENS:
            out.append(items[top[0][0]]["id"])
        else:
            out.append(None)
    return out


def item_time(items, rows, project, sents, slides_report, context=None):
    """평가 항목마다 발표에서 쓴 시간(초). 출력: ({id: 초}, 이어진 초 합, 말한 초 합, 근거 "슬라이드"|"문장"|None)

    ① 슬라이드 시간표(report.slides의 dur)와 슬라이드 글자가 있으면 장마다 항목을 이어 그 장 시간을 더한다(장 전환이 기준이라 덜 흔들림)
    ② 아니면 전사 문장마다 항목을 이어 문장 길이(끝 − 시작)를 더한다
    """
    docs = _item_docs(items, rows, context)
    project = project or {}
    deck = parse_slides_text(project.get("slides_text") or "", project.get("slide_titles"))
    slide_text = {slide["n"]: slide["text"] for slide in deck}
    by = script_by_slide(project.get("script_text") or "")
    timed = [s for s in (slides_report or []) if s.get("dur") and not s.get("skipped")]
    visits = []
    for s in timed:
        # 영상에서 쪽을 모르면 n은 구간 순번이다. 배점표 항목을 그 번호로 추정할 수 없다.
        page = s.get("page") if s.get("source") == "video" else s.get("n")
        if page in slide_text:
            visits.append((page, s["dur"]))
    if len(visits) >= 2:
        heads = {s["n"]: s.get("title") or " ".join(s["text"].splitlines()[:2]) for s in deck}
        ids = _link([slide_text[n] + " " + by.get(n, "") for n, _ in visits], items, docs,
                    [heads[n] for n, _ in visits])
        sec = {}
        for (_, duration), item_id in zip(visits, ids):
            if item_id:
                sec[item_id] = sec.get(item_id, 0.0) + duration
        return sec, sum(sec.values()), sum(s["dur"] for s in timed), "슬라이드"
    if not sents:
        return {}, 0.0, 0.0, None
    ids = _link([s["text"] for s in sents], items, docs)
    sec = {}
    for s, i in zip(sents, ids):
        if i:
            sec[i] = sec.get(i, 0.0) + max(0.0, s.get("end", s["start"]) - s["start"])
    spoken = sum(max(0.0, s.get("end", s["start"]) - s["start"]) for s in sents)
    return sec, sum(sec.values()), spoken, "문장"


def summarize(rows, tab, project, sents, slides_report, context=None):
    """평가 항목별 묶음 · 배점 가중 커버리지 · 알림.

    항목 칸 커버 = 그 항목 행들의 칸 점수 평균(충족 1·부분 0.5·누락 0, 자료 없는 칸은 뺌)
    배점 가중 커버리지(칸마다) = Σ 무게 × 커버 ÷ Σ 무게 (커버가 있는 항목만)
    알림 순서: ① 발표(발화)에서 빠진 항목 — 무게 큰 순 ② 일부만 말한 항목(커버 < 0.5) — ①②는 무게 큰 순으로 섞어 둠
      ③ 배점 대비 짧게·길게 말한 항목(슬라이드 시간표로 잰 때만)
    출력: (items, weighted, alerts, 무게 근거 이름, time {basis, linked_sec, spoken_sec, usable, note})
    """
    items = [i for i in tab.get("items", []) if i.get("leaf", True)]
    if not items:
        return _summarize_rows(rows)
    w, basis = _weights(tab)
    sec, linked, spoken, time_basis = item_time(items, rows, project, sents, slides_report, context)
    total_w = sum(w.values()) or 0.0
    time_ok = spoken > 0 and linked / spoken >= TIME_MIN_LINKED
    out_items, alerts = [], []
    for it in items:
        mine = [r for r in rows if r.get("eval_item") == it["id"]]
        cover = {}
        for key in COL_KEY.values():
            vals = [STATUS_SCORE[r["cells"][key]["status"]] for r in mine if r.get("cells", {}).get(key)]
            cover[key] = round(sum(vals) / len(vals), 2) if vals else None
        ps = (w.get(it["id"], 0.0) / total_w) if total_w else None
        ts = (sec.get(it["id"], 0.0) / linked) if linked else None
        flag = None
        # 시간 표시는 슬라이드 시간표로 잰 때만(아래 알림 설명). 문장 기준이면 time_sec·time_share만 어림으로 남김
        if time_ok and time_basis == "슬라이드" and ps and ts is not None and basis and not basis.startswith("같은"):
            flag = "배점에 비해 짧게" if ts < ps * TIME_SHORT else "배점에 비해 길게" if ts > ps * TIME_LONG else None
        out_items.append({"id": it["id"], "name": it["name"], "points_doc": it.get("points_doc"),
                          "points_pres": it.get("points_pres"), "weight": w.get(it["id"]), "rows": [r["id"] for r in mine],
                          "cover": cover, "time_sec": round(sec.get(it["id"], 0.0), 1),
                          "time_share": None if ts is None else round(ts, 3),
                          "points_share": None if ps is None else round(ps, 3), "time_flag": flag})
    pts = lambda i: i["points_pres"] if i["points_pres"] is not None else i["points_doc"]
    label = lambda i: f"'{i['name']}'" + (f"({pts(i):g}점)" if pts(i) is not None and not basis.startswith("같은") else "")
    for i in sorted(out_items, key=lambda i: -(i["weight"] or 0)):
        sp = i["cover"].get("speech")
        if sp is None:
            continue
        if sp == 0:
            where = [k for k, nm in (("proposal", "제안서"), ("slides", "슬라이드"), ("script", "스크립트")) if (i["cover"].get(k) or 0) > 0]
            alerts.append({"type": "발표에서 빠짐", "item": i["id"], "weight": i["weight"],
                           "text": f"{label(i)} 항목을 발표에서 말하지 않음" + (
                               f" — {'·'.join({'proposal': '제안서', 'slides': '슬라이드', 'script': '스크립트'}[k] for k in where)}에는 있음"
                               if where else " — 제안서·슬라이드·스크립트에도 없음")})
        elif sp < 0.5:
            alerts.append({"type": "일부만 말함", "item": i["id"], "weight": i["weight"],
                           "text": f"{label(i)} 항목 요구사항 {len(i['rows'])}개 중 일부만 말함 (커버 {sp:.0%})"})
    # 시간 알림은 슬라이드 시간표로 잰 때만: 문장 낱말로 이은 시간은 "사업 목표"처럼 두 항목에 걸친 문장이 한쪽으로 몰려
    # 한빛시 대본에서 기대 효과 6초·사업 이해도 0초 같은 엉뚱한 값이 나왔다 → 문장 기준이면 items에만 남기고 알림은 안 냄
    for i in sorted(out_items, key=lambda i: -(i["weight"] or 0)):
        if i["time_flag"]:
            alerts.append({"type": i["time_flag"], "item": i["id"], "weight": i["weight"],
                           "text": f"{label(i)} — 배점의 {i['points_share']:.0%}인데 발표 시간의 {i['time_share']:.0%}"
                                   f"({i['time_sec']:.0f}초)"})
    weighted = {}
    for key in COL_KEY.values():
        pairs = [(i["weight"] or 0.0, i["cover"][key]) for i in out_items if i["cover"].get(key) is not None]
        tw = sum(p for p, _ in pairs)
        weighted[key] = round(sum(p * c for p, c in pairs) / tw, 3) if tw else None
    note = None
    if spoken and not time_ok:
        note = f"발표 시간 중 평가 항목과 이어진 부분이 {linked / spoken:.0%}뿐이라 시간 비율은 참고만"
    elif time_basis == "문장":
        note = "슬라이드 시간표가 없어 전사 문장을 낱말로 평가 항목에 이은 어림 — 시간 알림은 내지 않음"
    time = {"basis": time_basis, "linked_sec": round(linked, 1), "spoken_sec": round(spoken, 1),
            "usable": time_ok and time_basis == "슬라이드", "note": note}
    return out_items, weighted, alerts, basis, time


def _summarize_rows(rows):
    """배점표가 없을 때(평가 항목을 못 찾음): 요구사항 행마다 같은 무게로 칸별 커버리지, 발표에서 빠진 요구사항을 알림. 시간 비율은 안 냄."""
    weighted = {}
    for key in COL_KEY.values():
        vals = [STATUS_SCORE[r["cells"][key]["status"]] for r in rows if r.get("cells", {}).get(key)]
        weighted[key] = round(sum(vals) / len(vals), 3) if vals else None
    alerts = [{"type": "발표에서 빠짐", "item": r["id"], "weight": 1.0,
               "text": f"요구사항 {r['req_id'] or r['id']}({r['text'][:30]})를 발표에서 말하지 않음"}
              for r in rows if (r.get("cells", {}).get("speech") or {}).get("status") == "누락"]
    return [], weighted, alerts, "같은 무게(배점표 없음, 요구사항마다)", {"basis": None, "linked_sec": 0.0, "spoken_sec": 0.0,
                                                                  "usable": False, "note": "배점표가 없어 시간 비율을 내지 않음"}


# ── S7 메시지 중요도 (코드 점수) ─────────────────────────────────────────────
# 무게 [설계값]: 핵심메시지 S7 "순위 = (배점 항목과의 유사도 × 발표 배점) + 장 제목·요약 장 등장 + 스크립트 반복 + 첫 1~2분·마무리 등장
# + S5 나온 횟수". 배점 몫을 가장 크게(3) 둔 이유: 배점이 실제 점수 단위다(결정기록 33). 나머지는 실무 권고(시작에 밝히고 마무리에서
# 반복)라 1씩. 반복은 두 번째부터 0.5씩 최대 1. 제안 경험자가 매긴 순위와의 순위 상관(성공 기준)으로 다시 맞춘다
W_POINTS, W_TITLE, W_SUMMARY, W_REPEAT, W_OPEN, W_CLOSE, W_VOTES = 3.0, 1.0, 1.0, 0.5, 1.0, 1.0, 1.0
OPEN_SEC = 120   # 첫 2분 [설계값: S7 "첫 1~2분"의 위쪽]
CLOSE_SEC = 120  # 마지막 2분 [설계값]
MATCH_MIN = 0.5  # 메시지 조각 절반 이상이 그 글에 있으면 "나옴" [설계값, registry.EVIDENCE_MIN과 같음]
SUMMARY_WORDS = re.compile(r"요약|핵심|정리|마무리|결론|맺음|summary", re.I)


def message_importance(project, items, weights, sents, duration, messages=None, docs=None):
    """꼭 전달할 메시지마다 코드 점수와 순위 (LLM에게 순위를 맡기지 않음 — LLM 순위는 흔들린다).

    점수 = W_POINTS × (메시지와 가장 가까운 평가 항목의 낱말 비율 × 그 항목 무게 ÷ 가장 큰 무게)
         + W_TITLE(장 제목에 나옴) + W_SUMMARY(요약·마무리 장이나 첫·끝 장에 나옴)
         + W_REPEAT × min(스크립트에 나온 횟수 − 1, 2) + W_OPEN(발표 첫 2분에 말함) + W_CLOSE(마지막 2분에 말함)
         + W_VOTES × (S5 다회 추출에서 나온 횟수 ÷ 돌린 횟수, 메시지에 count·runs가 있을 때)
    출력: [{id, text, score, rank, item(가장 가까운 평가 항목 id), parts{points, title, summary, repeat, opening, closing, votes}}] 점수 큰 순
    "말함" 판정: 메시지 판정(llm.judge_messages)이 있으면 그 시각, 없으면 그 구간 전사 문장과의 낱말 비율 ≥ MATCH_MIN
    """
    msgs = [m for m in (project or {}).get("messages", []) if (m.get("text") or "").strip()]
    if not msgs:
        return []
    slides = parse_slides_text((project or {}).get("slides_text") or "", (project or {}).get("slide_titles"))
    titles = slide_titles(slides) if slides else []
    # 요약 장: 제목에 요약·핵심·정리·마무리가 있는 장 + 첫 장·끝 장(표지·마무리에 메시지를 적는 관행 — PMR "첫 장에 메시지")
    ends = [s for k, s in enumerate(slides) if k in (0, len(slides) - 1) or SUMMARY_WORDS.search(titles[k] or "")]
    script_sents = [x for b in script_by_slide((project or {}).get("script_text") or "").values()
                    for x in re.split(r"(?<=[.!?다요])\s+", b) if x.strip()]
    docs = docs or [f"{i['name']} {i.get('desc', '')}" for i in items]  # build는 요구사항·RFP 본문을 더한 글(_item_docs)을 넘긴다
    maxw = max((weights.get(i["id"]) or 0 for i in items), default=0) or 1.0
    judged = {c["id"]: c for c in (messages or {}).get("checks", [])}
    dur = duration or (sents[-1].get("end", sents[-1]["start"]) if sents else 0)
    out = []
    for k, m in enumerate(msgs, 1):
        mid, text = m.get("id") or f"M{k}", m["text"].strip()
        best, item = 0.0, None
        for i, d in zip(items, docs):
            ov = search.overlap(text, d)
            if ov > best:
                best, item = ov, i["id"]
        pts = W_POINTS * best * ((weights.get(item) or 0) / maxw) if item else 0.0
        title = W_TITLE if any(search.overlap(t, text) >= MATCH_MIN or search.overlap(text, t) >= MATCH_MIN
                               for t in titles if t) else 0.0
        summary = W_SUMMARY if any(search.overlap(text, s["text"]) >= MATCH_MIN for s in ends) else 0.0
        reps = sum(1 for x in script_sents if search.overlap(text, x) >= MATCH_MIN)
        repeat = W_REPEAT * min(max(reps - 1, 0), 2)
        c = judged.get(mid)
        said = [c["t"]] if c and c.get("pass") and c.get("t") is not None else \
            [s["start"] for s in sents or [] if search.overlap(text, s["text"]) >= MATCH_MIN]
        opening = W_OPEN if any(t <= OPEN_SEC for t in said) else 0.0
        closing = W_CLOSE if dur and any(t >= dur - CLOSE_SEC for t in said) and dur > OPEN_SEC + CLOSE_SEC else 0.0
        votes = W_VOTES * (m["count"] / m["runs"]) if m.get("count") and m.get("runs") else 0.0
        parts = {"points": round(pts, 2), "title": title, "summary": summary, "repeat": repeat, "opening": opening,
                 "closing": closing, "votes": round(votes, 2)}
        out.append({"id": mid, "text": text, "score": round(sum(parts.values()), 2), "item": item,
                    "item_overlap": round(best, 2), "parts": parts})
    out.sort(key=lambda x: (-x["score"], x["id"]))
    for r, x in enumerate(out, 1):
        x["rank"] = r
    return out


# ── 배점 지도 (리허설 전·후 같은 모양, 구현기록 196) ─────────────────────────────────
# 왜 (개선계획 2-1·2-2·9-2): 프론트가 "배점 지도" 표 하나를 리허설 전(자료만 — POST /api/projects/{pid}/coverage)과
#   리허설 후(리포트 coverage.map) 두 곳에 그린다. 두 곳이 같은 모양이어야 화면 코드가 하나로 끝나므로 모양을 한 함수(coverage_map)가 만든다.
#   기존 coverage.items[]는 칸 이름·뜻(cover 비율·points_doc/pres·time_sec)이 이미 형식 문서에 있어 바꾸지 않고, 지도는 별도 키 map에 둔다.
# 무엇: 평가 항목(배점표의 아래 항목) 한 행 = 배점·배점 비율 + 칸 4개(제안서·슬라이드·스크립트·발화) 충족·부분·누락 + 근거 위치(ref)
#   + 예상 발표 시간(스크립트 글자 ÷ 5) + 발화 시간 + 시간 비율·짧게/길게 + 화면에 그대로 써도 되는 한 문장(text)
#   + 대표 지표 evidence_points("근거 있게 다룬 배점", 개선계획 2-3)

# 항목 칸 상태 [설계값]: 그 항목에 이어진 행(요구사항)들의 칸 점수 평균(충족 1·부분 0.5·누락 0)이 0.75 이상이면 충족, 0보다 크면 부분, 0이면 누락.
#   1.0(모두 충족)만 충족으로 두면 요구사항 4개 중 하나가 "부분"이어도 항목 전체가 부분이 되어 표가 ◐로 덮인다.
#   0.75 = 요구사항 4개 중 3개 충족 + 1개 누락까지 충족. 한빛시·디새 정답 표와 칸 일치율을 잰 뒤 다시 맞출 값
MAP_FULL = 0.75
# 예상 발표 시간 = 공백 뺀 글자 수 ÷ 5, 올림 [결정기록 42]: 백엔드 ScriptAssembler.estimateSec(CHARS_PER_SEC = 5)와 같은 식이라
#   스크립트 화면의 예상 시간과 배점 지도의 예상 시간이 같은 단위로 보인다
CHARS_PER_SEC = 5
MAP_COLS = (("proposal", "제안서"), ("slides", "슬라이드"), ("script", "스크립트"), ("speech", "리허설 발화"))


def _nchars(text):
    """공백(띄어쓰기·줄바꿈)을 뺀 글자 수 — 백엔드 compact(text).length()와 같음."""
    return len(re.sub(r"\s", "", text or ""))


def script_items(items, rows, project, context=None):
    """평가 항목마다 이어진 스크립트 글자 수(공백 뺌). 출력: ({id: 글자}, 이어진 글자 합, 스크립트 전체 글자)

    방법(item_time과 같은 잇기 규칙 — 발표 시간과 예상 시간이 같은 기준으로 나뉘게):
      ① 스크립트에 [슬라이드 N] 줄이 있으면 장마다 "슬라이드 글자 + 그 장 대사"를 한 덩어리로 평가 항목에 잇는다(장 제목에 항목 이름이
         있으면 그 항목 먼저 — _link). 장 단위가 문장 단위보다 덜 흔들린다(한빛시 대본에서 문장 잇기가 두 항목에 걸친 문장을 한쪽으로 몰았음)
      ② [슬라이드 N] 앞의 줄(0번)이나 장 표시가 없는 스크립트는 문장마다 잇는다
    """
    by = script_by_slide((project or {}).get("script_text") or "")
    total = sum(_nchars(b) for b in by.values())
    if not items or not total:
        return {}, 0, total
    docs = _item_docs(items, rows, context)
    slides = parse_slides_text((project or {}).get("slides_text") or "")
    slide_text = {s["n"]: s["text"] for s in slides}
    heads = {s["n"]: " ".join(s["text"].splitlines()[:2]) for s in slides}  # 첫 두 줄("05 기대 효과" / 부제) — item_time과 같음
    chars = {}
    numbered = sorted(n for n in by if n)
    if numbered:
        ids = _link([slide_text.get(n, "") + " " + by[n] for n in numbered], items, docs, [heads.get(n, "") for n in numbered])
        for n, i in zip(numbered, ids):
            if i:
                chars[i] = chars.get(i, 0) + _nchars(by[n])
    loose = [x.strip() for x in re.split(r"(?<=[.!?다요])\s+", by.get(0, "")) if x.strip()]
    for sent, i in zip(loose, _link(loose, items, docs)):
        if i:
            chars[i] = chars.get(i, 0) + _nchars(sent)
    return chars, sum(chars.values()), total


def _map_cell(mine, key):
    """항목 칸 하나: 이어진 행들의 칸을 모아 {status, cover, ref}. 그 자료가 없으면(칸이 모두 None) None.

    ref = 가장 잘 맞은 행의 근거 위치 {row, req_id, quote, line·page(제안서), slide(슬라이드·스크립트), t(발화 초)}. 누락이면 None
    """
    got = [(r, r["cells"][key]) for r in mine if (r.get("cells") or {}).get(key)]
    if not got:
        return None
    cover = sum(STATUS_SCORE[c["status"]] for _, c in got) / len(got)
    status = "충족" if cover >= MAP_FULL else "부분" if cover > 0 else "누락"
    if status == "누락" and any(c["status"] == "확인 필요" for _, c in got):
        status = "확인 필요"  # 근거 후보는 있는데 부정·조건 때문에 판정을 보류함 — 없음과 구분(구현기록 217)
    ref = None
    hits = [(r, c) for r, c in got if c["status"] != "누락"]
    if hits:
        r, c = max(hits, key=lambda rc: STATUS_SCORE[rc[1]["status"]])  # 같은 점수면 앞 행(요구사항 순서)
        ref = {"row": r["id"], "req_id": r.get("req_id"), "quote": c.get("quote") or ""}
        ref.update({k: c[k] for k in ("line", "page", "slide", "t") if c.get(k) is not None})
    return {"status": status, "cover": round(cover, 2), "ref": ref}


def _map_text(name, points, cells, flag, ps, ts, pre):
    """화면에 그대로 써도 되는 한 문장. 예: "개인정보 보호(20점) — 슬라이드·스크립트에 없음",
    "사업 이해도(15점) — 배점의 19%인데 예상 발표 시간의 40%". 없는 칸 → 시간 → 일부만 → 모두 있음 순으로 고른다."""
    label = name + (f"({points:g}점)" if points is not None else "")
    nm = dict(MAP_COLS)
    missing = [nm[k] for k, _ in MAP_COLS if cells.get(k) and cells[k]["status"] == "누락"]
    partial = [nm[k] for k, _ in MAP_COLS if cells.get(k) and cells[k]["status"] == "부분"]
    unsure = [nm[k] for k, _ in MAP_COLS if cells.get(k) and cells[k]["status"] == "확인 필요"]
    parts = []
    if missing:
        parts.append(f"{'·'.join(missing)}에 없음")
    if flag:
        parts.append(f"배점의 {ps:.0%}인데 {'예상 ' if pre else ''}발표 시간의 {ts:.0%}")
    if unsure:
        parts.append(f"{'·'.join(unsure)}는 부정·조건 문장이라 확인 필요")
    if not parts and partial:
        parts.append(f"{'·'.join(partial)}에 일부만 있음")
    if not parts:
        parts.append("올린 자료에 모두 있음" if any(cells.values()) else "비교할 자료 없음")
    return f"{label} — {', '.join(parts)}"


def evidence_points(items, trust):
    """대표 지표 "근거 있게 다룬 배점"(개선계획 2-3): Σ(발화 칸 충족 항목 배점 + 부분은 ½) ÷ Σ(배점). 발화 칸이 없으면(리허설 전) None.

    basis "정성": 배점표를 믿고(trust) 항목 유형(kind)을 읽었을 때 — 정성 항목만, 배점으로 가중(발표가 움직일 수 있는 점수는 정성 항목뿐, 결정기록 33)
    basis "가중 없음": 유형이 없거나 배점표를 못 믿을 때 — 모든 항목을 1개씩 센다(fail-closed: 틀린 배점으로 확신 있는 %를 내지 않음, 개선계획 2-3)
    출력: {covered 충족 배점(또는 항목 수), partial 부분 배점(½ 하기 전), total, pct(0~100, 소수 1자리), basis}
    """
    said = [i for i in items if i["cells"].get("speech")]
    if not said:
        return None
    pool, basis = None, "가중 없음"
    if trust and any(i.get("kind") for i in items):
        q = [i for i in said if i.get("kind") == "정성" and i.get("points")]
        if q:
            pool, basis = [(i, i["points"]) for i in q], "정성"
    if pool is None:
        pool = [(i, 1) for i in said]
    st = lambda i: i["cells"]["speech"]["status"]  # noqa: E731
    covered = sum(w for i, w in pool if st(i) == "충족")
    partial = sum(w for i, w in pool if st(i) == "부분")
    total = sum(w for _, w in pool)
    pct = round(100 * (covered + partial / 2) / total, 1) if total else None
    # 화면용 문장 display (12/2 지원 님 피드백, 구현기록 196 보탬): 무게 기준에 따라 숫자를 다르게 읽어야 한다.
    # - "정성": 배점으로 가중 → "정성 배점 40점 중 28점어치"처럼 점수로 말할 수 있음
    # - "가중 없음": 항목을 1개씩 셈 → %만 쓰면 배점처럼 오해되므로 "4개 중 충족 2·부분 2"를 주 문장으로(녹화01 75% 사례)
    if basis == "정성":
        got = covered + partial / 2
        display = f"정성 배점 {total:g}점 중 {got:g}점어치를 근거 있게 다룸 ({pct:g}%)"
    else:
        display = f"{int(total)}개 중 충족 {int(covered)}·부분 {int(partial)} (항목 기준·가중 없음)"
    return {"covered": round(covered, 2), "partial": round(partial, 2), "total": round(total, 2),
            "pct": pct, "basis": basis, "display": display}


def coverage_map(tab, rows, project, sum_items, time, wbasis, context=None, has_speech=False):
    """배점 지도 — API 응답(리허설 전)과 리포트 coverage.map(리허설 후)이 같은 모양.

    입력: tab 배점표, rows 추적 표 행(cells 붙은 것), project 발표 건, sum_items summarize의 items, time summarize의 time,
          wbasis 무게 근거 이름, has_speech 발화(전사 문장)가 있나
    출력: {trust, basis, time_basis, items[{id, name, kind, points, points_share, cells{proposal, slides, script, speech},
           expected_sec, spoken_sec, time_share, time_flag, text}], evidence_points, warnings}
    fail-closed: 배점표를 못 믿으면(trust False) points·points_share·시간 플래그를 None으로 — 배점 % 대신 "가중 없음"(구현기록 196)
    시간: 리허설 전은 스크립트 예상 시간끼리 비율, 리허설 후는 발화 시간(summarize, 슬라이드 시간표가 있을 때만 플래그)
    """
    leaf = [i for i in tab.get("items", []) if i.get("leaf", True)]
    trust = bool(tab.get("trust")) and bool(leaf)
    w, _ = _weights(tab)
    total_w = sum(w.values()) or 0.0
    by_sum = {i["id"]: i for i in sum_items or []}
    chars, linked_c, total_c = script_items(leaf, rows, project, context)
    # 예상 시간 비율을 믿는 조건은 발화 시간과 같게(TIME_MIN_LINKED): 스크립트 대부분이 인사·일반 설명이면 비율이 흔들린다
    pre_time_ok = bool(total_c) and linked_c / total_c >= TIME_MIN_LINKED
    out = []
    for it in leaf:
        mine = [r for r in rows if r.get("eval_item") == it["id"]]
        cells = {k: _map_cell(mine, k) for k, _ in MAP_COLS}
        pts = w.get(it["id"]) if trust else None
        ps = round(pts / total_w, 3) if trust and total_w and pts is not None else None
        exp = math.ceil(chars.get(it["id"], 0) / CHARS_PER_SEC) if total_c else None
        s = by_sum.get(it["id"]) or {}
        if has_speech:
            spoken = s.get("time_sec") if time and time.get("basis") else None
            ts = s.get("time_share")
            flag = s.get("time_flag") if trust else None  # summarize가 슬라이드 시간표로 잰 때만 낸 플래그를 그대로
        else:
            spoken = None
            ts = round(chars.get(it["id"], 0) / linked_c, 3) if linked_c else None
            flag = None
            if trust and pre_time_ok and ps and ts is not None:
                flag = "배점에 비해 짧게" if ts < ps * TIME_SHORT else "배점에 비해 길게" if ts > ps * TIME_LONG else None
        out.append({"id": it["id"], "name": it["name"], "kind": it.get("kind"), "points": pts, "points_share": ps,
                    "cells": cells, "expected_sec": exp, "spoken_sec": spoken, "time_share": ts, "time_flag": flag,
                    "text": _map_text(it["name"], pts, cells, flag, ps, ts, not has_speech)})
    warnings = list(tab.get("warnings") or [])
    if not leaf:
        warnings.append("RFP에서 평가 항목 배점표를 찾지 못해 배점 지도를 만들지 못함 — 배점표(score_items)를 넣어 주세요")
    elif not trust:
        warnings.append("배점표를 확실히 읽지 못해 배점·배점 비율 대신 가중 없음으로 표시 — 배점표(score_items)를 넣으면 배점으로 계산")
    if has_speech:
        time_basis = {"슬라이드": "발화(슬라이드 시간표)", "문장": "발화(문장 어림)"}.get((time or {}).get("basis"))
        if time and time.get("note"):
            warnings.append(time["note"])
    else:
        time_basis = "스크립트 예상" if total_c else None
        if total_c and not pre_time_ok:
            warnings.append(f"스크립트 중 평가 항목과 이어진 부분이 {linked_c / total_c:.0%}뿐이라 예상 시간 비율은 참고만")
    return {"trust": trust, "basis": wbasis if leaf else None, "time_basis": time_basis, "items": out,
            "evidence_points": evidence_points(out, trust), "warnings": warnings}


def _core(project, sents, words, slides_report, use_llm, warn, basis):
    """build·build_map이 같이 쓰는 앞부분: 배점표 → 추적 표 행 → 칸 판정(matrix) → 항목 묶음(summarize)."""
    basis = basis or strategy.rfp_basis(project.get("rfp_text") or "", project.get("strategy"), project.get("score_items"))
    tab = basis["score_table"]
    leaf = [i for i in tab.get("items", []) if i.get("leaf", True)]
    ctx = item_context(leaf, project.get("rfp_text") or "")
    rows = _rows(basis, ctx)
    cols = _columns(project, sents)
    w, _ = _weights(tab)
    rows, method = matrix(rows, cols, use_llm=use_llm, warn=warn, sents=sents, words=words, weights=w)
    items, weighted, alerts, wbasis, time = summarize(rows, tab, project, sents, slides_report, ctx)
    return {"basis": basis, "tab": tab, "leaf": leaf, "ctx": ctx, "rows": rows, "cols": cols, "w": w, "method": method,
            "items": items, "weighted": weighted, "alerts": alerts, "wbasis": wbasis, "time": time}


def build_map(project, warn=None):
    """리허설 전 배점 지도(POST /api/projects/{pid}/coverage, 구현기록 196): 영상·발화 없이 자료(RFP·제안서·슬라이드·스크립트)만.

    LLM 안 씀(use_llm False → 칸 판정은 낱말 겹침) — 자료를 올린 직후 1초 안에 보이려고(개선계획 9-2). 저장 안 함(매번 계산).
    메시지 중요도·요건 경계·산술은 지도에 안 쓰므로 돌리지 않는다. RFP·배점표가 없으면 None
    """
    project = project or {}
    if not ((project.get("rfp_text") or "").strip() or (project.get("score_items") or "").strip()):
        return None
    c = _core(project, None, None, None, False, warn if warn is not None else [], None)
    return coverage_map(c["tab"], c["rows"], project, c["items"], c["time"], c["wbasis"], c["ctx"], has_speech=False)


# ── 묶기 ──────────────────────────────────────────────────────────────
def build(project, sents=None, words=None, messages=None, slides_report=None, duration=None, use_llm=True, warn=None,
          basis=None):
    """report.coverage를 만든다. RFP(또는 사람이 넣은 배점표)가 없으면 None.

    입력: project 발표 건, sents 전사 문장, words 단어(확신값), messages 메시지 판정, slides_report 리포트의 슬라이드 시간표,
          duration 발표 길이(초), use_llm False면 추적 표를 낱말 겹침으로, warn 경고 목록, basis strategy.rfp_basis 결과(없으면 만듦)
    LLM 호출: 추적 표 행마다 한 번(temperature 0, 시드 llm.SEED), 최대 MAX_LLM_ROWS(40)행. 한빛시 가상 RFP면 행 9개 + 항목 행 2개 = 11번
    """
    project = project or {}
    if not ((project.get("rfp_text") or "").strip() or (project.get("score_items") or "").strip()):
        return None
    warn = warn if warn is not None else []
    c = _core(project, sents, words, slides_report, use_llm, warn, basis)
    basis, tab, leaf, ctx, rows, cols, w, method = (c[k] for k in ("basis", "tab", "leaf", "ctx", "rows", "cols", "w", "method"))
    items, weighted, alerts, wbasis, time = (c[k] for k in ("items", "weighted", "alerts", "wbasis", "time"))
    # 배점 지도(리허설 후): 리허설 전 API와 같은 모양 + 발화 칸·발화 시간·대표 지표 (구현기록 196). query를 지우기 전에 만든다
    cmap = coverage_map(tab, rows, project, items, time, wbasis, ctx, has_speech=bool(sents))
    msgs = message_importance(project, leaf, w, sents, duration, messages, _item_docs(leaf, rows, ctx) if leaf else None)
    # 요건 경계·산술은 슬라이드를 줄마다 본다: 장 하나를 통째로 보면 표의 "현재 1,200통 / 목표 약 830통 / 744통의 절반, 370통 감소"
    # 칸이 한 줄로 이어져 "830 − 744 = 370"처럼 엉뚱한 산술이 생겼다(한빛시 슬라이드 6으로 확인)
    slide_lines = [{"text": ln.strip(), "source": "슬라이드", "slide": sl["n"]}
                   for sl in parse_slides_text(project.get("slides_text") or "") for ln in sl["text"].splitlines() if ln.strip()]
    claims = ([{"text": s["text"], "source": "제안서", "line": s.get("line")} for s in cols["제안서"]] + slide_lines
              + [{"text": s["text"], "source": "스크립트", "slide": s.get("slide")} for s in cols["스크립트"]]
              + [{"text": s["text"], "source": "발화", "t": s["t"]} for s in cols["발화"]])
    bounds = boundary_checks(project.get("rfp_text") or "", claims)
    arith = arithmetic_checks(claims)
    for r in rows:
        r.pop("query", None)  # 검색용 글(보충 낱말 포함)은 리포트에 남기지 않는다
    return {"version": 1,
            "score_table": {k: tab.get(k) for k in ("items", "columns", "total_doc", "total_pres", "declared", "sum_doc",
                                                     "sum_pres", "sum_ok", "trust", "source", "warnings")},
            "req_source": basis.get("req_source"), "weights": wbasis,
            "rows": rows, "items": items, "weighted": weighted, "alerts": alerts, "time": time,
            "messages": msgs, "boundaries": bounds, "arithmetic": arith,
            "method": method, "model": llm.LLM_MODEL if method and "llm" in method else None,
            "map": cmap}
