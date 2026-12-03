"""C9 쉼 코칭. 호출자는 해당 회차·메시지의 원문과 정렬된 단어만 전달한다."""
import math
import re

from . import crosscheck


# 소수점과 단위·부호를 보존하고 문장 끝에서만 대사를 나눈다.
SENTENCE = re.compile(r".+?(?:[!?。]+|(?<!\d)\.+|\.(?!\d)|\n+|$)", re.DOTALL)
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
    return [m for m in SENTENCE.finditer(text or "") if m[0].strip()]


def pause_candidates(message_text, script_quote, source_quote):
    """추천은 원문 근거와 메시지에 걸친 인접 두 대사의 실제 부분 문자열만 인용한다."""
    common = terms(message_text) & terms(source_quote)
    if not common:
        return []
    source_numbers = {(v, u) for v, u, _ in crosscheck.numbers_in(source_quote)}
    message_numbers = {(v, u) for v, u, _ in crosscheck.numbers_in(message_text)}
    matches = sentences(script_quote)  # 빈 줄 조각은 빼고 이웃한 대사끼리 (W9 12/4)
    for first, second in zip(matches, matches[1:]):
        if not (terms(first[0]) & common and terms(second[0]) & common):
            continue
        anchor = script_quote[first.start():second.end()].strip()
        numbers = {(v, u) for v, u, _ in crosscheck.numbers_in(anchor)}
        if not numbers.issubset(source_numbers):
            continue
        if message_numbers and numbers and not numbers.intersection(message_numbers):
            continue
        return [dict(kind="PAUSE", anchor_text=anchor,
                     instruction="첫 문장을 마친 뒤 0.5~1초 쉬고 다음 문장을 이어 말해 보세요.")]
    return []


def normalized(text):
    # ‘9.5%’와 ‘95%’를 구별하고, STT의 문장부호·띄어쓰기 차이는 허용한다.
    return re.sub(r"\s+|[!?。]|(?<!\d)\.|\.(?!\d)", "", text).casefold()


def observe_pause(plan, words):
    """선택 구간의 양쪽 대사가 유일하게 정렬되고 그 경계의 단어 시각이 있을 때만 판정한다."""
    if plan is None:
        return None

    def unavailable(reason):
        return dict(status="UNAVAILABLE", value=None, unit=None, reason=reason)

    lines = [normalized(m[0]) for m in sentences(plan.get("anchor_text"))]  # 대사 사이 빈 줄은 조각으로 세지 않음
    if plan.get("kind") != "PAUSE" or len(lines) != 2 or not all(lines):
        return unavailable("선택한 쉼의 두 대사를 확인할 수 없어요.")
    # 경계가 한 STT 단어 안에 있으면 실제 쉼을 잴 수 없다.
    spans = []
    parts = []
    offset = 0
    for word in words or []:
        part = normalized(word["word"])
        if part:
            spans.append((offset, word))
            parts.append(part)
            offset += len(part)
    speech = "".join(parts)
    target = "".join(lines)
    start = speech.find(target)
    if start < 0 or speech.find(target, start + 1) >= 0:
        return unavailable("이 구간에서 두 대사의 위치를 하나로 확인하기 어려워요.")
    edges = {offset for offset, _ in spans} | {len(speech)}
    if start not in edges or start + len(target) not in edges:
        return unavailable("선택 대사의 시작이나 끝이 전사 단어와 일치하지 않아요.")
    pivot = start + len(lines[0])
    for (_, left), (right_offset, right) in zip(spans, spans[1:]):
        if right_offset == pivot:
            a, b = left.get("end"), right.get("start")
            if not all(isinstance(t, (float, int)) and math.isfinite(t) for t in (a, b)) or b < a:
                break
            sec = round(b - a, 6)
            return dict(status="OBSERVED" if .5 <= sec <= 1.0 else "NOT_OBSERVED",
                        value=sec, unit="s", reason=None)
    return unavailable("선택 위치의 단어 사이 시각을 잴 수 없어요.")
