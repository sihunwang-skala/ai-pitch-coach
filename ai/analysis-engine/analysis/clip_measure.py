"""부분 연습의 단어 시각으로 원래 회차와 새 음성을 같은 단위로 잰다."""
from . import audio


def sentence_boundaries(words):
    """0초를 포함한 모든 문장 경계. at·next_start는 입력 음원의 절대 초다."""
    boundaries = []
    phrase = []
    for left, right in zip(words, words[1:]):
        text = left["word"].strip()
        phrase.append(text)
        if not text.endswith((".", "?", "!", "다", "요", "까")):
            continue
        boundaries.append(dict(after_text=" ".join(phrase), at=left["end"],
                               next_start=right["start"],
                               sec=round(max(0., right["start"] - left["end"]), 6)))
        phrase = []
    return boundaries


def measure_words(words):
    """화면에 쓰는 쉼은 0.3초 이상. 비교할 경계의 유무는 sentence_boundaries로 확인한다."""
    seconds, _ = audio.speaking_time(words)
    count = sum(audio.syllables(token) for word in words for token in word["word"].split()
                if not audio.is_filler(token))
    pauses = [dict(after_text=b["after_text"], sec=b["sec"])
              for b in sentence_boundaries(words) if b["sec"] >= .3]
    return dict(rate_sps=round(count / seconds, 6) if seconds > 0 else None, pauses=pauses)


def measure_span(report, t0, t1):
    """시작 시각이 [t0, t1)에 든 단어만 같은 기준으로 측정한다."""
    words = [w for w in report.get("words") or [] if t0 <= w["start"] < t1]
    return measure_words(words)
