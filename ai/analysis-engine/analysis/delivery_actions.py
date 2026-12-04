"""C9 전달 행동 네 가지. 서버는 회차에 고정한 메시지·장표·대사를 전달한다."""
import math
import re
import unicodedata
from . import coaching_plan, crosscheck


ACTIONS = {
    "VOLUME": "이 문장을 주변 설명보다 조금 크게 말해 보세요.",
    "PITCH": "비교할 대목을 말할 때 목소리 높낮이에 변화를 줘 보세요.",
    "SLOWER": "이 조건을 설명할 때는 평소보다 천천히 말해 보세요.",
    "GESTURE": "두 값을 비교할 때 손을 움직여 차이를 보여 주세요.",
}
CHART = re.compile(r"그래프|차트|도표|비교표|(?<![가-힣])표(?:에서|의|를|에|는)?(?![가-힣])")
COMPARISON = re.compile(r"비교|대비|반면|차이|두\s*(?:값|열|항목)")
CLAUSE = re.compile(r".+?(?:[!?。]+|(?<!\d)\.+|\.(?!\d)|\n+|$)", re.DOTALL)


def canonical(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFC", text or "")).rstrip(".!?。").casefold()


def _amounts(text):
    """단위가 있는 수와 남은 수(부호·소수·분수 포함)를 모두 비교한다."""
    amounts = set()
    remainder = list(text)
    for value, unit, _, start, end in crosscheck._scan(text):
        # 분모만 단위와 함께 읽히는 경우에는 분수 전체를 그대로 비교한다.
        if text[:start].rstrip().endswith("/"):
            continue
        sign = re.search(r"([-+−])\s*$", text[:start])
        amounts.add((sign[1] if sign else "", value, unit))
        begin = sign.start() if sign else start
        remainder[begin:end] = " " * (end - begin)
    amounts.update(coaching_plan._NUMS.findall("".join(remainder)))
    return amounts


def volume_candidate(message, script, source):
    terms = coaching_plan.terms(message)
    allowed = _amounts(message) & _amounts(source)
    for match in coaching_plan.sentences(script):
        line = match[0].strip()
        spoken = coaching_plan.STAGE.sub("", line)
        amounts = _amounts(spoken)
        if amounts and amounts <= allowed and len(terms & coaching_plan.terms(spoken)) >= coaching_plan.MIN_SHARED_TERMS:
            return dict(kind="VOLUME", instruction=ACTIONS["VOLUME"], anchor_text=line)
    return None


def suggest(message_text, script, source):
    """시연 뒤 확장용. 세 자료에 같은 대사가 확인되는 문장에서 종류마다 첫 후보만 남긴다."""
    message = canonical(message_text)
    evidence = canonical(source)
    if not message or not evidence:
        return []
    volume = volume_candidate(message_text, script, source)
    candidates = {"VOLUME": volume} if volume else {}
    for match in CLAUSE.finditer(script or ""):
        line = match[0].strip()
        quote = canonical(line)
        if len(quote) < 4 or quote not in message or quote not in evidence:
            continue
        numbers = {(v, u) for v, u, _ in crosscheck.numbers_in(line)}
        if numbers and not all(numbers <= {(v, u) for v, u, _ in crosscheck.numbers_in(text)}
                               for text in (message_text, source)):
            continue
        kinds = []
        if numbers:
            kinds.append("SLOWER")
        if COMPARISON.search(line):
            kinds.append("PITCH")
            if CHART.search(source):
                kinds.append("GESTURE")
        for kind in kinds:
            candidates.setdefault(kind, dict(kind=kind, instruction=ACTIONS[kind], anchor_text=line))
    return list(candidates.values())


def observe(plan, message_id, row, actual_quote):
    """row는 W-J1 emphasis, actual_quote는 그 시각의 실제 문장이다. 선택된 행동만 반환한다."""
    if plan is None:
        return None

    anchor = canonical(plan.get("anchor_text"))
    if not anchor or anchor != canonical(actual_quote):
        return _missing("고른 대사와 실제 발화 구간이 일치하는지 확인할 수 없어요.")
    return observe_row(plan, message_id, row)


def _missing(reason):
    return dict(status="UNAVAILABLE", value=None, unit=None, reason=reason)


def observe_row(plan, message_id, row):
    """발화 위치가 확인된 행에서 선택한 행동의 실제 측정값을 읽는다."""
    if not message_id or not row or row.get("message_id") != message_id:
        return _missing("고른 메시지와 연결되는 영상 구간을 찾을 수 없어요.")
    kind = plan.get("kind")
    if kind == "GESTURE":
        value, unit = row.get("gesture"), None
        if not isinstance(value, bool):
            return _missing("해당 구간에서 손 움직임을 관측할 수 없어요.")
        matched = value
    elif kind in ("VOLUME", "PITCH", "SLOWER"):
        field, unit = {"VOLUME": ("loud_db_delta", "dB"), "PITCH": ("pitch_delta", "st"),
                       "SLOWER": ("rate_ratio", "ratio")}[kind]
        value = row.get(field)
        if type(value) not in (int, float) or not math.isfinite(value):
            return _missing("해당 구간과 비교할 음성 기준값이 부족해요.")
        if kind == "SLOWER":
            matched = value < 1
        else:
            cue = "loud" if kind == "VOLUME" else "pitch"
            matched = (row.get("cues") or {}).get(cue)
            if not isinstance(matched, bool):
                return _missing("해당 구간의 음성 단서를 판정할 수 없어요.")
    else:
        return _missing("이 함수가 관측할 수 있는 행동 종류가 아니에요.")
    return dict(status="OBSERVED" if matched else "NOT_OBSERVED", value=value, unit=unit, reason=None)
