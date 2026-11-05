"""질의응답 실시간 연습 (검토 N3, N5).

멘토(11/4): "질의응답은 꼭 실시간이어야 한다. 압박 질문에 어떻게 대답하느냐는 되돌릴 수 없다."
ProGenie는 예상 질문과 답변 초안까지 만든다. 우리는 그 질문을 실제로 말로 주고받고, 대답을 평가하고, 빈틈을 꼬리 질문으로 찌른다.

흐름: 평가위원 구성(입찰 방식) → 질문 목록 (RFP·제안서·전략의 위험한 곳·지난 리허설에서 빠뜨린 메시지) →
      질문을 음성으로 읽음(브라우저) → 발표자가 말로 답함 → 받아쓰기 → 평가 → 약하면 꼬리 질문 (질문당 최대 2번)

평가 네 항목 (사내05 과제 설명서의 정확성·논리성·설득력·대응 태도)
- 정확성·논리성·설득력: LLM이 1~5점과 이유. 정확성은 문서(RFP·제안서·회사 정보)의 구절을 근거로 내게 하고 코드가 확인한다.
- 대응 태도: LLM이 아니라 잰 값으로 낸다 (답을 시작하기까지 걸린 시간, 군말, 긴 멈춤). 사내05 진행 가이드를 따랐다.
"""
import json
import re
from pathlib import Path

from . import audio as A
from . import llm
from .retrieve import pick

ROOT = Path(__file__).resolve().parent.parent
STANCES = ["우호", "중립", "공격"]
SOURCES = ["RFP", "제안서", "회사 정보", "전략", "발표"]
MAX_DEPTH = 2  # 질문 하나에 꼬리 질문 최대 2번


def load_personas():
    return json.loads((ROOT / "personas.json").read_text())


def panel(bid_type, domain=None):
    """입찰 방식으로 평가위원을 정하고, 도메인을 고르면 도메인 전문가 관점을 바꾸고 도메인별 평가위원을 더한다."""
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
    return {"RFP": project.get("rfp_text", ""), "제안서": project.get("proposal_text", ""),
            "회사 정보": project.get("company_text", "")}


def _strategy_text(st):
    if not st:
        return ""
    # 번호 이름표를 붙이지 않는다: LLM이 "요구사항 4:"까지 인용에 넣었고, 배점 순 번호가 RFP 번호와 달라 헷갈렸다 (구현기록 21)
    lines = ["[요구사항]"] + [f"- {r['text']}" for r in st.get("requirements", [])]
    lines += ["[위험한 곳]"] + [f"- {r['text']} ({r.get('why', '')})" for r in st.get("risks", [])]
    lines += ["[꼭 전달할 메시지]"] + [f"- {m['text']}" for m in st.get("messages", [])]
    return "\n".join(lines)


LABEL = re.compile(r"^\s*(?:요구사항\s*\d*|위험(?:한 곳)?|메시지\s*M?\d*|재료\s*\d*)\s*[:：.)]\s*")


def verify_basis(quote, claimed, texts):
    """인용 앞의 이름표를 떼고, 말한 출처부터 모든 문서에서 찾는다. 찾은 곳을 실제 출처로 돌려준다."""
    q = LABEL.sub("", quote or "")
    for src in [claimed] + [x for x in SOURCES if x != claimed]:
        if llm.in_text(q, texts.get(src, ""), 6):
            return src, q, True
    return claimed, q, False


Q_SCHEMA = {"type": "object", "properties": {"questions": {"type": "array", "items": {"type": "object", "properties": {
    "persona": {"type": "string"}, "stance": {"type": "string", "enum": STANCES}, "q": {"type": "string"},
    "basis_source": {"type": "string", "enum": SOURCES}, "basis_quote": {"type": "string"}},
    "required": ["persona", "stance", "q", "basis_source", "basis_quote"]}}}, "required": ["questions"]}
Q_SYSTEM = """너는 사업 제안 발표의 평가위원단이다. 평가위원 목록, RFP, 제안서 요약, 우리 회사 정보, 발표 전략(위험한 곳 포함), 질문 재료를 받는다.
실제 평가장에서 나올 질문을 만든다.
- persona: 질문하는 평가위원 id (목록에 있는 것만). 평가위원마다 1개 이상, 각자의 관점과 말투로 묻는다.
- stance: 우호 / 중립 / 공격. 공격적 질문을 절반 가까이 넣는다. 공격적 질문은 "RFP에는 A를 하라고 했는데 왜 A'를 제안했나?"처럼 요구와 다른 곳, 근거가 없는 곳을 바로 짚는다.
- q: 질문 한두 문장. 평가위원이 소리 내어 읽을 문장이다.
- basis_source와 basis_quote: 질문의 근거가 된 문서와 그 구절. 구절은 고치지 말고 그대로 복사한다(10~60자).
문서에 없는 내용을 사실처럼 묻지 마라. 한국어 존댓말로 쓴다."""


def make_questions(project, last_report=None, n=6, warn=None):
    warn = warn if warn is not None else []
    people, bt = panel(project.get("bid_type", "모름"), project.get("domain"))
    st = project.get("strategy") or {}
    docs = _docs(project)
    materials = [f"위험한 곳: {r['text']} — {r.get('why', '')}" for r in st.get("risks", [])]
    if last_report:
        for c in (last_report.get("messages") or {}).get("checks", []):
            if not c["pass"]:
                materials.append(f"지난 리허설에서 빠뜨린 메시지: {c['text']}")
        for m in (last_report.get("crosscheck") or {}).get("mismatches", []):
            materials.append(f"발표에서 {m['said']}라고 말했지만 {m['source']}에는 \"{m['doc']}\"")
    who = "\n".join(f"- {p['id']}: {p['name']} ({p['perspective']}) — {p['style']}" for p in people)
    # 긴 문서는 위험한 곳·요구사항·질문 재료와 낱말이 겹치는 문단만 고른다 (앞부분만 자르면 뒤쪽 내용으로는 질문을 못 만든다)
    queries = materials + [r["text"] for r in st.get("requirements", [])] + [m["text"] for m in st.get("messages", [])]
    room = llm.budget(3000, Q_SYSTEM) - 600
    each = max(room // 4, 300)
    picked = {}
    def clip(t, k, name=None):
        out, cut = pick(t, queries, k)
        if cut:
            picked[name or "전략"] = True
        return out
    user = (f"평가위원 ({bt['label']}):\n{who}\n\n질문 {n}개를 만든다.\n\nRFP:\n{clip(docs['RFP'], each, 'RFP')}\n\n"
            f"제안서:\n{clip(docs['제안서'], each // 2, '제안서') or '(없음)'}\n\n우리 회사 정보:\n{clip(docs['회사 정보'], each // 2, '회사 정보') or '(없음)'}\n\n"
            f"발표 전략:\n{clip(_strategy_text(st), each) or '(없음)'}\n\n질문 재료:\n" + ("\n".join(f"- {m}" for m in materials) or "(없음)"))
    if picked:
        warn.append(f"질문 만들기: {', '.join(picked)}가 길어 관련 문단만 골라 넣음 (낱말 겹침 기준)")
    out = llm.call_llm(Q_SYSTEM, user, Q_SCHEMA, temperature=0.5, out_tokens=3000, warn=warn)
    ids = {p["id"]: p for p in people}
    texts = {**docs, "전략": _strategy_text(st),
             "발표": " ".join(s["text"] for s in (last_report or {}).get("transcript", []))}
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
            "model": llm.LLM_MODEL}


# ── 답변 평가 ──────────────────────────────────────────────
E_SCHEMA = {"type": "object", "properties": {
    "accuracy": {"type": "integer", "enum": [1, 2, 3, 4, 5]}, "accuracy_reason": {"type": "string"},
    "logic": {"type": "integer", "enum": [1, 2, 3, 4, 5]}, "logic_reason": {"type": "string"},
    "persuasion": {"type": "integer", "enum": [1, 2, 3, 4, 5]}, "persuasion_reason": {"type": "string"},
    "doc_source": {"type": "string", "enum": ["RFP", "제안서", "회사 정보", "없음"]}, "doc_quote": {"type": "string"},
    "contradicts": {"type": "boolean"},
    "gap": {"type": "string"}, "gap_quote": {"type": "string"},
    "followup": {"type": "string"}, "better": {"type": "string"}},
    "required": ["accuracy", "accuracy_reason", "logic", "logic_reason", "persuasion", "persuasion_reason",
                 "doc_source", "doc_quote", "contradicts", "gap", "gap_quote", "followup", "better"]}
E_SYSTEM = """너는 사업 제안 평가위원이다. 질문, 발표자의 대답(음성 인식 결과), 근거 문서(RFP·제안서·회사 정보)를 받는다.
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
    audio를 주면 말한 시간과 1.5초 이상 멈춤을 음량으로 잰다(리허설 분석과 같은 기준, 구현기록 25)."""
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
    warn = warn if warn is not None else []
    answer = " ".join(w["word"] for w in words)
    att = attitude(words, words[-1]["end"] if words else 0, audio)
    if not answer.strip() or att["latency"] is None:
        return {"answer": answer, "accuracy": 1, "logic": 1, "persuasion": 1, "attitude": att,
                "gap": "대답이 없거나 알아듣지 못함", "followup": "", "better": "질문에 먼저 한 문장으로 결론을 말한 뒤 근거를 대세요.",
                "reasons": {}, "doc": None, "followup_basis": None}
    docs = _docs(project)
    room = llm.budget(1500, E_SYSTEM) - llm.est_tokens(answer) - 400
    each = max(room // 3, 200)
    clip = lambda t: pick(t, [question["q"], answer], each)[0]  # 질문·대답과 관련 있는 문단만
    prev = "\n".join(f"Q: {h['q']}\nA: {h['answer']}" for h in history or [])
    user = (f"질문 ({question['persona_name']}, {question['stance']}): {question['q']}\n"
            + (f"\n앞선 주고받기:\n{prev}\n" if prev else "")
            + f"\n발표자의 대답:\n{answer}\n\nRFP:\n{clip(docs['RFP'])}\n\n제안서 요약:\n{clip(docs['제안서']) or '(없음)'}\n\n"
            f"회사 정보:\n{clip(docs['회사 정보']) or '(없음)'}")
    out = llm.call_llm(E_SYSTEM, user, E_SCHEMA, temperature=0.2, out_tokens=1500, warn=warn)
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
    """질문별·항목별 평균과 가장 약한 질문."""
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
