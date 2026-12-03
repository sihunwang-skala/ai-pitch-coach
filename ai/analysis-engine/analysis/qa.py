"""평가위원 구성과 질문 근거 확인 — 질문 재료(qa_materials)와 분석(pipeline)이 쓰는 부분만 남긴 모듈.

원래는 엔진 안의 질의응답 연습 시제품(질문 만들기·대답 평가·꼬리 질문·서면 답변서, 결정기록 8·13·15)이었다.
질의응답은 ai/qa-lab(시훈 님)이 맡아 그 부분과 /api/qa 주소는 12/2에 지웠다(엔진 개발 화면 정리).
남은 것: load_personas·panel(평가위원 구성, personas.json), _docs·_strategy_text(근거 문서 묶음), verify_basis(인용 근거 확인),
SOURCES·LABEL(근거 문서 순서·이름표)
"""
import json
import re
from pathlib import Path

from . import llm

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ["RFP", "제안서", "회사 정보", "발표 자료", "전략", "발표"]  # 질문 근거로 댈 수 있는 문서. verify_basis가 이 순서로 찾는다
def load_personas():
    """personas.json(평가위원 유형, 입찰 방식별 구성, 도메인별 추가 위원)을 읽는다."""
    return json.loads((ROOT / "personas.json").read_text())


def panel(bid_type, domain=None):
    """입찰 방식으로 평가위원을 정하고, 도메인을 고르면 도메인 전문가 관점을 바꾸고 도메인별 평가위원을 더한다.

    입력: 입찰 방식(personas.json의 bid_types 키, 모르면 "모름"), 도메인(선택)
    출력: (평가위원 목록 [{id, name, perspective, style, …}], 입찰 방식 정보)
    순서: 입찰 방식의 위원 → 늘 들어가는 위원(always) → 도메인 추가 위원. 중복은 뺀다.
    """
    p = load_personas()
    bt = p["bid_types"].get(bid_type) or p["bid_types"]["모름"]
    dm = p.get("domains", {}).get(domain or "")
    ids = list(dict.fromkeys(bt["personas"] + [k for k, v in p["personas"].items() if v.get("always")]
                             + (dm["extra"] if dm else [])))
    people = []
    for i in ids:
        x = {"id": i, **p["personas"][i]}
        if i == "domain" and dm:
            x.update(name=f"{dm['label']} 도메인 전문가", perspective=f"도메인({dm['label']})", style=dm["style"])
        people.append(x)
    return people, bt


def _docs(project):
    """발표 건에서 근거 문서 네 가지를 꺼낸다: {"RFP", "제안서", "회사 정보", "발표 자료"(슬라이드 글자 + 스크립트): 글}"""
    deck = "\n\n".join(x for x in (project.get("slides_text", ""), project.get("script_text", "")) if x.strip())
    return {"RFP": project.get("rfp_text", ""), "제안서": project.get("proposal_text", ""),
            "회사 정보": project.get("company_text", ""), "발표 자료": deck}


def _strategy_text(st):
    """발표 전략을 질문 만들기용 글로: [요구사항] / [위험한 곳] / [꼭 전달할 메시지] 목록. 전략이 없으면 빈 글."""
    if not st:
        return ""
    # 번호 이름표를 붙이지 않는다: LLM이 "요구사항 4:"까지 인용에 넣었고, 배점 순 번호가 RFP 번호와 달라 헷갈렸다 (구현기록 21)
    lines = ["[요구사항]"] + [f"- {r['text']}" for r in st.get("requirements", [])]
    lines += ["[위험한 곳]"] + [f"- {r['text']} ({r.get('why', '')})" for r in st.get("risks", [])]
    lines += ["[꼭 전달할 메시지]"] + [f"- {m['text']}" for m in st.get("messages", [])]
    return "\n".join(lines)


# 인용 앞에 LLM이 붙이곤 하는 이름표("요구사항 4:", "위험:", "재료1." 등). 떼고 원문과 대조한다 (구현기록 21)
LABEL = re.compile(r"^\s*(?:요구사항\s*\d*|위험(?:한 곳)?|메시지\s*M?\d*|재료\s*\d*)\s*[:：.)]\s*")


def verify_basis(quote, claimed, texts):
    """인용 앞의 이름표를 떼고, 말한 출처부터 모든 문서에서 찾는다. 찾은 곳을 실제 출처로 돌려준다.

    입력: 인용, LLM이 말한 출처, {출처: 글} / 출력: (실제 출처, 이름표 뗀 인용, 찾았나)
    왜: 이름표까지 인용하거나 출처를 잘못 적어 질문 근거가 모두 "확인 안 됨"으로 나온 적이 있다 (구현기록 21).
    norm 뒤 6글자 이상이어야 인정한다.
    """
    q = LABEL.sub("", quote or "")
    for src in [claimed] + [x for x in SOURCES if x != claimed]:
        if llm.in_text(q, texts.get(src, ""), 6):
            return src, q, True
    return claimed, q, False
