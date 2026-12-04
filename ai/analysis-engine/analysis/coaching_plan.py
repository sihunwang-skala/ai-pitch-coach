"""C9 쉼 코칭. 호출자는 해당 회차·메시지의 원문과 정렬된 단어만 전달한다."""
from bisect import bisect_right
import math
import re

from . import crosscheck


# 소수점과 단위·부호를 보존하고 문장 끝에서만 대사를 나눈다.
SENTENCE = re.compile(r".+?(?:[!?。]+|(?<!\d)\.+|\.(?!\d)|\n+|$)", re.DOTALL)
STAGE = re.compile(r"\[[^\]]*\]")  # 대본의 무대 지시("[손 들기]") — 말하지 않는 글자
ENDINGS = ("입니다", "합니다", "습니다", "있어요", "해요")
PARTICLES = re.compile(r"(?:에서|으로|까지|보다|에게|은|는|이|가|을|를|의|에)$")


def terms(text):
    result = set()
    for word in re.findall(r"[가-힣A-Za-z]{2,}", text.lower()):
        stem = PARTICLES.sub("", word)
        if len(stem) >= 2 and not stem.endswith(ENDINGS) and stem not in {"기준", "항목", "이번", "다음"}:
            result.add(stem)
    return result


def sentences(text):
    """대사 단위로 나눈 match 목록. 빈 줄만 있는 조각은 대사가 아니라 뺀다.

    왜: SENTENCE의 `\n+` 끝맺음 때문에 문단 사이 빈 줄("\n\n")이 따로 한 조각으로 잡혀, 문단을 빈 줄로 나눈 대본
        (팀 대본·백엔드 저장 형식)에서는 "이웃한 두 대사"가 늘 (대사, 빈 줄)이 되어 쉼 후보가 하나도 안 나왔다
        (12/4 W9 배포 시험: 한빛시 제안 #29 메시지 4개 모두 candidates []). observe_pause도 같은 나누기를 써서
        빈 줄이 낀 anchor를 세 조각으로 보고 보류했다
    """
    # 글자·숫자가 하나도 없는 조각(빈 줄, 대본의 끊어 읽기 표시 " //")도 대사가 아님 — 쉼을 "//" 앞에 권하지 않게
    # 무대 지시만 있는 줄("[손 들기]")도 말하는 글자가 없으니 대사가 아님 — 그 줄에서 인용이 끝나 관측이 보류되지 않게(#358 지원 님 리뷰 1)
    return [m for m in SENTENCE.finditer(text or "") if re.search(r"[가-힣A-Za-z0-9]", STAGE.sub("", m[0]))]


# [설계값] 메시지 문장으로 볼 최소 겹친 낱말 수(메시지·원문 공통 낱말이 이보다 적으면 그 수). 1이면 "한빛시"처럼 흔한 낱말 하나만 든
# 인사 문장도 메시지 문장이 되어 엉뚱한 곳에 쉼을 권함 → 2 (W9 한빛시 대본에서 메시지 문장은 3~4개 겹침)
MIN_SHARED_TERMS = 2


def pause_candidates(message_text, script_quote, source_quote):
    """추천은 원문 근거와 메시지에 걸친 인접 두 대사의 실제 부분 문자열만 인용한다.

    메시지 문장 = 메시지·원문 공통 낱말이 가장 많이 든 대사(MIN_SHARED_TERMS 이상). 그 문장과 **다음 대사**(마지막 대사면 앞 대사)
    사이를 쉼 자리로 고른다. 예전엔 이웃한 두 대사가 **모두** 메시지 낱말을 가져야 해서, 메시지를 한 문장에 담는 실제 대본에서는
    후보가 거의 안 나왔다(12/4 W9 배포 시험, 사용자 결정 B). 숫자 검사(대사의 숫자는 원문 안, 메시지 숫자와 겹침)는 그대로
    """
    common = terms(message_text) & terms(source_quote)
    if not common:
        return []
    need = min(MIN_SHARED_TERMS, len(common))
    source_numbers = {(v, u) for v, u, _ in crosscheck.numbers_in(source_quote)}
    message_numbers = {(v, u) for v, u, _ in crosscheck.numbers_in(message_text)}
    matches = sentences(script_quote)  # 빈 줄 조각은 빼고 이웃한 대사끼리 (W9 12/4)
    # 낱말은 말하는 부분으로만 센다 — 무대 지시("[한빛시 전산실 화면 가리키기]") 안 낱말로 메시지 문장이 되지 않게(#358 재리뷰 1)
    shared = [len(terms(STAGE.sub("", m[0])) & common) for m in matches]
    # ① 예전 규칙: 이웃한 두 대사가 모두 공통 낱말을 가짐(메시지가 두 문장에 걸친 경우) ② 메시지 문장(겹친 낱말이 많은 대사부터,
    #    같으면 앞 대사부터)과 다음 대사, 마지막이면 앞 대사
    pairs = [(i, i + 1) for i in range(len(matches) - 1) if shared[i] and shared[i + 1]]
    for i in sorted((i for i, n in enumerate(shared) if n >= need), key=lambda i: (-shared[i], i)):
        pairs += [(i, i + 1), (i - 1, i)]
    for a, b in pairs:
        if a < 0 or b >= len(matches):
            continue
        anchor = script_quote[matches[a].start():matches[b].end()].strip()
        # 숫자 검사는 메시지 낱말이 든 대사만(말하는 부분으로만). 이웃 대사의 다른 숫자("다음 두 달은")까지 원문에 있으라고 하면
        # 메시지 문장을 장 가운데 넣었을 때 후보가 0개가 됐다 — 장 끝이면 앞 대사와 짝지어 우연히 통과(12/4 QA 재현)
        spoken = " ".join(STAGE.sub("", matches[k][0]) for k in (a, b) if shared[k])
        numbers = {(v, u) for v, u, _ in crosscheck.numbers_in(spoken)}
        if not numbers.issubset(source_numbers):
            continue
        if message_numbers and numbers and not numbers.intersection(message_numbers):
            continue
        return [dict(kind="PAUSE", anchor_text=anchor,
                     instruction="첫 문장을 마친 뒤 0.5~1초 쉬고 다음 문장을 이어 말해 보세요.")]
    return []


def normalized(text):
    # ‘9.5%’와 ‘95%’를 구별하고, STT의 문장부호·띄어쓰기 차이는 허용한다.
    # 대본의 무대 지시("[손 들기]")·끊어 읽기 표시("/", "//")와 숫자 밖 쉼표는 말하지 않는 글자라 뺀다 — 남아 있으면 받아 적은 단어와
    # 정렬되지 않아 쉼 관측이 늘 보류됨(12/4 W9 한빛시 대본, 사용자 결정 B). 숫자 안 쉼표("1,200")는 남김
    # 슬래시는 끊어 읽기 표시만 뺀다. 숫자 사이("1/2", "12/4")는 수치라 남김 — 지우면 "1/2"와 "12"가 같은 발화로 정렬됨(#358 지원 님 리뷰 3)
    # "1 / 2"처럼 띄어 쓴 분수도 "1/2"로 붙여 같은 값으로 본다(띄어 쓴 슬래시를 끊어 읽기로 보고 지우면 "12"와 같아짐, #358 재리뷰 2)
    text = re.sub(r"(\d)\s*/\s*(?=\d)", r"\1/", STAGE.sub("", text))
    text = re.sub(r"(?<!\d)/|/(?!\d)", "", text)
    return re.sub(r"\s+|[!?。]|(?<!\d)\.|\.(?!\d)|(?<!\d),|,(?!\d)", "", text).casefold()


# [설계값] 받아 적은 말과 대사를 같은 자리로 볼 글자 유사도(difflib ratio). 받아쓰기는 고유명사·조사를 자주 틀려서
# ("한빛시 … 안의" → "한비씨 … 안에", 12/4 W9 배포 시험) 글자 그대로만 찾으면 실제 녹화에서 쉼 관측이 늘 보류됐다(사용자 결정 A).
# 0.85: 그 W9 문장(약 50자)은 0.9 이상, 핵심 낱말 하나가 바뀐 짧은 문장("미달→초과", 13자)은 0.85 미만으로 갈림.
# 숫자는 유사도와 따로 정확히 같아야 함(_NUMS) — "1/2"를 "12"로, "95%"를 "9.5%"로 말한 자리는 같은 대사로 보지 않음
MATCH_MIN = 0.85
MAX_SPAN = 1.4  # 한 대사에 맞춰 볼 받아쓰기 길이 상한(대사 글자 수의 배수)
_NUMS = re.compile(r"[-+−]?\d[\d,./]*%?")  # 부호도 값의 일부("-5%" ≠ "+5%", #376 지원 님 리뷰 2)


def _word_parts(words):
    """받아 적은 단어 → (정규화한 글자, 단어) 목록. 글자가 없는 단어(문장부호만)는 뺀다."""
    return [(part, w) for w in words or [] if (part := normalized(w.get("word") or ""))]


def line_spans(line, parts, number_pattern=_NUMS):
    """대사 하나와 비슷한 받아쓰기 구간 후보 [(유사도, 첫 단어, 끝 단어)] — 단어 경계에서만 자르고, 숫자는 정확히 같아야 함."""
    from difflib import SequenceMatcher
    want_nums = number_pattern.findall(line)
    out = []
    for i in range(len(parts)):
        text = ""
        for j in range(i, len(parts)):
            text += parts[j][0]
            if len(text) > MAX_SPAN * len(line):
                break
            if len(text) < len(line) / MAX_SPAN or number_pattern.findall(text) != want_nums:
                continue
            ratio = SequenceMatcher(None, text, line, autojunk=False).ratio()
            if ratio >= MATCH_MIN:
                out.append((ratio, i, j))
    return out


def _unique(candidates, span):
    """가장 비슷한 후보 하나. 그것과 겹치지 않는 다른 자리도 기준을 넘으면(같은 대사를 두 번 말함) None."""
    if not candidates:
        return None
    best = max(candidates, key=lambda c: (c[0], -c[1]))
    lo, hi = span(best)
    if any(span(c)[0] > hi or span(c)[1] < lo for c in candidates):
        return None
    return best


_VOLUME_NUMBERS = re.compile(r"[-+−]?\d[\d,./]*(?:" + crosscheck.UNIT_RE + r")?")


def _quantity_text(text):
    # 수와 단위를 같이 정규화한다(여섯 달 → 6개월, 구십오 퍼센트 → 95%).
    for value, unit, _, a, b in reversed(crosscheck._scan(text)):
        number = str(int(value)) if value.is_integer() else str(value)
        text = text[:a] + number + unit + text[b:]
    return normalized(text)


def _quantity_parts(words):
    """단위가 다음 단어에 붙어 있으면 수·단위의 원래 시작·끝을 한 덩어리로 보존한다."""
    tokens = [(w["word"].strip(), w) for w in words if (w.get("word") or "").strip()]
    starts = []
    offset = 0
    for text, _ in tokens:
        starts.append(offset)
        offset += len(text) + 1
    joined = " ".join(text for text, _ in tokens)
    # 수 표현의 안쪽에는 경계를 만들지 않는다. 예: ‘구십오 | 퍼센트’, ‘- | 5%’.
    inside = set()
    for _, _, _, a, b in crosscheck._scan(joined):
        sign = re.search(r"[-+−]\s*$", joined[:a])
        first = bisect_right(starts, sign.start() if sign else a) - 1
        last = bisect_right(starts, b - 1) - 1
        inside.update(range(first + 1, last + 1))
    parts = []
    begin = 0
    for i, (_, word) in enumerate(tokens):
        if i + 1 in inside:
            continue
        text = _quantity_text(joined[starts[begin]:starts[i] + len(tokens[i][0])])
        if text:
            parts.append((text, (tokens[begin][1].get("start"), word.get("end"))))
        begin = i + 1
    return parts


def volume_interval(anchor, words):
    """단어 시각·수치·단위와 0.85 유사도로 고른 유일한 대사 구간."""
    parts = _quantity_parts(words)
    line = _quantity_text(STAGE.sub("", anchor))
    if not line:
        return None
    best = _unique(line_spans(line, parts, _VOLUME_NUMBERS), lambda c: (c[1], c[2]))
    if best:
        start, end = parts[best[1]][1][0], parts[best[2]][1][1]
        if all(type(t) in (int, float) and math.isfinite(t) for t in (start, end)) and start < end:
            return start, end
    return None


def locate_line(line, parts):
    """대사 하나의 자리(첫 단어 번호) — 못 찾으면 None, 두 군데면 "many"."""
    found = line_spans(line, parts)
    if not found:
        return None
    best = _unique(found, lambda c: (c[1], c[2]))
    return "many" if best is None else best[1]


def _clean_boundary(parts, i1, j1, j2, lines):
    """두 대사(lines)를 붙인 글을 받아쓰기 단어 i1..j2에 맞췄을 때, 뒤 대사 첫 글자가 단어 j1+1의 첫 글자에 놓이나."""
    from difflib import SequenceMatcher
    window = "".join(p for p, _ in parts[i1:j2 + 1])
    edge = sum(len(p) for p, _ in parts[i1:j1 + 1])  # 받아쓰기에서 뒤 단어가 시작하는 자리
    target = "".join(lines)
    pivot = len(lines[0])  # 대사에서 뒤 대사가 시작하는 자리
    blocks = SequenceMatcher(None, window, target, autojunk=False).get_matching_blocks()
    at = next((a + pivot - b for a, b, n in blocks if b <= pivot < b + n), None)
    if at is None:  # 뒤 대사 첫 글자가 받아쓰기와 안 맞음 → 그다음 맞는 글자로
        nxt = next(((a, b) for a, b, n in blocks if n and b > pivot), None)
        at = None if nxt is None else nxt[0] - (nxt[1] - pivot)
    return at == edge


def locate_pair(anchor_text, words):
    """고른 두 대사(anchor_text)가 받아쓰기 words에서 붙어서 한 군데에만 나오면 그 구간의 (첫 단어, 끝 단어), 아니면 None.

    observe_pause와 같은 규칙(유사도·숫자·붙은 쌍·겹치지 않는 중복 보류·조각 안 경계 보류). 다시 말하기에서 원래 녹화의 비교
    구간을 고른 두 대사까지 넓힐 때 쓴다(#379 지원 님 리뷰)."""
    lines = [normalized(m[0]) for m in sentences(anchor_text)]
    if len(lines) != 2 or not all(lines):
        return None
    parts = _word_parts(words)
    first, second = line_spans(lines[0], parts), line_spans(lines[1], parts)
    pairs = [(r1 + r2, i1, j1, j2) for r1, i1, j1 in first for r2, i2, j2 in second if i2 == j1 + 1]
    best = _unique(pairs, lambda c: (c[1], c[3])) if pairs else None
    if best is None or not _clean_boundary(parts, best[1], best[2], best[3], lines):
        return None
    return parts[best[1]][1], parts[best[3]][1]


def observe_pause(plan, words):
    """선택 구간의 양쪽 대사가 유일하게 정렬되고 그 경계의 단어 시각이 있을 때만 판정한다.

    정렬은 글자 그대로가 아니라 MATCH_MIN 이상 비슷하면 같은 자리로 본다(받아쓰기 오류 허용, 숫자는 정확히). 두 대사는 붙어 있어야
    하고(앞 대사 끝 단어 바로 다음 단어에서 뒤 대사가 시작), 경계가 한 받아쓰기 단어 안에 있으면 잴 수 없다(두 대사 모두 기준 미달)."""
    if plan is None:
        return None

    def unavailable(reason):
        return dict(status="UNAVAILABLE", value=None, unit=None, reason=reason)

    lines = [normalized(m[0]) for m in sentences(plan.get("anchor_text"))]  # 대사 사이 빈 줄은 조각으로 세지 않음
    if plan.get("kind") != "PAUSE" or len(lines) != 2 or not all(lines):
        return unavailable("선택한 쉼의 두 대사를 확인할 수 없어요.")
    parts = _word_parts(words)
    first, second = line_spans(lines[0], parts), line_spans(lines[1], parts)
    pairs = [(r1 + r2, i1, j1, j2) for r1, i1, j1 in first for r2, i2, j2 in second if i2 == j1 + 1]
    if not pairs:
        if first and second:
            return unavailable("선택 대사의 시작이나 끝이 전사 단어와 일치하지 않아요.")
        return unavailable("이 구간에서 두 대사의 위치를 하나로 확인하기 어려워요.")
    best = _unique(pairs, lambda c: (c[1], c[3]))
    if best is None:
        return unavailable("이 구간에서 두 대사의 위치를 하나로 확인하기 어려워요.")
    # 경계가 한 받아쓰기 조각 안에 있으면("보관합니다. 이") 문장 사이 시각을 알 수 없음 — 비슷한 정도만 보면 짧은 '이'를 앞 대사의
    # 오차로 흡수해 '이' 뒤 간격을 쉼으로 잘못 잰다(#376 지원 님 리뷰 1). 두 대사를 붙인 글을 받아쓰기 구간에 맞춰 보고, 뒤 대사의
    # 첫 글자가 놓인 자리가 뒤 대사 첫 단어의 시작과 같을 때만 잰다
    if not _clean_boundary(parts, best[1], best[2], best[3], lines):
        return unavailable("선택 대사의 시작이나 끝이 전사 단어와 일치하지 않아요.")
    left, right = parts[best[2]][1], parts[best[2] + 1][1]
    a, b = left.get("end"), right.get("start")
    if not all(isinstance(t, (float, int)) and math.isfinite(t) for t in (a, b)) or b < a:
        return unavailable("선택 위치의 단어 사이 시각을 잴 수 없어요.")
    sec = round(b - a, 6)
    return dict(status="OBSERVED" if .5 <= sec <= 1.0 else "NOT_OBSERVED", value=sec, unit="s", reason=None)
