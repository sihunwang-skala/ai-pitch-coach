"""소리로 비교하기: 받아 적기가 영어 용어를 한글 소리로 적어도("데이터 옵스", "AI 에이전트") 같은 말로 알아본다.

왜: Whisper는 "DataOps"를 "데이터 옵스", "AI Agent"를 "AI 에이전트"로 적는 일이 많다(실영상 9개, 구현기록 36).
    뜻은 맞는데 글자 비교로는 다르니, 용어 점검이 "안 썼다·다른 이름으로 불렀다"고 하고 메시지 판정의 낱말 겹침이 낮게 나왔다.
원칙: **전사문은 바꾸지 않는다.** 판정할 때 양쪽(용어·메시지와 전사문)을 한글 소리로 바꿔 비교만 한다 (진행기록 82, 구현기록 40).
쓰는 곳: crosscheck._used·_near(용어 점검), llm._overlap(메시지 낱말 겹침)
"""
from functools import lru_cache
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


# 비교할 때만 쓰는 구성 낱말. 이 표와 WORDS를 조합해 새 복합 용어의 발음을 만든다.
# read_word는 음절 수·말버릇 계산에도 쓰이므로 그 경로의 읽기는 유지한다.
_PART_READINGS = {**WORDS, "net": "넷", "work": "워크", "network": "네트워크",
                  "city": "시티", "web": "웹", "server": "서버", "flow": "플로", "sync": "싱크",
                  "cache": "캐시", "stack": "스택", "mesh": "메시"}
_DIGITS = ("제로", "원", "투", "쓰리", "포", "파이브", "식스", "세븐", "에이트", "나인")
_ENGLISH = re.compile(r"[A-Za-z][A-Za-z0-9]*")


@lru_cache(maxsize=2048)
def _comparison_word(token):
    # 한 자리 숫자가 든 약어를 발음으로 비교한다. 버전·연도 같은 여러 자리 수는 원형을 유지한다.
    if re.fullmatch(r"[A-Za-z]+[0-9][A-Za-z]+", token, re.ASCII):
        return "".join(_DIGITS[int(c)] if c.isdigit() else LETTERS[c.lower()] for c in token)
    result = []
    for part in _PARTS.findall(token):
        lower = part.lower()
        if lower in _PART_READINGS:
            result.append(_PART_READINGS[lower])
        elif part.isupper() or len(part) == 1 or part.isdigit():
            result.append(read_word(part))
        else:
            # 붙여 쓴 슬라이드 용어도 끝까지 분해될 때만 읽는다. 모르는 부분을 버리면
            # 다른 제품명에서도 '플랫폼' 같은 공통 어미만으로 일치할 수 있다.
            readings = {0: ""}
            for start in range(len(lower)):
                if start in readings:
                    for piece, reading in _PART_READINGS.items():
                        if lower.startswith(piece, start):
                            readings.setdefault(start + len(piece), readings[start] + reading)
            result.append(readings.get(len(lower), lower))
    return "".join(result)


def comparison_key(text):
    """용어·슬라이드 문구 대조용. 모르는 영문 철자와 숫자도 보존한다."""
    expanded = _ENGLISH.sub(lambda m: _comparison_word(m[0]), text or "")
    return re.sub(r"[^가-힣a-z0-9]", "", expanded.lower())


def _needs_exact_reading(text):
    for token in _ENGLISH.findall(text or ""):
        original = read_word(token)
        if _comparison_word(token) != original or re.search(r"[A-Za-z]", original):
            return True
    return False


# 발표에서 쓰는 N2SF의 짧은 읽기. '엔투비' 같은 별개 이름과 구분해 독립된 말이나 조사 앞에서만 허용한다.
_N2_SHORT = re.compile(r"(?<![가-힣A-Za-z0-9])엔\s*투(?:는|를|로|가|와|의|에서|입니다)?(?![가-힣A-Za-z0-9])")


def sound(text):
    """기존 읽기 기준의 비교 키. 읽기 미상의 제품명도 철자를 보존해 공통 접미사만 남지 않게 한다."""
    return re.sub(r"[^가-힣a-z0-9]", "", read_english(text).lower())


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
    if _needs_exact_reading(term):
        key, whole = comparison_key(term), comparison_key(text)
        if key and key in whole:
            return 1.0, key
        if term.strip().upper() == "N2SF" and _N2_SHORT.search(text):
            return 1.0, "엔투"
        # 기존 숫자 표기(예: 비2비)도 정확히 일치하면 인정한다.
        literal = sound(term)
        if literal and literal in sound(text):
            return 1.0, literal
        # 숫자 약어는 글자 하나만 달라도 다른 이름(B2B/B2C, N2SF 등)이다.
        if not re.fullmatch(r"[가-힣0-9]+", key) or re.search(r"\d", term):
            return 0.0, ""
        t, w = key, whole
    else:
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
    if _needs_exact_reading(a) or _needs_exact_reading(b):
        if comparison_key(a) == comparison_key(b):
            return True
        if a.strip().upper() == "N2SF" or b.strip().upper() == "N2SF":
            other = b if a.strip().upper() == "N2SF" else a
            return bool(_N2_SHORT.fullmatch(other.strip()))
        if sound(a) and sound(a) == sound(b):
            return True
        sa, sb = comparison_key(a), comparison_key(b)
        if re.search(r"[a-z]", sa + sb) or re.search(r"\d", a + b):
            return False
    else:
        sa, sb = sound(a), sound(b)
    if not sa or not sb:
        return False
    if sa == sb:
        return True
    if min(len(sa), len(sb)) < SHORT:
        return False
    return similar(sa, sb) >= thr
