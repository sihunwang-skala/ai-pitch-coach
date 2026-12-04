"""문장별 사전 코칭 — 고른 행동을 회차 리포트에 붙인다 (W-E8, 12/3 작업문서 C9·F14).

왜: 발표자가 리허설 전에 메시지마다 행동 하나(예: 한빛시 M1 "95% 이상"과 "미달 항목 확대 제외" 사이에 쉼)를 고르면,
    리포트에서 그 메시지의 목표와 실제 관측을 나란히 보여 줘야 한다(C9). 고른 목표는 회차에 고정된다 — 백엔드가 회차를 만들 때
    스냅샷을 timeline.coaching_plans로 넘기고, 다시 분석해도 그때 값을 쓴다(지금 고친 선택·대본으로 과거 회차를 바꾸지 않음).
무엇을:
  ① suggest: 메시지·그 장 대본·원문 근거 → 행동 후보. 대사 사이 쉼(PAUSE)과 문장 음량(VOLUME)을 제공한다.
     원문 근거가 발표 건 문서(제안서·RFP·발표 자료)에 실제로 있어야 후보를 낸다 — 연결되지 않은 자료의 인용을 추측하지 않음
  ② attach: 분석이 끝난 리포트의 emphasis(메시지 구간, W-J1)에 selected_plan·plan_observation을 붙이고,
     report.coaching_outcomes[]에 고른 메시지마다 결과 한 줄(정렬 실패·메시지 누락이면 시각 null + 보류 사유).
     시각이 있는 emphasis 행을 꾸며 넣지 않는다(C9)
판정: 고른 행동과의 일치만(OBSERVED·NOT_OBSERVED·UNAVAILABLE). 점수·findings에는 넣지 않는다(F14: 미선택·건너뛰기 점수 영향 0)
"""
import re
from unicodedata import normalize

from . import coaching_plan, crosscheck, delivery_actions, llm, meaning_guard, messages as M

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


_DOC_SENT = re.compile(r"(?<=[.?!。])\s+|\n+")


def pick_source(message_text, project):
    """메시지의 원문 근거 문장 — 발표 건에 등록된 문서(제안서 → RFP → 발표 자료)에서 메시지와 낱말이 가장 많이 겹치고
    메시지의 숫자(값·단위)를 모두 가진 문장. 없으면 None. 등록된 문서에서만 고르므로 지어낸 근거가 나오지 않는다(C9)."""
    want = coaching_plan.terms(message_text or "")
    nums = {(v, u) for v, u, _ in crosscheck.numbers_in(message_text or "")}
    # 메시지 숫자마다 바로 앞 지표 낱말(예 "정답률 95%" → 정답률). 원문에서도 같은 값이 같은 지표 뒤에 있어야 함(#342 재리뷰:
    # "정답률은 9.5%이고 만족도는 95%"의 95%는 만족도라 정답률 근거가 아님)
    metric_of = {(v, u): meaning_guard._metric(message_text, a) for v, u, _, a, _ in crosscheck._scan(message_text or "")}
    best, top = None, 0
    for key in ("proposal_text", "rfp_text", "slides_text"):
        for raw in _DOC_SENT.split(str((project or {}).get(key) or "")):
            sent = re.sub(r"^[\s\-•·*]+", "", raw).strip()
            if not sent or sent.startswith("[슬라이드"):
                continue
            common = len(coaching_plan.terms(sent) & want)
            if common <= top:
                continue
            if nums and not nums <= {(v, u) for v, u, _ in crosscheck.numbers_in(sent)}:
                continue
            if not _same_metrics(sent, metric_of):
                continue
            best, top = sent, common
    return best


def _same_metrics(sent, metric_of):
    """메시지 숫자의 지표 낱말이 원문 문장에서도 그 숫자 바로 앞 지표와 같은가. 메시지에 지표가 없는 숫자는 보지 않음.
    같은 값이 문장에 여러 번이면 하나라도 같은 지표 뒤에 있으면 됨. 지표를 특정할 수 없으면(원문 쪽 지표 없음) 고르지 않음."""
    for (v, u), metric in metric_of.items():
        if not metric:
            continue
        at = [_metric for vv, uu, _f, a, _b in crosscheck._scan(sent) if (vv, uu) == (v, u)
              for _metric in [meaning_guard._metric(sent, a)]]
        if metric not in at:
            return False
    return True


def suggest(project, message_id, script_text, source_quote=None, message_text=None):
    """행동 후보와 근거 인용 {candidates, source_quote, script_quote} — 근거가 없으면 candidates [].

    W-B8(#347) 계약: 백엔드는 그 장 대본 전체(script_text)를 보내고, 엔진이 원문 근거(source_quote)와 대본 인용(script_quote)을
    골라 돌려준다(작업문서 C9 "엔진은 candidates와 인용을 반환"). source_quote를 직접 보내면(예전 모양) 그 구절을 검사해서 쓴다.
    메시지가 발표 건에 없으면 None(→ 404).
    """
    msg = next((m for m in (project or {}).get("messages") or [] if m.get("id") == message_id), None)
    if msg is None:
        return None
    text = msg.get("text") or message_text or ""
    quote = source_quote if (source_quote or "").strip() else pick_source(text, project)
    empty = {"candidates": [], "source_quote": None, "script_quote": None}
    if not quote or not _grounded(quote, project):
        return empty  # 등록된 원문에서 다시 찾을 수 없는 근거 → 추천하지 않음(C9)
    candidates = coaching_plan.pause_candidates(text, script_text or "", quote)
    volume = delivery_actions.volume_candidate(text, script_text or "", quote)
    if volume:
        candidates.append(volume)
    return {"candidates": candidates, "source_quote": quote,
            "script_quote": candidates[0]["anchor_text"] if candidates else None}


_RAW_NUM = re.compile(r"[-+−]?\d+(?:\.\d+)?\s*%?")


def _nums(text):
    t = re.sub(r"(?<=\d),(?=\d{3})", "", text or "")
    return [(v, u) for v, u, _ in crosscheck.numbers_in(t)], [re.sub(r"\s+", "", x) for x in _RAW_NUM.findall(t)]


def _in_order(want, have):
    """want가 have 안에 순서대로 들어 있나(부분 수열)."""
    it = iter(have)
    return all(any(x == y for y in it) for x in want)


_KEEP = re.compile(r"[0-9A-Za-z가-힣]")  # llm.norm이 남기는 글자


def _passages(quote, doc):
    """인용이 문서에서 실제로 맞은 원문 범위들(띄어쓰기·문장부호 무시, llm.norm과 같은 규칙).
    출력: 원문 조각 목록 — 인용이 걸친 글자 범위만(앞뒤 문장·문단은 넣지 않음)."""
    want = llm.norm(quote)
    doc = normalize("NFC", doc or "")
    pos = [i for i, ch in enumerate(doc) if _KEEP.match(ch)]
    flat = "".join(doc[i] for i in pos)
    out, at = [], flat.find(want) if want else -1
    while at >= 0:
        a, b = pos[at], pos[at + len(want) - 1]
        while b + 1 < len(doc) and doc[b + 1] in "%％":  # 숫자 바로 뒤 %는 norm이 지우지만 단위라 범위에 넣음
            b += 1
        out.append(doc[a:b + 1])
        at = flat.find(want, at + 1)
    return out


def _grounded(quote, project):
    """근거 구절이 발표 건 문서에 그대로 있나 — 인용이 실제로 맞은 글자 범위 안에서 숫자·부호·단위를 순서대로 대조.

    #342 지원 님 리뷰: 문서 전체(1차)·문장 창(2차)에서 숫자를 모으면 앞·뒤 문단의 다른 지표("만족도 목표 95%")가
    "정답률 9.5%" 근거에 95%를 빌려 줬다. 이제 인용이 맞은 범위만 본다. 정확히 맞는 구절이 없으면 추천하지 않음(보류).
    """
    want_vu, want_raw = _nums(quote)
    for key in ("proposal_text", "rfp_text", "slides_text"):
        for passage in _passages(quote, str((project or {}).get(key) or "")):
            have_vu, have_raw = _nums(passage)
            if want_vu == have_vu and want_raw == have_raw:
                return True
    return False


def _anchor_starts_in_row(plan, words, row):
    """고른 두 대사 중 하나가 이 메시지 구간(t0~t1)에서 시작하나. 두 대사 모두 못 찾거나 두 번 이상 나오면 None, 찾으면 True/False.
    뒤쪽 다른 구간에서 같은 두 대사를 찾아 그 쉼을 이 메시지에 붙이지 않게(#342 지원 님 리뷰 2).
    두 대사 중 하나만 보면 되는 이유: 메시지 문장이 마지막 대사면 추천이 (앞 대사, 메시지 문장)으로 묶어서 첫 대사는 메시지 구간
    앞에서 시작함(#358 지원 님 리뷰 2). 메시지 구간은 메시지 문장의 구간이라 두 대사 중 메시지 쪽이 그 안에 있으면 됨.
    자리 찾기는 observe_pause와 같은 coaching_plan.locate_line(받아쓰기 오류 허용, 숫자는 정확히 — 12/4 W9)"""
    lines = [coaching_plan.normalized(m[0]) for m in coaching_plan.sentences(plan.get("anchor_text"))]
    lines = [line for line in lines if line]
    if not lines:
        return None
    parts = coaching_plan._word_parts(words)
    found = False
    for line in lines:
        at = coaching_plan.locate_line(line, parts)
        if at is None or at == "many":
            continue  # 못 찾았거나 두 군데 → 이 대사로는 위치를 정하지 않음
        found = True
        start = parts[at][1].get("start")
        if isinstance(start, (int, float)) and row["t0"] - 0.5 <= start <= row["t1"]:
            return True
    return False if found else None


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
        if plan["kind"] == "VOLUME":
            interval = coaching_plan.volume_interval(plan["anchor_text"], report.get("words") or []) if mine else None
            mine = [r for r in mine if interval and r["t0"] < interval[1] and interval[0] < r["t1"]]
            if len(mine) != 1:
                obs = _unavailable("고른 문장의 발화 구간을 하나로 확인할 수 없어요.")
                mine = []
            else:
                obs = delivery_actions.observe_row(plan, mid, mine[0])
        else:
            obs = observe(plan, mid, mine[0] if mine else None, report)
        for r in mine:
            r["selected_plan"], r["plan_observation"] = plan, obs
        outcomes.append({"message_id": mid, "selected_plan": plan, "plan_observation": obs,
                         "t0": mine[0]["t0"] if mine else None, "t1": mine[0]["t1"] if mine else None})
    report["coaching_outcomes"] = outcomes
    return report
