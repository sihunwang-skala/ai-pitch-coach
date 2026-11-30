"""숫자와 공식 용어의 짧은 원음만 다른 빔 설정으로 다시 듣고 첫 전사에 확인 표시를 붙인다."""
from bisect import bisect_right
import os
import re

from . import audio, crosscheck, phonetic

# [설계값] 앞뒤 무음은 최대 0.4초만 포함하고 이웃 단어 안으로 넘어가지 않는다.
# 비정상적으로 긴 단어 시각이 들어와 전체 영상을 다시 전사하는 것을 막는다.
PAD_SEC = 0.4
MAX_CLIP_SEC = 8
MARK = "확인해 보세요"
TERM_END = (r"(?=(?:입니다|으로는|에서|으로|에게|까지|부터|에는|은|는|이|가|을|를|의|에|와|과|도|로|만)?"
            r"(?![가-힣A-Za-z0-9]))")
DIGITS = re.compile(r"(?<![A-Za-z0-9])[0-9]+(?:[,.][0-9]+)*(?![A-Za-z0-9])")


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


def annotate(wav, words, terms, project, warnings):
    result = list(words)
    patterns = term_patterns(terms)
    prompt = audio.stt_prompt(project) if audio.STT_TERMS else None
    for lo, hi in targets(words, patterns):
        left = max(0, words[lo]["start"] - PAD_SEC)
        right = min(len(wav) / audio.SR, words[hi]["end"] + PAD_SEC)
        if lo:
            left = max(left, min(words[lo]["start"], words[lo - 1]["end"]))
        if hi + 1 < len(words):
            right = min(right, max(words[hi]["end"], words[hi + 1]["start"]))
        if not 0 < right - left <= MAX_CLIP_SEC:
            continue
        try:
            second = audio.transcribe(wav[int(left * audio.SR):int(right * audio.SR)], offset=left,
                                      prompt=prompt, second_pass=True)
        except Exception as exc:
            # 같은 장비 오류가 모든 후보에서 되풀이되지 않도록 이 회차의 추가 확인을 종료한다.
            warnings.append(f"숫자·용어 재전사 중단 ({type(exc).__name__}). 남은 구간은 미확인입니다.")
            break
        if not second:
            continue
        heard = " ".join(w["word"] for w in second)
        original = " ".join(w["word"] for w in words[lo:hi + 1])
        expected = [key for _, _, key in sorted(occurrences(original, patterns))]
        observed = [key for _, _, key in sorted(occurrences(heard, patterns))]
        if expected != observed:
            for i in range(lo, hi + 1):
                result[i] = dict(words[i], double_check=MARK)
    return result
