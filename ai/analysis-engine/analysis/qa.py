"""질의응답 실시간 연습 (검토 N3, N5).

멘토(11/4): "질의응답은 꼭 실시간이어야 한다. 압박 질문에 어떻게 대답하느냐는 되돌릴 수 없다."
ProGenie는 예상 질문과 답변 초안까지 만든다. 우리는 그 질문을 실제로 말로 주고받고, 대답을 평가하고, 빈틈을 꼬리 질문으로 찌른다.

흐름: 평가위원 구성(입찰 방식) → 질문 목록 (RFP·제안서·전략의 위험한 곳·지난 리허설에서 빠뜨린 메시지) →
      질문을 음성으로 읽음(브라우저) → 발표자가 말로 답함 → 받아쓰기 → 평가 → 약하면 꼬리 질문 (질문당 최대 2번)

평가 네 항목 (사내05 과제 설명서의 정확성·논리성·설득력·대응 태도)
- 정확성·논리성·설득력: LLM이 1~5점과 이유. 정확성은 문서(RFP·제안서·회사 정보)의 구절을 근거로 내게 하고 코드가 확인한다.
- 대응 태도: LLM이 아니라 잰 값으로 낸다 (답을 시작하기까지 걸린 시간, 군말, 긴 멈춤). 사내05 진행 가이드를 따랐다 (결정기록 8).

범위 (11/6, 결정기록 13): 꼬리 질문(질의응답)은 다른 팀원 담당이다. 이 파일은 그 전에 만든 시제품이고,
엔진이 넘기는 질문 재료(빠뜨린 메시지, 문서와 다르게 말한 숫자, 전략의 위험한 곳)를 쓰는 방법의 예로 남겨 둔다.

브리핑 업무 지도와의 대응 (결정기록 15): "4-7 제안 발표 준비"의 "4-7-3 예상 질문 작성"에서 한 걸음 더 나가
"4-7-6 제안발표·Demo 수행"의 질의응답을 대비한다. 연습한 질문과 답은 written_answers로 묶어
"4-8 평가 대응"의 "4-8-1 질의 응답(서면 등)" 답변서 초안으로 이어 쓴다.
RFP는 꼬리 질문에서 필수다("RFP엔 A인데 왜 A'?" 질문의 근거). 없으면 막지 않고 경고한 뒤 발표 자료·스크립트로만 묻는다.

함수 순서: panel(평가위원) → make_questions(질문) → [발표자 대답] → evaluate(대답 평가 + 꼬리 질문) → summarize(결과)
          → written_answers(서면 답변서 초안)
"""
import json
import re
from pathlib import Path

from . import audio as A
from . import llm
from .crosscheck import SURE_STATUSES
from .retrieve import pick

ROOT = Path(__file__).resolve().parent.parent
STANCES = ["우호", "중립", "공격"]  # 질문 성향. 공격적 질문을 절반 가까이 넣게 한다(Q_SYSTEM)
SOURCES = ["RFP", "제안서", "회사 정보", "발표 자료", "전략", "발표"]  # 질문 근거로 댈 수 있는 문서. verify_basis가 이 순서로 찾는다
MAX_DEPTH = 2  # 질문 하나에 꼬리 질문 최대 2번 (근거 기록 없음, 설계값)
NO_RFP_WARN = ("RFP가 없어 'RFP에는 A인데 왜 A'를 제안했나' 같은 RFP 기반 질문은 빠집니다. "
               "꼬리 질문 연습에는 RFP를 넣으세요 (결정기록 15)")
PER_PERSONA_REQS = 3  # 평가위원마다 붙이는 요구사항 수 (프롬프트 길이 때문에, 설계값)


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


def persona_reqs(people, st, k=PER_PERSONA_REQS):
    """평가위원마다 주로 따질 요구사항을 고른다 ("4-2 RFP 분석"의 종류 → personas.json req_kinds).

    입력: 평가위원 목록, 발표 전략(requirements에 kind가 있어야 함), 위원당 개수
    출력: {평가위원 id: [요구사항 문장, ...]} — 배점 큰 순(전략이 이미 배점 순으로 번호를 매김). 맞는 종류가 없으면 빈 목록
    """
    reqs = (st or {}).get("requirements", [])
    return {p["id"]: [r["text"] for r in reqs if r.get("kind") in p.get("req_kinds", [])][:k] for p in people}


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


Q_SCHEMA = {"type": "object", "properties": {"questions": {"type": "array", "items": {"type": "object", "properties": {
    "persona": {"type": "string"}, "stance": {"type": "string", "enum": STANCES}, "q": {"type": "string"},
    "basis_source": {"type": "string", "enum": SOURCES}, "basis_quote": {"type": "string"}},
    "required": ["persona", "stance", "q", "basis_source", "basis_quote"]}}}, "required": ["questions"]}
Q_SYSTEM = """너는 사업 제안 발표의 평가위원단이다. 평가위원 목록(위원마다 주로 따질 요구사항이 붙어 있을 수 있음), RFP, 제안서 요약, 우리 회사 정보, 발표 자료, 발표 전략(위험한 곳 포함), 질문 재료를 받는다.
실제 평가장에서 나올 질문을 만든다.
- persona: 질문하는 평가위원 id (목록에 있는 것만). 평가위원마다 1개 이상, 각자의 관점과 말투로 묻는다. "주로 따질 요구사항"이 있으면 그 요구사항을 우선해 묻는다.
- stance: 우호 / 중립 / 공격. 공격적 질문을 절반 가까이 넣는다. 공격적 질문은 "RFP에는 A를 하라고 했는데 왜 A'를 제안했나?"처럼 요구와 다른 곳, 근거가 없는 곳을 바로 짚는다.
- q: 질문 한두 문장. 평가위원이 소리 내어 읽을 문장이다.
- basis_source와 basis_quote: 질문의 근거가 된 문서와 그 구절. 구절은 고치지 말고 그대로 복사한다(10~60자).
문서에 없는 내용을 사실처럼 묻지 마라. 한국어 존댓말로 쓴다."""


def make_questions(project, last_report=None, n=6, warn=None):
    """평가위원 관점별 예상 질문을 만든다.

    입력: 발표 건(RFP·제안서·회사 정보·전략·입찰 방식·도메인), 지난 리허설 리포트(선택), 질문 수(기본 6), warn
    출력: {panel, bid, questions: [{i, persona, persona_name, perspective, stance, q, basis_source, basis_quote, basis_ok}],
           materials(질문 재료), warnings, model}

    질문 재료: 전략의 위험한 곳 + 지난 리허설에서 빠뜨린 메시지 + 문서와 다르게 말한 숫자.
    긴 문서는 재료·요구사항·메시지와 낱말이 겹치는 문단만 넣는다 (retrieve.pick, 구현기록 14).
    AI는 한 번 묻는다(temperature 0.5, 질문은 다양해야 해서 판정보다 높음).
    코드가 확인하는 것: 평가위원 id가 목록에 없으면 차례대로 배정, 성향은 우호/중립/공격만,
    근거 구절은 verify_basis로 모든 문서에서 찾아 basis_ok와 실제 출처를 적는다(못 찾아도 질문은 남기고 "확인 안 됨" 표시).
    질문은 최대 n+2개까지 남긴다.
    """
    warn = warn if warn is not None else []
    people, bt = panel(project.get("bid_type", "모름"), project.get("domain"))
    st = project.get("strategy") or {}
    docs = _docs(project)
    no_rfp = not docs["RFP"].strip()
    if no_rfp:
        warn.append(NO_RFP_WARN)
    # ── 1) 질문 재료 모으기(전략의 위험한 곳, 지난 회차에서 빠뜨린 메시지, 다르게 말한 숫자)
    materials = [f"위험한 곳: {r['text']} — {r.get('why', '')}" for r in st.get("risks", [])]
    if last_report:
        for c in (last_report.get("messages") or {}).get("checks", []):
            if not c["pass"]:
                materials.append(f"지난 리허설에서 빠뜨린 메시지: {c['text']}")
        for m in (last_report.get("crosscheck") or {}).get("mismatches", []):
            # 보류한 숫자(확인해 보세요·고쳐 말함·판정 불가)는 받아 적기 오류·바로 고친 말일 수 있어 재료로 안 씀
            # (구현기록 131, pipeline.coach_materials와 같은 규칙. 예전 리포트는 kind가 틀림·질문 나올 수 있음뿐이라 그대로 들어감)
            if m.get("kind") not in SURE_STATUSES:
                continue
            materials.append(f"발표에서 {m['said']}라고 말했지만 {m['source']}에는 \"{m['doc']}\"")
    focus = persona_reqs(people, st)
    who = "\n".join(f"- {p['id']}: {p['name']} ({p['perspective']}) — {p['style']}"
                    + (f"\n  주로 따질 요구사항: " + " / ".join(focus[p["id"]]) if focus.get(p["id"]) else "")
                    for p in people)
    # 긴 문서는 위험한 곳·요구사항·질문 재료와 낱말이 겹치는 문단만 고른다 (앞부분만 자르면 뒤쪽 내용으로는 질문을 못 만든다)
    queries = materials + [r["text"] for r in st.get("requirements", [])] + [m["text"] for m in st.get("messages", [])]
    room = llm.budget(3000, Q_SYSTEM) - 600
    each = max(room // 4, 300)
    picked = {}
    def clip(t, k, name=None):
        """문서를 k토큰 안으로 고른다(retrieve.pick). 잘랐으면 picked에 표시해 경고를 남긴다."""
        out, cut = pick(t, queries, k)
        if cut:
            picked[name or "전략"] = True
        return out
    user = (f"평가위원 ({bt['label']}):\n{who}\n\n질문 {n}개를 만든다."
            + ("\nRFP가 없다. RFP를 근거로 대지 말고 발표 자료·회사 정보·전략으로 묻는다." if no_rfp else "")
            + f"\n\nRFP:\n{clip(docs['RFP'], each, 'RFP') or '(없음)'}\n\n"
            f"제안서:\n{clip(docs['제안서'], each // 2, '제안서') or '(없음)'}\n\n우리 회사 정보:\n{clip(docs['회사 정보'], each // 2, '회사 정보') or '(없음)'}\n\n"
            f"발표 자료(슬라이드·스크립트):\n{clip(docs['발표 자료'], each if no_rfp else each // 2, '발표 자료') or '(없음)'}\n\n"
            f"발표 전략:\n{clip(_strategy_text(st), each) or '(없음)'}\n\n질문 재료:\n" + ("\n".join(f"- {m}" for m in materials) or "(없음)"))
    if picked:
        warn.append(f"질문 만들기: {', '.join(picked)}가 길어 관련 문단만 골라 넣음 (낱말 겹침 기준)")
    # ── 2) AI에 한 번 묻기
    out = llm.call_llm(Q_SYSTEM, user, Q_SCHEMA, temperature=0.5, out_tokens=3000, warn=warn)
    ids = {p["id"]: p for p in people}
    texts = {**docs, "전략": _strategy_text(st),
             "발표": " ".join(s["text"] for s in (last_report or {}).get("transcript", []))}
    # ── 3) 질문마다 평가위원·성향·근거 구절 확인
    qs = []
    for q in out.get("questions", []):
        if not q.get("q"):
            continue
        p = ids.get(q.get("persona")) or people[len(qs) % len(people)]
        src = q.get("basis_source") if q.get("basis_source") in SOURCES else "RFP"
        src, quote, ok = verify_basis(q.get("basis_quote", ""), src, texts)
        qs.append({"i": len(qs), "persona": p["id"], "persona_name": p["name"], "perspective": p["perspective"],
                   "stance": q.get("stance") if q.get("stance") in STANCES else "중립", "q": q["q"],
                   "basis_source": src, "basis_quote": quote, "basis_ok": ok})
    return {"panel": people, "bid": bt, "questions": qs[: n + 2], "materials": materials, "warnings": warn,
            "rfp_missing": no_rfp, "focus": focus, "model": llm.LLM_MODEL}


# ── 답변 평가 ──────────────────────────────────────────────
E_SCHEMA = {"type": "object", "properties": {
    "accuracy": {"type": "integer", "enum": [1, 2, 3, 4, 5]}, "accuracy_reason": {"type": "string"},
    "logic": {"type": "integer", "enum": [1, 2, 3, 4, 5]}, "logic_reason": {"type": "string"},
    "persuasion": {"type": "integer", "enum": [1, 2, 3, 4, 5]}, "persuasion_reason": {"type": "string"},
    "doc_source": {"type": "string", "enum": ["RFP", "제안서", "회사 정보", "발표 자료", "없음"]}, "doc_quote": {"type": "string"},
    "contradicts": {"type": "boolean"},
    "gap": {"type": "string"}, "gap_quote": {"type": "string"},
    "followup": {"type": "string"}, "better": {"type": "string"}},
    "required": ["accuracy", "accuracy_reason", "logic", "logic_reason", "persuasion", "persuasion_reason",
                 "doc_source", "doc_quote", "contradicts", "gap", "gap_quote", "followup", "better"]}
E_SYSTEM = """너는 사업 제안 평가위원이다. 질문, 발표자의 대답(음성 인식 결과), 근거 문서(RFP·제안서·회사 정보·발표 자료)를 받는다.
대답을 평가한다.
- accuracy(정확성 1~5): 문서와 맞는 사실을 말했나. 문서와 다르게 말하면 낮게. doc_source·doc_quote에 판단 근거가 된 문서 구절을 그대로 복사한다(10~60자). 문서와 어긋나면 contradicts=true.
- logic(논리성 1~5): 질문에 바로 답했나, 주장과 근거가 이어지나.
- persuasion(설득력 1~5): 숫자·실적·사례로 뒷받침했나.
- gap: 대답의 빈틈(빠진 근거, 모호한 말, 회피) 한 문장. gap_quote: 그 빈틈이 드러난 대답 구절을 그대로 복사(5~40자). 빈틈이 없으면 둘 다 빈 문자열.
- followup: 빈틈을 파고드는 꼬리 질문 한 문장 (질문한 평가위원의 말투로). 대답이 충분하면 빈 문자열.
- better: 더 나은 대답 방향 한두 문장.
대답에 없는 말을 지어내지 마라. 음성 인식 오타는 감점하지 않는다. 한국어로 쓴다."""


def attitude(words, duration, audio=None):
    """대응 태도: 답을 시작하기까지 걸린 시간, 군말, 긴 멈춤 (잰 값, LLM 아님).
    audio를 주면 말한 시간과 1.5초 이상 멈춤을 음량으로 잰다(리허설 분석과 같은 기준, 구현기록 25).

    입력: 받아 적은 단어 [{word, start, end}], 대답 길이(지금은 쓰지 않음), 대답 음성(선택)
    출력: {score(1~5), latency(첫 말까지 초), fillers, fillers_per_min, pauses, speak_sec, parts}
    점수 = 0.5×답 시작 시간 + 0.25×분당 군말 + 0.25×분당 긴 멈춤. 각각 좋은 값이면 5점, 나쁜 값이면 1점, 사이는 직선
    - 답 시작: 1.5초 이하 5점 ~ 8초 1점 / 군말: 분당 2회 5점 ~ 12회 1점 / 1.5초+ 멈춤: 분당 0회 5점 ~ 3회 1점
    군말 2·12회는 리허설 기준표 v0.3과 같은 값(Laske 2024, rubric.json changes·평가기준_근거조사.md),
    1.5초 멈춤은 리허설의 긴 멈춤 기준과 같다(Campione & Véronis 2002, rubric.json).
    답 시작 1.5·8초와 멈춤 0·3회, 비중 0.5·0.25·0.25는 근거 기록 없음(설계값).
    말을 하나도 알아듣지 못하면 1점.
    """
    real = [w for w in words if not A.is_filler(w["word"])]
    if not real:
        return {"score": 1.0, "latency": None, "fillers_per_min": None, "pauses": 0, "speak_sec": 0,
                "note": "대답을 알아듣지 못함"}
    latency = real[0]["start"]
    voiced = A.voiced_mask(audio)[1] if audio is not None and len(audio) > A.SR else None
    st, _ = A.speaking_time(words, voiced=voiced)
    minutes = max(st / 60, 0.25)
    fillers = sum(A.is_filler(w["word"]) for w in words)
    if voiced is not None:
        pauses = len(A.silences(voiced, 1.5, words[0]["start"], words[-1]["end"]))
    else:
        pauses = sum(1 for a, b in zip(words, words[1:]) if b["start"] - a["end"] >= 1.5)
    lin = lambda v, good, bad: max(1.0, min(5.0, 5 - 4 * (v - good) / (bad - good)))
    s_lat, s_fil, s_pau = lin(latency, 1.5, 8), lin(fillers / minutes, 2, 12), lin(pauses / minutes, 0, 3)
    return {"score": round(0.5 * s_lat + 0.25 * s_fil + 0.25 * s_pau, 1), "latency": round(latency, 1),
            "fillers": fillers, "fillers_per_min": round(fillers / minutes, 1), "pauses": pauses,
            "speak_sec": round(st, 1), "parts": {"latency": round(s_lat, 1), "fillers": round(s_fil, 1), "pauses": round(s_pau, 1)}}


def evaluate(question, words, project, depth, history=None, warn=None, audio=None):
    """발표자의 대답 하나를 평가하고, 약하면 꼬리 질문을 만든다.

    입력: 질문(make_questions의 한 항목), 받아 적은 단어, 발표 건, 꼬리 질문 깊이(0부터), 앞선 주고받기, warn, 대답 음성
    출력: {answer, accuracy·logic·persuasion(1~5, AI), attitude(잰 값), reasons, doc(근거 문서 구절·확인 여부·어긋남),
           gap, gap_quote, followup(꼬리 질문, 없으면 ""), followup_basis, better}

    AI는 한 번 묻는다(temperature 0.2). 코드가 확인하는 것
    - 정확성 근거 구절(doc_quote)이 그 문서에 있나(6글자 이상), 빈틈 구절(gap_quote)이 대답에 있나(4글자 이상)
    - 꼬리 질문은 네 조건을 모두 채울 때만 잇는다: 세 점수 중 하나라도 3점 이하 / 근거(빈틈 구절이나 문서 구절)가 확인됨 /
      깊이가 MAX_DEPTH(2) 미만 / 앞서 물은 질문들과 문장 유사도 0.6 미만(되풀이 방지, 구현기록 22)
    대답이 비었거나 알아듣지 못하면 AI를 부르지 않고 1점과 안내 문장을 돌려준다.
    """
    warn = warn if warn is not None else []
    answer = " ".join(w["word"] for w in words)
    att = attitude(words, words[-1]["end"] if words else 0, audio)
    if not answer.strip() or att["latency"] is None:
        return {"answer": answer, "accuracy": 1, "logic": 1, "persuasion": 1, "attitude": att,
                "gap": "대답이 없거나 알아듣지 못함", "followup": "", "better": "질문에 먼저 한 문장으로 결론을 말한 뒤 근거를 대세요.",
                "reasons": {}, "doc": None, "followup_basis": None}
    # ── 1) 질문·대답과 관련 있는 문서 문단만 골라 AI에 한 번 묻기
    docs = _docs(project)
    room = llm.budget(1500, E_SYSTEM) - llm.est_tokens(answer) - 400
    each = max(room // 4, 200)
    clip = lambda t: pick(t, [question["q"], answer], each)[0]  # 질문·대답과 관련 있는 문단만
    prev = "\n".join(f"Q: {h['q']}\nA: {h['answer']}" for h in history or [])
    user = (f"질문 ({question['persona_name']}, {question['stance']}): {question['q']}\n"
            + (f"\n앞선 주고받기:\n{prev}\n" if prev else "")
            + f"\n발표자의 대답:\n{answer}\n\nRFP:\n{clip(docs['RFP'])}\n\n제안서 요약:\n{clip(docs['제안서']) or '(없음)'}\n\n"
            f"회사 정보:\n{clip(docs['회사 정보']) or '(없음)'}\n\n발표 자료:\n{clip(docs['발표 자료']) or '(없음)'}")
    out = llm.call_llm(E_SYSTEM, user, E_SCHEMA, temperature=0.2, out_tokens=1500, warn=warn)
    # ── 2) AI 답의 근거 구절 확인
    src = out.get("doc_source")
    doc_ok = src in docs and llm.in_text(out.get("doc_quote", ""), docs[src], 6)
    gap_ok = llm.in_text(out.get("gap_quote", ""), answer, 4)
    scores = {k: int(out.get(k) or 3) for k in ("accuracy", "logic", "persuasion")}
    follow = (out.get("followup") or "").strip()
    basis = None
    if follow:
        if gap_ok:
            basis = {"kind": "답변 속 빈틈", "quote": out["gap_quote"]}
        elif doc_ok:
            basis = {"kind": src, "quote": out["doc_quote"]}
    # ── 3) 꼬리 질문을 이을지 정하기
    # 꼬리 질문은 대답이 약하고, 근거(답변 속 빈틈이나 문서 구절)가 확인될 때만 잇는다 (지어낸 꼬리 질문 방지)
    weak = min(scores.values()) <= 3
    from .script import _similarity
    asked = [question["q"]] + [h["q"] for h in history or []]
    repeat = follow and max(_similarity(follow, a) for a in asked) >= 0.6
    if not (follow and weak and basis and depth < MAX_DEPTH) or repeat:
        if follow and not basis:
            warn.append("꼬리 질문의 근거(답변 구절·문서 구절)를 확인하지 못해 잇지 않음")
        if repeat:
            # 같은 꼬리 질문을 되풀이한 적이 있다 (구현기록 22). 되풀이하면 다음 질문으로 넘어간다
            warn.append("꼬리 질문이 방금 물은 질문과 거의 같아 잇지 않음")
        follow = ""
    return {"answer": answer, **scores, "attitude": att,
            "reasons": {k: out.get(f"{k}_reason", "") for k in scores},
            "doc": {"source": src, "quote": out.get("doc_quote", ""), "ok": doc_ok, "contradicts": bool(out.get("contradicts"))}
            if src in docs else None,
            "gap": out.get("gap", ""), "gap_quote": out.get("gap_quote", "") if gap_ok else "",
            "followup": follow, "followup_basis": basis if follow else None, "better": out.get("better", "")}


def summarize(session):
    """질문별·항목별 평균과 가장 약한 질문.

    입력: 질의응답 세션 {questions, turns: [{qi, eval}]} / 출력: {rows(질문별 평균), overall(항목별 평균), weakest(총점 낮은 2개)}
    질문 총점 = 정확성·논리성·설득력·대응 태도 네 평균의 평균. 평가가 없는 질문은 뺀다.
    """
    rows = []
    for q in session["questions"]:
        turns = [t for t in session.get("turns", []) if t["qi"] == q["i"] and t.get("eval")]
        if not turns:
            continue
        ev = [t["eval"] for t in turns]
        avg = lambda k: round(sum(e[k] for e in ev) / len(ev), 1)
        att = round(sum(e["attitude"]["score"] for e in ev) / len(ev), 1)
        rows.append({"qi": q["i"], "q": q["q"], "persona": q["persona_name"], "stance": q["stance"], "turns": len(turns),
                     "accuracy": avg("accuracy"), "logic": avg("logic"), "persuasion": avg("persuasion"), "attitude": att,
                     "total": round((avg("accuracy") + avg("logic") + avg("persuasion") + att) / 4, 1)})
    keys = ("accuracy", "logic", "persuasion", "attitude")
    overall = {k: round(sum(r[k] for r in rows) / len(rows), 1) for k in keys} if rows else {}
    weakest = sorted(rows, key=lambda r: r["total"])[:2]
    return {"rows": rows, "overall": overall, "weakest": weakest}


def written_answers(session):
    """연습한 질문과 답을 "4-8-1 질의 응답(서면 등)"용 답변서 초안(마크다운)으로 묶는다. LLM을 부르지 않는다.

    입력: 질의응답 세션 {title, created, bid, questions, turns, summary, warnings}
    출력: 마크다운 글. 질문마다 [질문(평가위원·성향·근거)] → [말로 한 답(받아쓰기)] → [꼬리 질문과 답] →
          [보완할 점(빈틈, 더 나은 대답 방향)] → [답변 작성 칸]. 답하지 않은 질문도 칸을 남긴다.
    왜: 발표가 끝나면 평가위원이 서면으로 추가 질의를 보내기도 한다(4-8-1). 말로 연습한 답과 빈틈을 그대로 옮겨
        답변서를 쓰는 출발점으로 쓴다. 답변 문장 자체는 사람이 쓴다(문서 근거 없는 답을 AI가 지어내지 않게).
    """
    lines = [f"# {session.get('title', '')} 서면 질의 답변서 초안",
             "",
             f"- 연습 일시: {session.get('created', '').replace('T', ' ')[:16]}",
             f"- 평가위원 구성: {(session.get('bid') or {}).get('label', '')}",
             "- 쓰는 곳: 브리핑 업무 지도 \"4-8 평가 대응\"의 \"4-8-1 질의 응답(서면 등)\"",
             "- 주의: \"말로 한 답\"은 음성 인식 결과라 오타가 있을 수 있다. \"답변\" 칸은 사람이 문서 근거를 확인하며 쓴다.",
             ""]
    if session.get("rfp_missing"):
        lines += [f"> ⚠ {NO_RFP_WARN}", ""]
    turns = session.get("turns", [])
    for k, q in enumerate(session.get("questions", []), 1):
        lines += [f"## 질문 {k}. {q['q']}", "",
                  f"- 평가위원: {q.get('persona_name', '')} ({q.get('perspective', '')}) · 성향: {q.get('stance', '')}",
                  f"- 질문 근거: {q.get('basis_source', '')} \"{q.get('basis_quote', '')}\""
                  + ("" if q.get("basis_ok") else " (문서에서 확인 안 됨)"), ""]
        mine = sorted((t for t in turns if t["qi"] == q["i"] and t.get("eval")), key=lambda t: t["depth"])
        if not mine:
            lines += ["(연습에서 답하지 않음)", "", "**답변:**", "", ""]
            continue
        for t in mine:
            e = t["eval"]
            head = "말로 한 답" if t["depth"] == 0 else f"꼬리 질문 {t['depth']}: {t['q']}\n\n  말로 한 답"
            lines += [f"- {head}: {e.get('answer') or '(못 알아들음)'}",
                      f"  - 점수: 정확성 {e['accuracy']} · 논리성 {e['logic']} · 설득력 {e['persuasion']} · 대응 태도 {e['attitude']['score']}"]
            if e.get("doc") and e["doc"].get("contradicts"):
                lines.append(f"  - ⚠ 문서와 어긋남: {e['doc']['source']} \"{e['doc']['quote']}\"")
            if e.get("gap"):
                lines.append(f"  - 빈틈: {e['gap']}")
            if e.get("better"):
                lines.append(f"  - 더 나은 대답 방향: {e['better']}")
        lines += ["", "**답변:**", "", ""]
    return "\n".join(lines)
