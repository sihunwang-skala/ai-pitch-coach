"""문장별 사전 코칭 — 고른 행동을 회차 리포트에 붙인다 (W-E8, 12/3 작업문서 C9·F14).

왜: 발표자가 리허설 전에 메시지마다 행동 하나(예: 한빛시 M1 "95% 이상"과 "미달 항목 확대 제외" 사이에 쉼)를 고르면,
    리포트에서 그 메시지의 목표와 실제 관측을 나란히 보여 줘야 한다(C9). 고른 목표는 회차에 고정된다 — 백엔드가 회차를 만들 때
    스냅샷을 timeline.coaching_plans로 넘기고, 다시 분석해도 그때 값을 쓴다(지금 고친 선택·대본으로 과거 회차를 바꾸지 않음).
무엇을:
  ① suggest: 메시지·그 장 대본·원문 근거 → 행동 후보. 이번 시연 범위는 PAUSE(지원 님 W-J8 coaching_plan.pause_candidates).
     원문 근거가 발표 건 문서(제안서·RFP·발표 자료)에 실제로 있어야 후보를 낸다 — 연결되지 않은 자료의 인용을 추측하지 않음
  ② attach: 분석이 끝난 리포트의 emphasis(메시지 구간, W-J1)에 selected_plan·plan_observation을 붙이고,
     report.coaching_outcomes[]에 고른 메시지마다 결과 한 줄(정렬 실패·메시지 누락이면 시각 null + 보류 사유).
     시각이 있는 emphasis 행을 꾸며 넣지 않는다(C9)
판정: 고른 행동과의 일치만(OBSERVED·NOT_OBSERVED·UNAVAILABLE). 점수·findings에는 넣지 않는다(F14: 미선택·건너뛰기 점수 영향 0)
"""
import re

from . import coaching_plan, crosscheck, delivery_actions, messages as M

KINDS = ("PAUSE", "VOLUME", "PITCH", "SLOWER", "GESTURE")
SEARCH_BEFORE, SEARCH_AFTER = 5.0, 20.0  # 쉼 관측 때 메시지 구간 앞뒤로 찾아볼 초 [설계값: 고른 두 대사가 메시지 문장 뒤로 이어질 수 있어 뒤를 넉넉히]


def _unavailable(reason):
    return {"status": "UNAVAILABLE", "value": None, "unit": None, "reason": reason}


def _plan(p):
    """timeline 스냅샷 한 줄 → 리포트에 넣을 선택 계획 {kind, instruction, anchor_text}. 모양이 틀리면 None."""
    if not isinstance(p, dict) or p.get("kind") not in KINDS or not str(p.get("message_id") or "").strip():
        return None
    return {"kind": p["kind"], "instruction": str(p.get("instruction") or "")[:300],
            "anchor_text": str(p.get("anchor_text") or "")[:600]}


def suggest(project, message_id, script_quote, source_quote):
    """행동 후보 [{kind, instruction, anchor_text}] — 근거가 없으면 [].

    project 발표 건, message_id 그 발표 건의 메시지 ID(W-E1 고정 ID), script_quote 그 장 대본(백엔드 판본),
    source_quote 그 메시지의 원문 근거(제안서·RFP·발표 자료 구절). 메시지가 발표 건에 없으면 None(→ 404).
    """
    msg = next((m for m in (project or {}).get("messages") or [] if m.get("id") == message_id), None)
    if msg is None:
        return None
    docs = "\n".join(str((project or {}).get(k) or "") for k in ("proposal_text", "rfp_text", "slides_text"))
    if not (source_quote or "").strip() or not M.quote_in(source_quote, docs) or not _numbers_kept(source_quote, docs):
        return []  # 등록된 원문에서 다시 찾을 수 없는 근거 → 추천하지 않음(C9)
    return coaching_plan.pause_candidates(msg.get("text") or "", script_quote or "", source_quote)


_RAW_NUM = re.compile(r"[-+−]?\d+(?:\.\d+)?\s*%?")


def _numbers_kept(quote, docs):
    """근거 구절의 숫자가 원문에 숫자·소수점·단위까지 그대로 있나. quote_in은 글자 비교라 소수점이 지워져
    원문 "9.5%"에 요청 "95%"가 통과했다(#342 지원 님 리뷰 1)."""
    strip = lambda t: re.sub(r"(?<=\d),(?=\d{3})", "", t or "")
    q, d = strip(quote), strip(docs)
    have = {(v, u) for v, u, _ in crosscheck.numbers_in(d)}
    if any((v, u) not in have for v, u, _ in crosscheck.numbers_in(q)):
        return False
    raw_d = {re.sub(r"\s+", "", x) for x in _RAW_NUM.findall(d)}
    return all(re.sub(r"\s+", "", x) in raw_d for x in _RAW_NUM.findall(q))


def _anchor_starts_in_row(plan, words, row):
    """고른 대사의 첫 문장이 이 메시지 구간(t0~t1)에서 시작하나. 못 찾거나 두 번 이상이면 None, 찾으면 True/False.
    뒤쪽 다른 구간에서 같은 두 대사를 찾아 그 쉼을 이 메시지에 붙이지 않게(#342 지원 님 리뷰 2)."""
    first = next((coaching_plan.normalized(m[0]) for m in coaching_plan.SENTENCE.finditer(plan.get("anchor_text") or "")
                  if coaching_plan.normalized(m[0])), "")
    if not first:
        return None
    speech, starts = "", []
    for w in words:
        part = coaching_plan.normalized(w["word"])
        starts.append((len(speech), w))
        speech += part
    at = speech.find(first)
    if at < 0 or speech.find(first, at + 1) >= 0:
        return None
    word = max((w for off, w in starts if off <= at), key=lambda w: w["start"], default=None)
    return word is not None and row["t0"] - 0.5 <= word["start"] <= row["t1"]


def _actual_quote(report, row):
    for s in report.get("transcript") or []:
        if abs(s["start"] - row["t0"]) < 0.05:
            return s.get("text") or ""
    return ""


def observe(plan, message_id, row, report):
    """고른 행동 하나의 관측. PAUSE는 메시지 구간 주변 단어로, 나머지는 W-J1 emphasis 행의 단서로(지원 님 W-J8)."""
    if row is None:
        return _unavailable("이 회차에서 이 메시지를 말한 구간을 찾지 못했어요.")
    if plan["kind"] == "PAUSE":
        words = [w for w in report.get("words") or []
                 if row["t0"] - SEARCH_BEFORE <= w["start"] <= row["t1"] + SEARCH_AFTER]
        where = _anchor_starts_in_row(plan, words, row)
        if where is None:
            return _unavailable("이 메시지 구간에서 고른 대사의 위치를 하나로 확인하기 어려워요.")
        if not where:
            return _unavailable("고른 대사가 이 메시지를 말한 구간에서 시작하지 않아 쉼을 이 메시지에 붙이지 않았어요.")
        return coaching_plan.observe_pause(plan, words)
    return delivery_actions.observe(plan, message_id, row, _actual_quote(report, row))


def attach(report, timeline):
    """timeline.coaching_plans(회차 스냅샷)를 리포트에 붙인다. 계획이 없으면 coaching_outcomes = [] (옛 회차·미선택)."""
    outcomes = []
    rows = report.get("emphasis") or []
    seen = set()
    for raw in (timeline or {}).get("coaching_plans") or []:
        plan = _plan(raw)
        if plan is None:
            continue
        mid = str(raw["message_id"])
        if mid in seen:  # 메시지 하나에 행동 하나(F14) — 같은 메시지가 두 번 오면 처음 것
            continue
        seen.add(mid)
        mine = [r for r in rows if r.get("message_id") == mid]
        obs = observe(plan, mid, mine[0] if mine else None, report)
        for r in mine:
            r["selected_plan"], r["plan_observation"] = plan, obs
        outcomes.append({"message_id": mid, "selected_plan": plan, "plan_observation": obs,
                         "t0": mine[0]["t0"] if mine else None, "t1": mine[0]["t1"] if mine else None})
    report["coaching_outcomes"] = outcomes
    return report
