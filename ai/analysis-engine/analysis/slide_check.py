"""[J1] 화면에 떠 있던 장의 숫자를 실제 발화 및 제안서와 대조한다."""
import os
import re
from bisect import bisect_left
from dataclasses import dataclass
from itertools import accumulate
from math import isclose, isfinite
from unicodedata import normalize

from . import crosscheck as C
from . import strategy
from .messages import parse_slides_text

# 항목을 가릴 수 없는 시간·증감 표현은 근거 낱말에서 뺀다.
GENERIC = {"하루", "매일", "평균", "현재", "목표", "변화", "감소", "증가", "절감", "유입", "접수", "들어"}
TOPIC_ALIASES = {"통화": "전화"}
MIN_OCR_CONFIDENCE = 0.80  # 줄 단위 PaddleOCR 확신값. 숫자만 떨어져 있거나 읽기 불분명하면 보류.
MAX_RECHECK_FRAMES = 8  # 재확인은 숫자 근거를 읽지 못한 장에 한해 영상당 최대 8프레임.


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


def _claim(source, text, number, line=0):
    a, b, unit = number["a"], number["b"], number["unit"]
    topic = C.stems(C._num_window(text, a, b)) - GENERIC
    frag = number["frag"]
    if source != text:
        # 숫자 규칙은 NFC 사본의 위치를 준다. 원문 인용 안에서 정확히 같은 조각을 가리키도록
        # 양쪽을 공통 NFD 길이로 환산한다(한 어절 안에 조합형·완성형이 섞여도 됨).
        offsets = list(accumulate((len(normalize("NFD", c)) for c in source), initial=0))
        start = len(normalize("NFD", text[:a]))
        end = start + len(normalize("NFD", text[a:b]))
        frag = source[bisect_left(offsets, start):bisect_left(offsets, end)]
    return Claim(number["v"], unit, frag, source, line,
                 C._count_role(text, a, b) if unit == "건" else None,
                 C._is_total(text, a), number["approx"],
                 {TOPIC_ALIASES.get(word, word) for word in topic})


def _reference_claims(quote, line):
    text = normalize("NFC", quote)
    return [_claim(quote, text, n, line) for n in C._said_numbers(text) if not n["relative"]]


def _claims(text):
    # PDF 글꼴에서 공백 자리에 남은 제어 문자를 복원한다. 이전에 등록한 자료에도 적용된다.
    for line, row in enumerate(strategy._clean(text).splitlines(), 1):
        for quote in re.split(r"(?<=[.!?。])\s+", row.strip()):
            yield from _reference_claims(quote, line)


def _pick_reference(speech, claims):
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
    return best, tied


def _best_reference(speech, claims):
    best, tied = _pick_reference(speech, claims)
    return None if tied else best


def _windows(marks, duration, *, video_source=False):
    """실제로 남은 장 넘김만 사용한다. 미확인 장도 앞 구간을 끝내는 경계로 남긴다."""
    marks = sorted((m for m in marks if isfinite(m["t"]) and 0 <= m["t"] < duration), key=lambda m: m["t"])
    for i, mark in enumerate(marks):
        start = mark["t"]
        end = marks[i + 1]["t"] if i + 1 < len(marks) else duration
        page = mark.get("n")
        screen = None
        if video_source:
            page = mark.get("page")
            end = min(end, mark.get("end", end))
            screen = mark.get("screen_ocr")
            if not screen or not start <= screen["t"] < end:
                continue
        elif mark.get("source") == "video":
            continue  # 외부 타임라인이 보낸 OCR은 영상에서 직접 읽은 근거로 쓸 수 없다.
        if page and not mark.get("estimated") and end > start:
            yield page, start, end, screen


def _screen_reference(slide, screen):
    """같은 구간 프레임에서 항목과 값을 함께 읽은 줄을 가져온다."""
    lines = screen["lines"]
    claims = []
    for i, line in enumerate(lines):
        if line["confidence"] >= MIN_OCR_CONFIDENCE:
            claims.extend(_reference_claims(line["text"], i))
    claim, tied = _pick_reference(slide, claims)
    if not claim or tied:
        return None, tied
    if not isclose(claim.value, slide.value, rel_tol=0, abs_tol=1e-6):
        return None, True
    return {**claim.evidence(), "t": screen["t"], "confidence": round(lines[claim.line]["confidence"], 3)}, False


def _recheck_times(start, end, first_t):
    # 같은 장의 중간·뒤쪽에서 한 번씩 본다. 전환 시각 가까이를 피하고 첫 프레임을 다시 읽지 않는다.
    if end - start < 2:
        return ()
    times = (round(start + (end - start) * ratio, 2) for ratio in (0.5, 0.75))
    return tuple(t for t in times if start <= t < end and abs(t - first_t) >= 0.5)


def _resolve_rechecks(pending, reread):
    times = list(dict.fromkeys(t for _, _, _, samples in pending for t in samples))[:MAX_RECHECK_FRAMES]
    screens = reread(times) if times else {}
    for row, slide, mismatch, samples in pending:
        refs = [_screen_reference(slide, screens[t]) for t in samples if t in screens]
        if any(conflict for _, conflict in refs):
            continue
        if ref := next((ref for ref, _ in refs if ref is not None), None):
            yield {**row, "screen_ref": ref}, mismatch


def _timed_tokens(text, sentence, words):
    tokens = C._sentence_words(sentence, words)
    parts = list(re.finditer(r"\S+", text))
    if [m[0] for m in parts] != [normalize("NFC", word["word"].strip()) for word in tokens]:
        return []
    return [(m.start(), m.end(), word) for m, word in zip(parts, tokens)]


def check(project, sentences, words, marks, duration, *, video_source=False, reread=None):
    """합의된 슬라이드·제안서 값과 다른 발화만 기록한다. 판정 건수가 0이면 보류다."""
    project = project or {}
    if not (marks and words and project.get("proposal_text") and project.get("slides_text")):
        return None
    windows = list(_windows(marks, duration, video_source=video_source))
    if not windows:
        return None
    deck = {s["n"]: list(_claims(s["text"])) for s in parse_slides_text(project["slides_text"])}
    proposal = list(_claims(project["proposal_text"]))

    compared, findings, pending = 0, [], []
    for sentence in sentences:
        text = normalize("NFC", sentence["text"])
        numbers = C._said_numbers(text)
        if not numbers:
            continue
        # 숫자를 수식하는 말도 같은 장에 있을 때만 비교한다.
        window = next((window for window in windows
                       if window[1] <= sentence["start"] < sentence["end"] <= window[2]), None)
        if window is None:
            continue
        page, start, end, screen = window
        if not deck.get(page):
            continue
        tokens = _timed_tokens(text, sentence, words)
        for i, number in enumerate(numbers):
            spoken = _claim(sentence["text"], text, number)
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
            tolerance = abs(slide.value) * C.APPROX_TOL if (spoken.approx or slide.approx or doc.approx) else 1e-6
            mismatch = abs(spoken.value - slide.value) > tolerance
            screen_ref, conflict = _screen_reference(slide, screen) if screen is not None else (None, False)
            if conflict:
                continue
            row = {"slide": page, "t": spoken_tokens[0]["start"], "speech": spoken.evidence(),
                   "screen_ref": screen_ref, "slide_ref": slide.evidence(),
                   "proposal_ref": {**doc.evidence(), "line": doc.line}}
            if video_source and screen_ref is None:
                if reread is not None:
                    pending.append((row, slide, mismatch, _recheck_times(start, end, screen["t"])))
                continue
            compared += 1
            if mismatch:
                findings.append(row)
    if reread is not None:
        for row, mismatch in _resolve_rechecks(pending, reread):
            compared += 1
            if mismatch:
                findings.append(row)
    return {"compared": compared, "findings": sorted(findings, key=lambda row: row["t"])}
