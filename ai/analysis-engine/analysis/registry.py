"""4축 사실 레지스트리 + 메시지 상태(S11) — RFP·제안서·슬라이드/스크립트·리허설 발화를 한 행으로 (구현기록 134).

왜 (핵심메시지 고도화 3절, 결정기록 33): 한국 공공 제안평가는 RFP 평가 항목으로 점수를 매기고 발표·답변도 제안서를 기준으로 본다.
  서면 검토 도구(멘토 샘플 보고서의 형식)는 숫자·주장마다 대상·표현·단위·기간·범위·상태·근거 위치를 적지만 세 문서에서 멈춘다.
  우리는 같은 형식에 네 번째 축 — 리허설에서 실제로 말한 것(전사 구절·시각·확신값) — 을 더한다. 형식을 맞춰 두면 그런 도구의
  출력을 받아 쓸 수 있다. 엔진은 검증 중심이라 AI가 쓴 전략 문장은 넣지 않고 문서에서 뽑은 사실과 발화만 넣는다.

무엇 (report.registry):
  facts[]: 사실 한 줄 = {id, axis, kind, subject, text, value, unit, frag, period, op, status, ref}
    axis: "rfp"(RFP) · "proposal"(제안서) · "slides"(슬라이드·스크립트) · "speech"(리허설 발화)
    kind: requirement(요구사항) · score_item(평가 항목 배점) · number(숫자) · bound(한도: 이상·이내 …) · promise(약속 문장) · message
    subject: 숫자 앞 낱말(대상 어림, 예 "하루 전화 상담 건수") / period: 하루·매주·연간 같은 기간 낱말 / op: 한도 방향(>=, <=, <, >)
    status(숫자·약속, 슬라이드·발화 쪽만): "확인됨"(제안서·RFP에 같은 값) / "다름"(숫자 대조가 틀림·질문 나올 수 있음으로 낸 것)
            / "주장만"(문서 근거 없이 슬라이드·발화에만) / "판정 보류"(숫자 대조가 확인해 보세요·고쳐 말함·판정 불가로 낸 것)
    ref: 근거 위치 {source, line, page, slide, t, prob, quote, req_id}
  messages[]: 꼭 전달할 메시지마다 네 축 한 행 — {id, text, evidence_status, evidence_label, rfp, proposal, slides, speech,
    numbers, delivery, axes, fill} (아래 message_rows)
  fill: 4축 채움률(메시지 행마다 근거가 있는 축 수 ÷ 4의 평균), counts: 축·종류별 사실 수
메시지 상태 (S11): confirmed 확인됨(제안서·RFP 근거) / asserted 주장만(슬라이드·스크립트·발화에만 → 질의응답 재료로 넘길 것)
  / missing 근거 없음(어느 자료에도 없음 — 직접 넣은 메시지가 자료와 다를 때). "빠뜨린 메시지"(발표에서 말하지 않음 = delivery)와 다른 축이다
LLM: 안 씀. 근거 찾기는 BM25 후보(search.py) + 낱말 비율·숫자 확인(코드). 매번 같은 답
"""
import re

from . import crosscheck, search
from .messages import made_up_numbers, parse_slides_text, script_by_slide, quote_in

# 메시지 근거로 볼 낱말 비율 [설계값]: 메시지 조각 절반 이상이 그 조각에 있어야 같은 내용으로 본다. 메시지 추출의 장 지지율
# (MIN_SUPPORT 0.7)보다 낮게 둔 이유: 추출은 "그 장에서 뽑았나"를, 여기는 "다른 문서(제안서)에 같은 주장이 있나"를 보고,
# 제안서는 같은 주장을 다른 말로 풀어 쓰는 일이 많다(한빛시 M6 "7분에서 3분 안쪽" ↔ 제안서 표 "7분 이상 / 3분 이내")
EVIDENCE_MIN = 0.5
# 후보 수 [설계값]: 핵심메시지 3절 "비슷한 조각 3~5개". 레지스트리는 코드 판정이라 넉넉히 5
TOP_K = 5
# 축마다 사실 수 상한 [설계값]: 150쪽 제안서면 숫자 문장이 수천 개 — 리포트가 커지지 않게. 넘으면 truncated에 표시
MAX_FACTS = 300
PERIOD_WORDS = ("하루", "일일", "매일", "매주", "주간", "매월", "월간", "월", "연간", "년간", "매년", "분기", "시간당", "평일", "주말")
# 약속 문장 [설계값]: 기간·인력·SLA·무상 제공 같은 "제안서에 적힌 대로 지켜야 하는" 말. 제안서 밖 약속 규칙(RC5)이 쓴다
PROMISE_RE = re.compile(r"보장|무상|무료|약속|책임지|투입|상주|24\s*시간|365\s*일|하겠습니다|드리겠습니다|드립니다|바꾸겠|마치겠|완료하")
# 한도 표시 (숫자 바로 뒤, 조사 하나까지 허용: "90%가 넘는", "90%에 못 미치는"). 문서체(이상·이내)와 말투(넘는·안쪽)를 같이 둔다
BOUND_AFTER = re.compile(r"^\s*\+?\s*(?:가|이|를|을|에|로|으로)?\s*(이상|이내|이하|미만|초과|넘지\s*않|넘[게는으어고습]|안에|안쪽|까지"
                         r"|못\s*미치|미치지\s*못)")
BOUND_BEFORE = {"최소": ">=", "최대": "<=", "최고": "<="}
BOUND_OP = {"이상": ">=", "이내": "<=", "이하": "<=", "미만": "<", "초과": ">", "넘지않": "<=", "안에": "<=", "안쪽": "<=",
            "까지": "<=", "못미치": "<", "미치지못": "<"}  # "넘게·넘는·넘고 …"(넘 + 한 글자)는 아래에서 ">"로


def numbers_with_context(text):
    """글 속 숫자마다 대상·기간·한도 표시를 붙여 돌려준다: [{v, unit, frag, a, b, approx, subject, period, op}].

    subject: 숫자 바로 앞 낱말 3개(조사 뗌, 대상 어림) / period: 숫자 앞 낱말 중 PERIOD_WORDS / op: 숫자 뒤 "이상·이내·안에…"나
    앞 "최소·최대"(한도), op_word: 그 한도 낱말(빈칸 뺀 것, "+"는 "7분+" 표기). 숫자 읽기 규칙은 crosscheck._said_numbers 그대로
    """
    out = []
    for x in crosscheck._said_numbers(text):
        if x["relative"]:
            continue
        before = text[:x["a"]].split()
        words = [crosscheck.JOSA.sub("", w) for w in before[-3:]]
        period = next((w for w in reversed(words) if w in PERIOD_WORDS), None)
        m = BOUND_AFTER.match(text[x["b"]:])
        key = re.sub(r"\s", "", m.group(1)) if m else ""
        op = (">" if key.startswith("넘") and key != "넘지않" else BOUND_OP.get(key)) if m else None
        # "7분+"(슬라이드 표기)의 +도 넘음으로 본다: BOUND_AFTER 앞의 \+? — 숫자 뒤 +만 있고 한도 낱말이 없으면 아래에서 따로
        if not op and re.match(r"^\s*\+(?![\d])", text[x["b"]:]):
            op = ">"
        # "이상"이 조사 없이 붙은 "90%이상"과 "90% 이상인" 모두 위에서 잡힌다. "현재 7분 이상"처럼 지금 상태를 적은 한도는
        # 걸러 내지 않는다(호출하는 쪽 coverage.boundary_checks가 방향·시작값 규칙으로 거른다)
        word = key if m and op else None
        if not op and before and before[-1] in BOUND_BEFORE:
            op, word = BOUND_BEFORE[before[-1]], before[-1]
        if op and not word:
            word = "+"
        out.append({**x, "subject": " ".join(w for w in words if w and not re.match(r"[\d(]", w))[:30],
                    "period": period, "op": op, "op_word": word})
    return out


def _seg_ref(seg):
    return {"source": seg["source"], "line": seg.get("line"), "page": seg.get("page"), "quote": seg["text"][:160]}


def _doc_facts(segs, axis):
    """문서 조각 → 숫자·한도·약속 사실. 요구사항 번호가 적힌 조각은 ref.req_ids에 남긴다(제안서 "SFR-002·003" → 두 번호)."""
    out = []
    for seg in segs:
        ids = expand_ids(seg["text"])
        for x in numbers_with_context(seg["text"]):
            out.append({"axis": axis, "kind": "bound" if x["op"] else "number", "subject": x["subject"],
                        "text": seg["text"][:200], "value": x["v"], "unit": x["unit"], "frag": x["frag"],
                        "period": x["period"], "op": x["op"], "approx": x["approx"], "status": None,
                        "ref": {**_seg_ref(seg), "req_ids": ids}})
        if axis == "proposal" and PROMISE_RE.search(seg["text"]):
            out.append({"axis": axis, "kind": "promise", "subject": "", "text": seg["text"][:200], "value": None,
                        "unit": None, "frag": PROMISE_RE.search(seg["text"]).group(0), "period": None, "op": None,
                        "status": None, "ref": {**_seg_ref(seg), "req_ids": ids}})
    return out


def expand_ids(text):
    """글 속 요구사항 번호 목록. "SFR-002·003"·"SFR-002, 003"처럼 머리를 생략한 번호도 펼친다. 예 → ["SFR-002", "SFR-003"]."""
    out = []
    for m in re.finditer(r"\b([A-Z]{3})\s*-\s*(\d{2,4})((?:\s*[·,/~]\s*\d{2,4}(?![\d-]))*)", text or ""):
        head, first, rest = m.group(1), m.group(2), m.group(3) or ""
        nums = [first] + re.findall(r"\d{2,4}", rest)
        if "~" in rest and len(nums) == 2 and int(nums[1]) > int(nums[0]) and int(nums[1]) - int(nums[0]) <= 20:
            nums = [str(n).zfill(len(first)) for n in range(int(nums[0]), int(nums[1]) + 1)]
        out += [f"{head}-{n.zfill(len(first))}" for n in nums]
    return list(dict.fromkeys(out))


def promises(text, source="제안서"):
    """약속 문장 조각 목록 [{text, frag, line, page, req_ids}] — 제안서 밖 약속 점검(질의응답·규정 쪽)이 쓰는 공용 함수."""
    return [{"text": s["text"], "frag": PROMISE_RE.search(s["text"]).group(0), "line": s.get("line"),
             "page": s.get("page"), "req_ids": expand_ids(s["text"])}
            for s in search.segments(text, source) if PROMISE_RE.search(s["text"])]


def _cap(facts, axis, flags):
    if len(facts) > MAX_FACTS:
        flags.append(axis)
        return facts[:MAX_FACTS]
    return facts


def _same_number(x, nums):
    """숫자 x와 같은 값·단위가 nums에 있나. 어림이면 ±5%(crosscheck.APPROX_TOL), 아니면 정확히."""
    tol = abs(x["value"]) * crosscheck.APPROX_TOL if x.get("approx") else 1e-6
    return any(u == x["unit"] and abs(v - x["value"]) <= tol for v, u, _ in nums)


def _slide_parts(project):
    """슬라이드 글자·장별 대본 → [{n, text, script}] (대본은 [슬라이드 N] 표시가 있을 때만 장에 붙음, 없으면 0번)."""
    slides = parse_slides_text((project or {}).get("slides_text", ""))
    by = script_by_slide((project or {}).get("script_text", ""))
    ns = sorted({s["n"] for s in slides} | set(by))
    st = {s["n"]: s["text"] for s in slides}
    return [{"n": n, "text": st.get(n, ""), "script": by.get(n, "")} for n in ns]


def build(project, sents=None, words=None, messages=None, cross=None, basis=None):
    """4축 레지스트리를 만든다. LLM 안 씀.

    입력: project 발표 건(rfp_text·proposal_text·slides_text·script_text·messages), sents 전사 문장 [{start, end, text}],
          words 단어(확신값), messages 메시지 판정(llm.judge_messages 결과), cross 숫자 대조(crosscheck.check_numbers 결과),
          basis strategy.rfp_basis 결과(없으면 여기서 만듦)
    출력: 모듈 설명의 report.registry. RFP·제안서·슬라이드·대본이 모두 없으면 None
    """
    from . import strategy
    project = project or {}
    rfp, prop = project.get("rfp_text") or "", project.get("proposal_text") or ""
    parts = _slide_parts(project)
    if not (rfp.strip() or prop.strip() or parts):
        return None
    basis = basis or strategy.rfp_basis(rfp, project.get("strategy"), project.get("score_items"))
    truncated = []
    # ── ① RFP 축: 평가 항목 배점 · 요구사항 · 숫자·한도
    rfp_segs = search.segments(rfp, "RFP")
    f_rfp = [{"axis": "rfp", "kind": "score_item", "subject": i["name"], "text": i.get("desc", ""), "value": i.get("points"),
              "unit": "점", "frag": None, "period": None, "op": None, "status": None,
              "points_doc": i.get("points_doc"), "points_pres": i.get("points_pres"), "eval_item": i["id"],
              "ref": {"source": "RFP", "line": i.get("line"), "page": i.get("page"), "quote": i.get("quote", "")[:160]}}
             for i in basis["score_table"].get("items", [])]
    f_rfp += [{"axis": "rfp", "kind": "requirement", "subject": r.get("title") or r["text"][:20], "text": r["text"][:300],
               "value": None, "unit": None, "frag": None, "period": None, "op": None, "status": None,
               "req_id": r.get("req_id"), "eval_item": r.get("eval_item"), "points_doc": r.get("points_doc"),
               "points_pres": r.get("points_pres"),
               "ref": {"source": "RFP", "line": r.get("line"), "page": r.get("page"), "quote": (r.get("quote") or "")[:160],
                       "req_ids": [r["req_id"]] if r.get("req_id") else []}}
              for r in basis["requirements"]]
    f_rfp += _doc_facts(rfp_segs, "rfp")
    # ── ② 제안서 축: 숫자 · 한도 · 약속 (요구사항 번호가 적힌 줄은 ref.req_ids)
    prop_segs = search.segments(prop, "제안서")
    f_prop = _doc_facts(prop_segs, "proposal")
    # ── ③ 슬라이드·스크립트 축: 장마다 숫자. 상태 = 제안서·RFP에 같은 값이 있나
    doc_nums = [(n, s) for s in prop_segs + rfp_segs for n in [crosscheck.numbers_in(s["text"])] if n]
    f_sl = []
    for p in parts:
        for src, txt in (("슬라이드", p["text"]), ("스크립트", p["script"])):
            for x in numbers_with_context(txt):
                fx = {"axis": "slides", "kind": "bound" if x["op"] else "number", "subject": x["subject"],
                      "text": _around(txt, x["a"], x["b"]), "value": x["v"], "unit": x["unit"], "frag": x["frag"],
                      "period": x["period"], "op": x["op"], "approx": x["approx"],
                      "ref": {"source": src, "slide": p["n"] or None, "quote": _around(txt, x["a"], x["b"])}}
                fx["status"] = "확인됨" if any(_same_number(fx, n) for n, _ in doc_nums) else "주장만"
                f_sl.append(fx)
    # ── ④ 발화 축: 말한 숫자 · 시각 · 확신값. 상태 = 숫자 대조 결과(다름·판정 보류) → 문서에 같은 값(확인됨) → 주장만
    mism = {(m["t"], m["said_value"], m["unit"]): m for m in (cross or {}).get("mismatches", [])}
    f_sp = []
    for s in sents or []:
        spans = crosscheck._word_spans(s["text"], crosscheck._sentence_words(s, words)) if words else []
        for x in numbers_with_context(s["text"]):
            prob = crosscheck._span_prob(spans, x["a"], x["b"])
            fx = {"axis": "speech", "kind": "bound" if x["op"] else "number", "subject": x["subject"], "text": s["text"][:200],
                  "value": x["v"], "unit": x["unit"], "frag": x["frag"], "period": x["period"], "op": x["op"],
                  "approx": x["approx"],
                  "ref": {"source": "발화", "t": s["start"], "prob": None if prob is None else round(prob, 3),
                          "quote": s["text"][:160]}}
            mm = mism.get((s["start"], x["v"], x["unit"]))
            if mm:
                fx["status"] = "다름" if mm["kind"] in crosscheck.SURE_STATUSES else "판정 보류"
                fx["ref"].update(doc=mm["doc"][:160], doc_frag=mm["doc_frag"], cross_kind=mm["kind"])
            else:
                fx["status"] = "확인됨" if any(_same_number(fx, n) for n, _ in doc_nums) else "주장만"
            f_sp.append(fx)
    facts = (_cap(f_rfp, "rfp", truncated) + _cap(f_prop, "proposal", truncated)
             + _cap(f_sl, "slides", truncated) + _cap(f_sp, "speech", truncated))
    for i, f in enumerate(facts, 1):
        f["id"] = f"F{i}"
    rows = message_rows(project, sents or [], words, messages, cross, rfp_segs, prop_segs, parts)
    counts = {}
    for f in facts:
        k = f"{f['axis']}.{f['kind']}"
        counts[k] = counts.get(k, 0) + 1
    fill = round(sum(r["fill"] for r in rows) / len(rows), 2) if rows else None
    return {"version": 1, "facts": facts, "messages": rows, "counts": counts, "fill": fill, "truncated": truncated,
            "method": "코드(BM25 후보 + 낱말 비율·숫자 확인)"}


def quote_prob(quote, t, sents, words):
    """발화 인용의 받아 적기 확신값: 인용이 시작한 문장(시각 t)의 단어 중 인용에 걸친 단어들의 최저 확신값. 모르면 None.

    인용이 그 문장 글자에 그대로 있으면 그 자리의 단어만, 띄어쓰기가 달라 못 찾으면 문장 전체 단어의 최저값(보수적으로 낮게).
    왜 최저값: 숫자 대조의 판정 불가(구현기록 131)와 같이 "가장 의심스러운 단어"가 그 인용 전체를 믿을 수 있는지를 정한다
    """
    s = next((x for x in sents if x["start"] == t), None)
    if not s or not words:
        return None
    spans = crosscheck._word_spans(s["text"], crosscheck._sentence_words(s, words))
    i = s["text"].find((quote or "").strip())
    p = crosscheck._span_prob(spans, i, i + len(quote.strip())) if i >= 0 else None
    if p is None:
        ps = [x for _, _, x in spans if x is not None]
        p = min(ps) if ps else None
    return None if p is None else round(p, 3)


def _around(text, a, b, width=40):
    """숫자 앞뒤 width글자(문장 조각 — 슬라이드 글자는 줄이 짧아 한 줄 전체가 되는 일이 많음)."""
    return text[max(0, a - width):b + width].strip().replace("\n", " ")


def _best_evidence(msg, segs, idx):
    """메시지의 근거 조각: BM25 후보 TOP_K개 중 낱말 비율 ≥ EVIDENCE_MIN이고 메시지 숫자가 모두 있는 첫 조각. 없으면 None.

    숫자 확인은 messages.made_up_numbers(메시지 추출의 지어낸 숫자 거르기와 같은 규칙 — 범위 "3~4개월"의 앞 숫자, 어림 ±5%,
    값 1·100%·곳·개는 안 봄)로 한다: "하루 370통" 메시지가 "하루 300통" 조각을 근거로 잡지 않게.
    출력: (조각, 낱말 비율) 또는 (None, 가장 높은 비율)
    """
    if not segs:
        return None, None
    best = 0.0
    for i, _ in idx.top(msg, k=TOP_K):
        seg = segs[i]
        ov = search.overlap(msg, seg["text"])
        best = max(best, ov)
        if ov >= EVIDENCE_MIN and not made_up_numbers(msg, seg["text"]):
            return seg, round(ov, 2)
    return None, round(best, 2)


# 메시지와 같은 내용을 말한 문장으로 볼 낱말 비율 [설계값]: 숫자를 빼고 셈. 메시지 숫자 확인(llm._missing_numbers)이
# 인용 앞뒤 3문장(+창 밖이면 그 숫자 주변 낱말을 공유하는 발표 문장, 구현기록 197)에서 "같은 값을 말했나"를 보는 것과 달리 여기는 "어느 문장에서 그 숫자를 다르게 말했나"를 찾는 것이라 문장 하나 단위로 0.4
SAID_MIN = 0.4


def _message_numbers(text, pe, se, sents, i_sp, cross, check):
    """메시지 숫자마다 제안서·슬라이드에 있나, 발표에서는 어떻게 말했나.

    발화 쪽: 메시지와 낱말 비율 ≥ SAID_MIN인 전사 문장(BM25 후보 3개 + 메시지 판정 인용 문장)에서 같은 단위 숫자를 찾는다.
      같은 값이면 same=True, 다르면 same=False(“제안서 370통 / 발화 300통”). 그 자리에 숫자 대조 결과가 있으면 cross_kind
      (틀림·확인해 보세요 …)를 붙인다 — 숫자 대조는 문서 문장과 짝짓는 규칙이 달라(낱말이 가장 많이 겹친 문서 문장) 다른 문서 숫자와
      비교했을 수 있다(한빛시 "하루 300통" ↔ 제안서 744건으로 짝지음). 메시지 행은 메시지 숫자와 직접 맞대므로 이 칸이 더 정확하다
    출력: [{frag, value, unit, proposal, slides, speech: [{said, t, same, cross_kind}]}]
    """
    out = []
    mism = {(m["t"], m["said_value"], m["unit"]): m for m in (cross or {}).get("mismatches", [])}
    plain = re.sub(crosscheck.NUM_RE, " ", text)
    cand = []
    if i_sp is not None:
        cand = [sents[i] for i, _ in i_sp.top(text, k=3) if search.overlap(plain, re.sub(crosscheck.NUM_RE, " ", sents[i]["text"])) >= SAID_MIN]
    if check and check.get("t") is not None:
        cand = [s for s in sents if s["start"] == check["t"]] + cand
    seen = set()
    cand = [s for s in cand if not (s["start"] in seen or seen.add(s["start"]))]
    for v, unit, frag in crosscheck.numbers_in(text):
        x = {"value": v, "unit": unit}
        said = []
        for s in cand:
            ys = [y for y in numbers_with_context(s["text"]) if y["unit"] == unit]
            hit = [y for y in ys if abs(y["v"] - v) <= (abs(v) * crosscheck.APPROX_TOL if y["approx"] else 1e-6)]
            # 한 문장에 같은 단위 숫자가 여럿이면("칠 분에서 삼 분 안쪽으로") 같은 값이 하나라도 있으면 그것만 — 다른 숫자는 다른 값을 말한 것
            for y in (hit[:1] or ys):
                mm = mism.get((s["start"], y["v"], unit))
                said.append({"said": y["frag"], "t": s["start"], "same": bool(hit), "cross_kind": mm["kind"] if mm else None})
        out.append({"frag": frag, "value": v, "unit": unit,
                    "proposal": bool(pe) and _same_number(x, crosscheck.numbers_in(pe["text"])),
                    "slides": bool(se) and _same_number(x, crosscheck.numbers_in(se["text"])),
                    "speech": said[:3]})
    return out


def message_rows(project, sents, words, messages, cross, rfp_segs, prop_segs, parts):
    """꼭 전달할 메시지마다 네 축 한 행 (S11 상태 + 발화 판정 + 숫자 대조).

    출력 행: {id, text,
      evidence_status "confirmed"|"asserted"|"missing", evidence_label "확인됨"|"주장만"|"근거 없음", evidence_basis "제안서"|"RFP"|…,
      rfp/proposal: {quote, line, page, req_ids, overlap} 또는 None, slides: {slide, source "슬라이드"|"스크립트", quote, overlap} 또는 None,
      speech: {delivery "전달"|"부분"|"누락"|None(판정 안 함), quote, t, prob, reason},
      numbers: [{frag, value, unit, proposal: 있나, slides: 있나, speech: [{said, t, kind, doc_frag}]}],
      axes {rfp, proposal, slides, speech: 근거가 있나}, fill 0~1}
    상태 규칙: 제안서·RFP 근거(낱말 비율 ≥ 0.5 + 숫자 모두 있음) → confirmed, 아니면 슬라이드·스크립트 근거나 발화 전달 → asserted,
      아니면 missing. RFP 근거는 "RFP가 요구한 것을 그대로 말하는 메시지"(우리 약속이 아님)라 evidence_basis로 구분해 둔다
    """
    msgs = [m for m in (project or {}).get("messages", []) if (m.get("text") or "").strip()]
    if not msgs:
        return []
    i_rfp = search.BM25([s["text"] for s in rfp_segs]) if rfp_segs else None
    i_prop = search.BM25([s["text"] for s in prop_segs]) if prop_segs else None
    sl_segs = [{"text": p[k], "slide": p["n"] or None, "source": src} for p in parts
               for k, src in (("text", "슬라이드"), ("script", "스크립트")) if p[k].strip()]
    i_sl = search.BM25([s["text"] for s in sl_segs]) if sl_segs else None
    judged = {c["id"]: c for c in (messages or {}).get("checks", [])}
    i_sp = search.BM25([s["text"] for s in sents]) if sents else None
    rows = []
    for k, m in enumerate(msgs, 1):
        mid = m.get("id") or f"M{k}"
        text = m["text"].strip()
        pe, pov = _best_evidence(text, prop_segs, i_prop) if i_prop else (None, None)
        re_, rov = _best_evidence(text, rfp_segs, i_rfp) if i_rfp else (None, None)
        se, sov = _best_evidence(text, sl_segs, i_sl) if i_sl else (None, None)
        # 자동 추출 메시지는 근거 구절(quote)과 장(slide)을 이미 갖고 있다 → 그 구절이 장 글자에 있으면 그 장을 근거로
        if not se and m.get("quote") and m.get("slide") is not None:
            sp = next((p for p in parts if p["n"] == m["slide"]), None)
            if sp and quote_in(m["quote"], sp["text"] + " " + sp["script"]):
                se, sov = {"text": m["quote"], "slide": m["slide"] or None, "source": "슬라이드"}, None
        c = judged.get(mid)
        delivery = None
        if c:
            delivery = "전달" if c["pass"] else ("부분" if "일부만" in (c.get("rejected") or "") else "누락")
        speech = {"delivery": delivery, "quote": (c or {}).get("quote") or "", "t": (c or {}).get("t"), "prob": None,
                  "reason": (c or {}).get("rejected") or (c or {}).get("reason") or ""}
        if c and c.get("quote") and c.get("t") is not None and words:
            speech["prob"] = quote_prob(c["quote"], c["t"], sents, words)
        if pe or re_:
            status, label, basis = "confirmed", "확인됨", "제안서" if pe else "RFP"
        elif se or delivery in ("전달", "부분"):
            status, label, basis = "asserted", "주장만", (se or {}).get("source") or "발화"
        else:
            status, label, basis = "missing", "근거 없음", None
        nums = _message_numbers(text, pe, se, sents, i_sp, cross, c)
        ref = lambda seg, ov: None if not seg else {"quote": seg["text"][:160], "line": seg.get("line"), "page": seg.get("page"),
                                                     "req_ids": expand_ids(seg["text"]), "overlap": ov}
        axes = {"rfp": bool(re_), "proposal": bool(pe), "slides": bool(se), "speech": delivery in ("전달", "부분")}
        rows.append({"id": mid, "text": text, "evidence_status": status, "evidence_label": label, "evidence_basis": basis,
                     "rfp": ref(re_, rov), "proposal": ref(pe, pov),
                     "slides": None if not se else {"slide": se.get("slide"), "source": se.get("source"),
                                                    "quote": se["text"][:160], "overlap": sov},
                     "speech": speech, "numbers": nums, "axes": axes, "fill": round(sum(axes.values()) / 4, 2),
                     "best_overlap": {"rfp": rov, "proposal": pov, "slides": sov}})
    return rows
