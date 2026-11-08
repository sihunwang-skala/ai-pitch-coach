"""소리로 비교하기: 받아 적기가 영어 용어를 한글 소리로 적어도("데이터 옵스", "AI 에이전트") 같은 말로 알아본다.

왜: Whisper는 "DataOps"를 "데이터 옵스", "AI Agent"를 "AI 에이전트"로 적는 일이 많다(실영상 9개, 구현기록 36).
    뜻은 맞는데 글자 비교로는 다르니, 용어 점검이 "안 썼다·다른 이름으로 불렀다"고 하고 메시지 판정의 낱말 겹침이 낮게 나왔다.
원칙: **전사문은 바꾸지 않는다.** 판정할 때 양쪽(용어·메시지와 전사문)을 한글 소리로 바꿔 비교만 한다 (진행기록 82, 구현기록 40).
쓰는 곳: crosscheck._used·_near(용어 점검), llm._overlap(메시지 낱말 겹침)
"""
import difflib
import re

# 자주 나오는 영어 낱말의 한글 소리. 없는 낱말은 대문자 약어면 알파벳으로 읽고, 아니면 그대로 둔다(억지로 읽지 않음)
WORDS = {
    "ops": "옵스", "agent": "에이전트", "agentic": "에이전틱", "data": "데이터", "security": "시큐리티", "lake": "레이크",
    "prompt": "프롬프트", "tool": "툴", "rule": "룰", "platform": "플랫폼", "open": "오픈", "cloud": "클라우드",
    "model": "모델", "portal": "포탈", "lab": "랩", "smart": "스마트", "service": "서비스", "system": "시스템",
    "chat": "챗", "bot": "봇", "learning": "러닝", "deep": "딥", "machine": "머신", "vision": "비전", "edge": "엣지",
    "zero": "제로", "trust": "트러스트", "hub": "허브", "center": "센터", "core": "코어", "suite": "스위트",
}
LETTERS = {"a": "에이", "b": "비", "c": "씨", "d": "디", "e": "이", "f": "에프", "g": "지", "h": "에이치", "i": "아이",
           "j": "제이", "k": "케이", "l": "엘", "m": "엠", "n": "엔", "o": "오", "p": "피", "q": "큐", "r": "알", "s": "에스",
           "t": "티", "u": "유", "v": "브이", "w": "더블유", "x": "엑스", "y": "와이", "z": "지"}
# 대문자 묶음 / 대문자로 시작하는 낱말 / 소문자 낱말 / 숫자 — "MLOps" → ML·Ops, "vGPU" → v·GPU, "LLMOps" → LLM·Ops
_PARTS = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


def read_word(token):
    """영어 낱말 하나를 한글 소리로. 예: MLOps → 엠엘옵스, AI → 에이아이, Agent → 에이전트, N2SF → 엔2에스에프"""
    if token.lower() in WORDS:
        return WORDS[token.lower()]
    out = []
    for p in _PARTS.findall(token):
        if p.isdigit():
            out.append(p)
        elif p.lower() in WORDS:
            out.append(WORDS[p.lower()])
        elif p.isupper() or len(p) == 1:
            out.append("".join(LETTERS[c] for c in p.lower()))
        else:
            out.append(p)  # 모르는 소문자 낱말은 그대로(잘못 읽으면 엉뚱한 낱말과 같아질 수 있어서)
    return "".join(out)


def read_english(text):
    """글 속 영어 낱말을 한글 소리로 바꾼다. 나머지 글자와 띄어쓰기는 그대로. 예: "AI Agent 플랫폼" → "에이아이 에이전트 플랫폼" """
    return re.sub(r"[A-Za-z][A-Za-z0-9]*", lambda m: read_word(m.group(0)), text or "")


def sound(text):
    """비교용 소리 글자: 영어를 한글 소리로 바꾼 뒤 한글·숫자만 남긴다(띄어쓰기·문장부호 제거)."""
    return re.sub(r"[^가-힣0-9]", "", read_english(text))


def jamo(s):
    """한글 음절을 자모로 푼다(초성·중성·종성). 소리가 비슷한 글자('옵'/'웁', '합'/'화')를 가깝게 비교하려고."""
    out = []
    for ch in s:
        c = ord(ch) - 0xAC00
        if 0 <= c < 11172:
            out += [chr(0x1100 + c // 588), chr(0x1161 + (c % 588) // 28)]
            if c % 28:
                out.append(chr(0x11A7 + c % 28))
        else:
            out.append(ch)
    return "".join(out)


# 같은 말로 볼 최소 자모 유사도 — 근거 기록 없음(설계값). 실영상 9개에서 맞게 말한 것은 잡고(데이터 옵스·AI 에이전트·통화 포탈),
# 다른 발표의 용어는 하나도 잡지 않는 값으로 골랐다 (구현기록 40). 용어 소리가 4글자 미만이면 우연히 맞기 쉬워 정확히 같아야 한다
SOUND_MIN = 0.85
SHORT = 4


def similar(a, b):
    """두 글이 소리로 얼마나 비슷한가(자모 단위, 0~1)."""
    return difflib.SequenceMatcher(None, jamo(a), jamo(b), autojunk=False).ratio()


def find(term, text, thr=SOUND_MIN):
    """글 안에서 용어와 소리가 비슷한 곳을 찾는다. 출력: (가장 높은 유사도, 그 부분의 소리 글자) — 못 찾으면 (0, "")

    용어 소리 길이 ±1음절 창을 밀며 비교한다. 짧은 용어(SHORT 미만)는 정확히 같을 때만.
    """
    t, w = sound(term), sound(text)
    if not t or not w:
        return 0.0, ""
    if t in w:
        return 1.0, t
    if len(t) < SHORT:
        return 0.0, ""
    best = (0.0, "")
    for size in (len(t) - 1, len(t), len(t) + 1):
        for i in range(0, max(1, len(w) - size + 1)):
            r = similar(t, w[i:i + size])
            if r > best[0]:
                best = (r, w[i:i + size])
    return best if best[0] >= thr else (0.0, "")


def same(a, b, thr=SOUND_MIN):
    """두 이름이 소리로 같은 말인가(예: "데이터 옵스" ↔ "DataOps", "AI 에이전트" ↔ "AI Agent")."""
    sa, sb = sound(a), sound(b)
    if not sa or not sb:
        return False
    if sa == sb:
        return True
    if min(len(sa), len(sb)) < SHORT:
        return False
    return similar(sa, sb) >= thr
