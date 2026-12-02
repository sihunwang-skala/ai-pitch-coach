"""[J1] 화면에 떠 있던 장의 숫자를 실제 발화 및 제안서와 대조한다."""
import os
import re
from dataclasses import dataclass
from math import isclose, isfinite

from . import crosscheck as C
from .messages import parse_slides_text

# 항목을 가릴 수 없는 시간·증감 표현은 근거 낱말에서 뺀다.
GENERIC = {"하루", "매일", "평균", "현재", "목표", "변화", "감소", "증가", "절감", "유입", "접수", "들어"}
TOPIC_ALIASES = {"통화": "전화"}


@dataclass(frozen=True)
class Claim:
    value: float
    unit: str
    frag: str
    quote: str
    line: int
    role: str | None
    total: bool
    approx: bool
    topic: set[str]

    def evidence(self):
        return {"value": self.value, "unit": self.unit, "frag": self.frag, "quote": self.quote}


def enabled():
    return os.environ.get("SLIDE_NUMBER_CHECK") == "1"


def _claim(text, number, line=0):
    a, b, unit = number["a"], number["b"], number["unit"]
    topic = C.stems(C._num_window(text, a, b)) - GENERIC
    return Claim(number["v"], unit, number["frag"], text, line,
                 C._count_role(text, a, b) if unit == "건" else None,
                 C._is_total(text, a), number["approx"],
                 {TOPIC_ALIASES.get(word, word) for word in topic})


def _claims(text):
    for line, row in enumerate(text.splitlines(), 1):
        for quote in re.split(r"(?<=[.!?。])\s+", row.strip()):
            for number in C._said_numbers(quote):
                if not number["relative"]:
                    yield _claim(quote, number, line)


def _best_reference(speech, claims):
    """값을 보지 않고 항목을 고른다. 가장 잘 맞는 항목에서 값이 갈리면 보류한다."""
    best, rank, tied = None, 0, False
    for claim in claims:
        if claim.unit != speech.unit or claim.role != speech.role or claim.total != speech.total:
            continue
        overlap = len(claim.topic & speech.topic)
        if overlap < (1 if speech.role else C.STRONG_WIN):
            continue
        if overlap > rank:
            best, rank, tied = claim, overlap, False
        elif overlap == rank and not isclose(claim.value, best.value, rel_tol=0, abs_tol=1e-6):
            tied = True
    return None if tied else best


def _windows(marks, duration):
    """실제로 남은 장 넘김만 사용한다. 미확인 장도 앞 구간을 끝내는 경계로 남긴다."""
    marks = sorted((m for m in marks if isfinite(m["t"]) and 0 <= m["t"] < duration), key=lambda m: m["t"])
    for i, mark in enumerate(marks):
        start = mark["t"]
        end = marks[i + 1]["t"] if i + 1 < len(marks) else duration
        page = mark.get("n")
        if mark.get("source") == "video":
            page = mark.get("page")
            end = min(end, mark.get("end", end))
        if page and not mark.get("estimated") and end > start:
            yield page, start, end


def _timed_tokens(sentence, words):
    text = sentence["text"]
    tokens = C._sentence_words(sentence, words)
    parts = list(re.finditer(r"\S+", text))
    if [m[0] for m in parts] != [word["word"].strip() for word in tokens]:
        return []
    return [(m.start(), m.end(), word) for m, word in zip(parts, tokens)]


def check(project, sentences, words, marks, duration):
    """합의된 슬라이드·제안서 값과 다른 발화만 기록한다. 판정 건수가 0이면 보류다."""
    project = project or {}
    if not (marks and words and project.get("proposal_text") and project.get("slides_text")):
        return None
    windows = list(_windows(marks, duration))
    if not windows:
        return None
    deck = {s["n"]: list(_claims(s["text"])) for s in parse_slides_text(project["slides_text"])}
    proposal = list(_claims(project["proposal_text"]))

    compared, findings = 0, []
    for sentence in sentences:
        numbers = C._said_numbers(sentence["text"])
        if not numbers:
            continue
        # 숫자를 수식하는 말도 같은 장에 있을 때만 비교한다.
        page = next((page for page, start, end in windows
                     if start <= sentence["start"] < sentence["end"] <= end), None)
        if page not in deck or not deck[page]:
            continue
        tokens = _timed_tokens(sentence, words)
        for i, number in enumerate(numbers):
            text = sentence["text"]
            spoken = _claim(text, number)
            spoken_tokens = [w for a, b, w in tokens if a < number["b"] and b > number["a"]]
            if number["relative"] or not spoken_tokens or C._correction(text, numbers, i) or C._odd_unit(text, number):
                continue
            if any(w.get("prob") is None or w["prob"] < C.LOW_PROB for w in spoken_tokens):
                continue
            slide = _best_reference(spoken, deck[page])
            doc = _best_reference(spoken, proposal)
            if not slide or not doc or not isclose(slide.value, doc.value, rel_tol=0, abs_tol=1e-6):
                continue
            if C._sound_alike_value(spoken.value, slide.value):
                continue
            compared += 1
            tolerance = abs(slide.value) * C.APPROX_TOL if (spoken.approx or slide.approx or doc.approx) else 1e-6
            if abs(spoken.value - slide.value) > tolerance:
                findings.append({"slide": page, "t": spoken_tokens[0]["start"], "speech": spoken.evidence(),
                                 "slide_ref": slide.evidence(), "proposal_ref": {**doc.evidence(), "line": doc.line}})
    return {"compared": compared, "findings": findings}
