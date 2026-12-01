"""쉼의 맥락 — 긴 침묵·문장 중간 멈춤이 '끊김'인지, 끝난 뒤·전환·처음부터 다시인지 (구현기록 180, 실험 179).

왜: 12/1 사람 채점에서 엔진의 '말이 끊겼어요'(LONG_SILENCE) 3곳 중 2곳이 '틀림'이었다. 녹화04 239~250초는
    "질문 받겠습니다" 뒤 처음부터 다시 시작한 것, 206초는 "마지막으로 …"로 넘어가기 전 쉼. 녹화01 212초 1.8초 멈춤도
    "마지막으로 요청드립니다" 앞이라 사람 '틀림'. 반대로 사람 '맞음' 4곳(녹화05 131초, 녹화06 55·174·178초)은 이야기 중간이었다.
방법: 쉼 바로 앞 문장(쉼 시작 0.3초 뒤까지 끝난 것)과 바로 뒤 문장(쉼 끝 0.3초 전부터 시작한 것)을 본다.
  - end 끝난 뒤: 앞 문장에 끝인사(CLOSING)
  - restart 처음부터 다시: 뒤 문장이 그 앞의 어떤 문장과 글자 비슷함 RESTART_SIM 넘음 (같은 말을 처음부터 다시)
  - transition 전환 쉼: 뒤 문장이 전환 말(TRANSITION)로 시작 — 다음 부분으로 넘어가며 숨 고르기
  - pause 그냥 쉼: 위가 아님 → 예전처럼 지적
  기준(낱말 목록·0.6)은 [설계값], 8곳 모두 사람 답과 일치(채점자 1명) — 다른 채점자로 다시 확인할 것.
"""
from difflib import SequenceMatcher

CLOSING = ("감사합니다", "질문 받", "질문 있으")
TRANSITION = ("마지막으로", "다음으로", "먼저", "첫째", "둘째", "셋째", "이어서", "정리하면", "요약하면", "그럼", "자,")
RESTART_SIM = 0.6


def classify(ev, sents):
    before = [s for s in sents if s["end"] <= ev["start"] + 0.3]
    after = [s for s in sents if s["start"] >= ev["end"] - 0.3]
    b = before[-1]["text"] if before else ""
    a = after[0]["text"].strip() if after else ""
    if any(c in b for c in CLOSING):
        return "end"
    if a and any(SequenceMatcher(None, a.replace(" ", ""), s["text"].replace(" ", "")).ratio() > RESTART_SIM for s in before[:-1]):
        return "restart"
    if a.startswith(TRANSITION):
        return "transition"
    return "pause"


def annotate(audio_ev, sents):
    """audio 사건 long_silences·hesitations에 context 칸을 붙인다(제자리). 문장이 없으면 그대로."""
    if not sents:
        return
    for key in ("long_silences", "hesitations"):
        for ev in audio_ev.get(key) or []:
            ev["context"] = classify(ev, sents)
