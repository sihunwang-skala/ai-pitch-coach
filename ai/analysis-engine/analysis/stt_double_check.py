"""숫자와 공식 용어의 짧은 원음만 다른 빔 설정으로 다시 듣고 첫 전사에 확인 표시를 붙인다."""
from bisect import bisect_right
import os
import re

from . import audio, crosscheck, phonetic

# 목표 앞뒤의 이웃 발화도 디코딩하되, 비교에는 목표와 겹치는 단어만 쓴다.
# 비정상적으로 긴 단어 시각이 들어와 전체 영상을 다시 전사하는 것을 막는다.
CONTEXT_SEC = 3
MIN_WORD_PROB = 0.65  # 재청취 표시를 위한 보수적 설계값
MAX_TARGET_SEC = 8
MARK = "확인해 보세요"
TERM_END = (r"(?=(?:입니다|으로는|에서|으로|에게|까지|부터|에는|은|는|이|가|을|를|의|에|와|과|도|로|만)?"
            r"(?![가-힣A-Za-z0-9]))")
DIGITS = re.compile(r"(?<![A-Za-z0-9])[0-9]+(?:[,.][0-9]+)*(?![A-Za-z0-9])")

# 기존 문서 대조의 숫자 판정은 유지하고, 재전사에서는 '세 가지'도 단위가 있는 수로 비교한다.
KINDS = re.compile(
    rf"(?<![가-힣A-Za-z0-9.,])(?P<n>[0-9]+(?:,[0-9]{{3}})*|"
    rf"(?:{crosscheck.NATIVE_RE})(?:\s?(?:{crosscheck.NATIVE_RE}))?)\s*가지" + TERM_END
)


def enabled():
    return os.environ.get("STT_DOUBLE_CHECK") == "1"


def term_patterns(terms):
    patterns = []
    for term in dict.fromkeys(t.strip() for t in terms if t and t.strip()):
        forms = sorted({term, phonetic.read_english(term)})
        readings = ["\\s*".join(map(re.escape, re.sub(r"\s+", "", f))) for f in forms]
        # 고유명 앞 낱말의 일부나 영문 제품명의 접두부만 잡지 않는다. 한국어 조사는 허용한다.
        pattern = r"(?<![가-힣A-Za-z0-9])(?:" + "|".join(readings) + ")" + TERM_END
        patterns.append(re.compile(pattern, re.I))
    return patterns


def occurrences(text, patterns):
    """(문자 시작, 끝, 비교 키). 값·단위/공식 용어 표기가 같으면 같은 키를 쓴다."""
    occupied = []
    for pattern in patterns:
        for m in pattern.finditer(text):
            occupied.append(m.span())
            yield m.start(), m.end(), ("term", pattern.pattern)
    for value, unit, fragment, start, end in crosscheck._scan(text):
        if fragment.startswith("만") and start and "가" <= text[start-1] <= "힣":
            continue
        occupied.append((start, end))
        yield start, end, ("number", value, unit)
    for m in KINDS.finditer(text):
        n = m["n"].replace(" ", "").replace(",", "")
        value = int(n) if n.isdigit() else crosscheck.native_value(n)
        occupied.append(m.span())
        yield m.start(), m.end(), ("number", value, "가지")
    for m in DIGITS.finditer(text):
        if not any(a < m.end() and m.start() < b for a, b in occupied):
            yield m.start(), m.end(), ("digits", m[0].replace(",", ""))


def targets(words, patterns):
    offset = 0
    for sentence in audio.sentences(words):
        parts = [w["word"] for w in sentence]
        starts = []
        position = 0
        for part in parts:
            starts.append(position)
            position += len(part) + 1
        spans = set()
        for a, b, _ in occurrences(" ".join(parts), patterns):
            lo = offset + bisect_right(starts, a) - 1
            hi = offset + bisect_right(starts, b - 1) - 1
            spans.add((lo, hi))
        yield from sorted(spans)
        offset += len(sentence)


def reliable_key(second, start, end, patterns):
    """잘 들린 목표 하나만 비교한다. 긴 문장의 일부나 시간 정렬이 모호하면 보류한다."""
    tokens = [audio._norm_word(w["word"]) for w in second]
    # 반복 환각은 목표 시간 밖에도 펼쳐질 수 있어 문맥 전체에서 확인한다.
    for n in (1, 2, 3):
        if any(tokens[i:i+n] == tokens[i+n:i+2*n] == tokens[i+2*n:i+3*n]
               for i in range(len(tokens) - 3*n + 1)):
            return None
    selected = []
    for w in second:
        duration = w["end"] - w["start"]
        overlap = min(end, w["end"]) - max(start, w["start"])
        if duration > 0 and overlap > 0 and start <= audio._mid(w) < end:
            if overlap < duration / 2 or (w.get("prob") or 0) < MIN_WORD_PROB:
                return None
            selected.append(w)
    if not selected:
        return None
    covered = min(end, selected[-1]["end"]) - max(start, selected[0]["start"])
    if covered < (end - start) / 2:
        return None
    text = " ".join(w["word"] for w in selected)
    matches = list(occurrences(text, patterns))
    if len(matches) != 1:
        return None
    a, b, key = matches[0]
    # 무관한 말 속의 숫자 하나만 우연히 일치한 경우를 제외한다.
    if audio._norm_word(text[:a]) or not re.fullmatch(
        r"(?:입니다|에서|으로|까지|부터|은|는|이|가|을|를|의|에|와|과|도|로|만|쯤)?",
        audio._norm_word(text[b:])
    ):
        return None
    return key


def annotate(wav, words, terms, project, warnings):
    result = list(words)
    patterns = term_patterns(terms)
    for lo, hi in targets(words, patterns):
        start, end = words[lo]["start"], words[hi]["end"]
        if not 0 < end - start <= MAX_TARGET_SEC:
            continue
        left = max(0, start - CONTEXT_SEC)
        right = min(len(wav) / audio.SR, end + CONTEXT_SEC)
        try:
            second = audio.transcribe(wav[int(left * audio.SR):int(right * audio.SR)], offset=left,
                                      prompt=False, second_pass=True)
        except Exception as exc:
            # 같은 장비 오류가 모든 후보에서 되풀이되지 않도록 이 회차의 추가 확인을 종료한다.
            warnings.append(f"숫자·용어 재전사 중단 ({type(exc).__name__}). 남은 구간은 미확인입니다.")
            break
        original = " ".join(w["word"] for w in words[lo:hi + 1])
        expected = [key for _, _, key in occurrences(original, patterns)]
        observed = reliable_key(second, start, end, patterns)
        if (len(expected) == 1 and observed and observed[0] == expected[0][0]
                and observed != expected[0]):
            for i in range(lo, hi + 1):
                result[i] = dict(words[i], double_check=MARK)
    return result
