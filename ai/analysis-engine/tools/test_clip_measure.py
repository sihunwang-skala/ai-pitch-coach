"""부분 녹음과 같은 원래 구간이 동일한 단어 측정 규칙을 쓴다."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import clip_measure as clip


def word(text, start, end):
    return dict(word=text, start=start, end=end)


for gap in [0, .1, .3, .6, 1.0]:
    words = [word("3개입니다.", 0, 1), word("다음", 1 + gap, 2 + gap)]
    measures = clip.measure_words(words)
    seconds = 2 if gap >= 1 else 2 + gap
    assert abs(measures["rate_sps"] - 7 / seconds) < .00001
    assert measures["pauses"] == ([dict(after_text="3개입니다.", sec=gap)] if gap >= .3 else [])
    assert clip.sentence_boundaries(words)[0]["sec"] == gap
    shifted = [dict(w, start=w["start"] + 15, end=w["end"] + 15) for w in words]
    report = dict(words=[word("밖", 0, 1)] + shifted + [word("끝", 18.1, 19)])
    assert clip.measure_span(report, 15, 18.1) == measures
assert clip.sentence_boundaries([word("같은", 0, 1), word("문장", 1.6, 2)]) == []
assert clip.measure_words([]) == {"rate_sps": None, "pauses": []}
assert clip.measure_words([word("음", 0, .5), word("세", .5, 1)])["rate_sps"] == 1
assert clip.measure_words([word("끝", 0, 0)])["rate_sps"] is None
assert clip.measure_words([word("맞나요", 0, 1), word("다음", 1.6, 2)])["pauses"] == [dict(after_text="맞나요", sec=.6)]
print("클립·원래 구간, 숫자·군말·쉼 경계 통과")
