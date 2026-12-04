"""발표에서 말한 내용을 문서(제안서·RFP)와 맞대 본다.

1. 숫자 점검 (검토 N4): 말한 숫자와 문서의 같은 항목 숫자가 다르면 표시한다.
   - 제안서와 다름 → "틀림" (우리 문서와 말이 다름: 발표자 실수)
   - RFP와 다름 → "질문 나올 수 있음" (발주처 요구와 다름: 일부러 다르게 제안했을 수도 있으니 근거를 준비)
   규칙 코드로만 한다: 단위가 같고, 숫자 주변 낱말이 겹치는 문서 문장을 같은 항목으로 본다. 같은 값이 하나라도 있으면 맞는 것으로 친다.
   - 보류 (11/30, 구현기록 130·131): 받아 적기 오류로 보이면 "확인해 보세요", 바로 고쳐 말했으면 "고쳐 말함 — 확인해 보세요",
     확신값도 낮으면 "판정 불가 — 사람 확인". 섞인 표기("3백 통"·"2만 7천 명"·"일 점 오 배"·"20인") 읽기는 구현기록 129
2. 용어 점검 (검토 E4): RFP의 공식 용어를 발표에서 썼는지, 같은 대상을 다른 이름으로 불렀는지 (LLM + 인용 대조).

"우리 문서"(proposal_text 자리): 제안서가 없으면 pipeline이 발표 자료 글자 + 스크립트를 넘긴다 (구현기록 31).
관련 기록: 구현기록 5(한국어 숫자 읽기), 7(엉뚱한 문장과 짝짓기), 9(용어 점검 시간 초과), 10·10-2(받아쓰기 오타를 다른 이름으로 잡음)
알려진 한계: 영어 용어를 소리대로 받아 적으면("Security Lake" → "시큐리티 레이크") 다른 이름으로 잡힌다 (실영상테스트 10절)
"""
import re

from . import llm, phonetic

# ── 한국어 숫자 읽기 ─────────────────────────────────────────
SINO = {"영": 0, "공": 0, "일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "륙": 6, "칠": 7, "팔": 8, "구": 9}
SMALL = {"십": 10, "백": 100, "천": 1000}
BIG = {"만": 10 ** 4, "억": 10 ** 8, "조": 10 ** 12}
NATIVE = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "석": 3, "네": 4, "넷": 4, "다섯": 5, "여섯": 6,
          "일곱": 7, "여덟": 8, "아홉": 9, "열": 10, "스무": 20, "스물": 20, "서른": 30, "마흔": 40, "쉰": 50}
UNITS = {"%": "%", "퍼센트": "%", "프로": "%", "개월": "개월", "달": "개월", "명": "명", "통": "건", "분": "분",
         "시간": "시간", "일": "일", "년": "년", "건": "건", "개": "개", "원": "원", "배": "배", "초": "초", "곳": "곳",
         "주": "주", "회": "회", "번": "회", "대": "대", "점": "점", "페이지": "쪽", "쪽": "쪽", "TPS": "TPS",
         "인": "명"}
# 인 → 명 (구현기록 129, T4 ①): 제안서 표의 "20인 이상"·"상담원 20인"은 사람 수. '인'은 "확인·백인·오인식"처럼 낱말 속에도
# 흔해서 아라비아 숫자 바로 뒤("20인")일 때만 단위로 본다(_scan에서 한자어·고유어 수 + 인은 버림)
# 통 → 건: 전화 "1200통"과 문서 표 "1,200건"은 같은 것을 센 말. 따로 두면 같은 값을 못 찾고 같은 줄의 다른 숫자
# (370통)와 비교해 "틀림"을 냈다(11/27 녹화 6편 오탐 6건, 구현기록 114)
UNIT_RE = "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))
SINO_RE = "[영공일이삼사오육륙칠팔구십백천만억조]+"
NATIVE_RE = "|".join(sorted(NATIVE, key=len, reverse=True))


def sino_value(s):
    """한자어 수 글자를 숫자로 바꾼다. 예: "천이백" → 1200, "육십이" → 62, "삼만" → 30000.
    십·백·천은 앞 숫자가 없으면 1로 본다("십" = 10).
    아라비아 숫자가 섞여도 된다: 이어진 숫자를 한 수로 본다 — "3백" → 300, "천 2백" → 1200, "2만 7천" → 27000
    (빈칸은 건너뜀, 구현기록 129)"""
    total, section, num = 0, 0, 0
    for tok in re.findall(r"\d+|\S", s):
        ch = tok
        if tok.isdigit():
            num = int(tok)
        elif ch in SINO:
            num = SINO[ch]
        elif ch in SMALL:
            section += (num or 1) * SMALL[ch]
            num = 0
        elif ch in BIG:
            total += (section + num or 1) * BIG[ch]
            section, num = 0, 0
    return total + section + num


def _mix_ok(s):
    """섞인 표기의 자릿수 순서가 맞나. 한 만 단위 안에서는 천 → 백 → 십 차례로 작아져야 하고, 만·억·조는 커지면 안 된다.
    예: "천 2백" O, "2만 7천" O, "천만" O(천 다음 만은 묶음을 끝냄), "백 천" X, "만 억" X (구현기록 129)"""
    small, big = 10 ** 5, 10 ** 13
    for ch in re.sub(r"[\d\s영공일이삼사오육륙칠팔구]", "", s):
        if ch in SMALL:
            if SMALL[ch] >= small:
                return False
            small = SMALL[ch]
        else:
            if BIG[ch] >= big:
                return False
            big, small = BIG[ch], 10 ** 5
    return True


def sino_read(n):
    """정수를 한자어 수 읽기로: 300 → "삼백", 1200 → "천이백", 16000 → "만육천". 소리 비교(_sound_alike_value)에 쓴다.
    십·백·천·만 앞의 1은 읽지 않는다(말할 때 "일천"이 아니라 "천"). 0이나 정수가 아니면 ""."""
    if n != int(n) or n <= 0 or n >= 10 ** 16:
        return ""
    n, digits, out = int(n), "영일이삼사오육칠팔구", ""
    for bi, bch in ((3, "조"), (2, "억"), (1, "만"), (0, "")):
        part = n // (10 ** (4 * bi)) % 10000
        if not part:
            continue
        seg = ""
        for k, kch in ((3, "천"), (2, "백"), (1, "십"), (0, "")):
            d = part // (10 ** k) % 10
            if d:
                seg += ("" if (d == 1 and kch) else digits[d]) + kch
        out += ("" if (seg == "일" and bch) else seg) + bch
    return out


def native_value(s):
    """고유어 수를 숫자로 바꾼다. 예: "여섯" → 6, "스물셋" → 23. 표에 없는 말이면 None."""
    m = re.match(rf"({NATIVE_RE})({NATIVE_RE})?$", s)
    if not m:
        return None
    return NATIVE[m.group(1)] + (NATIVE[m.group(2)] if m.group(2) else 0)


# 섞인 표기·띄어 쓴 큰 수 (구현기록 129, T4 ①): Whisper는 "삼백 통"을 "3백 통", "천이백"을 "천 2백", "이만 칠천"을
# "2만 7천"으로 적을 때가 있다. 예전 규칙은 아라비아 숫자 뒤에 만·억·천만 받고 한자어 수는 붙어 있어야만 이어 읽어서
# "3백 통" → 100, "2만 7천 명" → 7000, "만 육천 명" → 6000으로 읽었다(앞 조각을 버리고 단위 바로 앞 조각만 읽음).
# 방법: 조각 = (아라비아 숫자 | 한자어 한 자리 수)? + 자릿수 글자(십·백·천·만·억·조). 조각끼리 빈칸 한 개까지 허용해 이어 읽고
#       맨 끝에 자릿수 없는 한 자리 수(천이백"오")를 붙일 수 있다. 값은 sino_value가 아라비아 숫자도 한 '수'로 받아 계산한다
# 막는 것: ① 한자어 글자로 시작하면 앞 글자가 한글이 아니어야 한다 — "이것만 3천 명"의 조사 '만'을 1만으로 이어 읽지 않게
#          ② 자릿수 순서가 맞아야 한다(_mix_ok: 천 → 백 → 십, 만 → 억 거꾸로 같은 것은 버림)
#          ③ 자릿수 글자가 최소 하나 있어야 한다(한 글자 "이"·"오" 같은 일반 낱말은 예전 규칙 그대로 건너뜀)
_D1 = r"(?:\d+|[영공일이삼사오육륙칠팔구])"
MIX_RE = rf"(?:(?<![가-힣])|(?=\d)){_D1}?[십백천만억조](?:\s?{_D1}?[십백천만억조])*{_D1}?"

# '숫자 + 단위' 찾기: ⓪ 섞인 표기(위 MIX_RE, 맨 앞에 둬서 먼저 시도) ① 아라비아 숫자(1,200·3.5, 뒤에 만·억·천 가능, "370여 통"의 '여'도 — 어림으로 봄, 구현기록 114) ② 한자어 수(삼 점 오 처럼 소수 가능) ③ 고유어 수
# 단위가 붙은 숫자만 잡는다(단위 없는 숫자는 무엇을 센 것인지 몰라 비교할 수 없음)
NUM_RE = re.compile(
    rf"(?P<mix>{MIX_RE})\s*(?P<myeo>여\s*)?(?P<u0>{UNIT_RE})"
    rf"|(?P<dig>\d[\d,]*(?:\.\d+)?)\s*(?P<big>[만억천]?)\s*(?P<yeo>여\s*)?(?P<u1>{UNIT_RE})"
    rf"|(?P<sino>{SINO_RE})(?:\s*점\s*(?P<frac>[영공일이삼사오육칠팔구]+))?\s*(?P<u2>{UNIT_RE})"
    rf"|(?P<nat>(?:{NATIVE_RE})(?:\s?(?:{NATIVE_RE}))?)\s*(?P<u3>{UNIT_RE})")


# 어림수 앞 글자: "수십 번"·"몇백 명"은 정해진 값이 아니다. 예전엔 '십 번'만 떼어 10회로 읽어 문서의 "두 번"과
# 비교함(11/27 녹화 6편 오탐 7건, 구현기록 114)
VAGUE_BEFORE = ("수", "몇")
# 사람을 세는 "분": "상담사 2분"은 2명. 고유어 수("두 분")는 원래 사람으로 봤지만 아라비아 숫자는 시간으로 읽어
# "대기 7분"과 비교함(오탐 2건, 구현기록 114). 바로 앞 낱말이 사람을 가리킬 때만 사람으로 바꾼다(나머지 "2분"은 시간)
PERSON_WORDS = ("상담사", "상담원", "직원", "담당자", "공무원", "위원", "선생님", "교사", "어르신", "사람", "인력", "관리자")
# 어림 표시: 앞에 "약·대략·거의", 뒤에 "가량·정도·여·남짓". 말한 값이 문서 값의 ±5% 안이면 맞은 것으로 친다
# (예: "약 60%" ↔ 문서 62%, 차이 3.2%). 5%는 근거 기록 없음 — 어림으로 말하는 반올림 폭(60↔62, 1200↔1,180)을 덮을 만큼
APPROX_BEFORE = ("약", "대략", "거의", "대충")
# "여"는 뒤에 한글이 붙지 않을 때만("300통 여" X, "6개월 여정"·"120명 여러분" 아님). "50여 명"은 NUM_RE의 yeo로 따로 잡는다 (PR #111 리뷰 4)
APPROX_AFTER = re.compile(r"^\s*(가량|정도|여(?![가-힣])|남짓|쯤)")
APPROX_TOL = 0.05
# 상대 기간: "다음 두 달", "마지막 두 달"은 일정표의 누적 월(3~4개월, 5~6개월)과 같은 값이 될 수 없다 → 비교하지 않는다
# (11/27 녹화 6편 오탐 7건, 구현기록 114). "앞으로 6개월"·"여섯 달 안에"는 약속한 기간이라 그대로 비교한다
RELATIVE_BEFORE = ("다음", "마지막", "남은", "나머지", "그다음", "이어서", "그다음에")


def _prev_word(text, start):
    """start 앞의 낱말 하나(조사 떼지 않음). 없으면 ""."""
    w = text[:start].split()
    return w[-1] if w else ""


def _said_numbers(text):
    """말한 숫자 목록을 자리·어림·상대 기간 표시와 함께 dict로: [{v, unit, frag, approx, relative, a, b}].
    a·b는 문장 안 시작·끝 자리 — check_numbers가 바로 이어 말한 숫자(고쳐 말함)와 단어 확신값을 찾을 때 쓴다 (구현기록 130)."""
    out = []
    for v, unit, frag, a, b in _scan(text):
        prev = _prev_word(text, a)
        # 어림 표시: 앞 "약", 뒤 "정도", 숫자 바로 뒤 '여'("370여 통", "3백여 명" — 섞인 표기도, 구현기록 129). "백여섯"의 '여'는 아님
        approx = prev in APPROX_BEFORE or bool(APPROX_AFTER.match(text[b:])) or bool(re.search(r"[\d십백천만억조]\s*여(?!섯|덟)", frag))
        relative = unit == "개월" and prev in RELATIVE_BEFORE
        out.append({"v": v, "unit": unit, "frag": frag, "approx": approx, "relative": relative, "a": a, "b": b})
    return out


def numbers_at(text):
    """numbers_in과 같은 규칙으로 찾되 자리와 어림 표시까지: [(값, 단위, 원문 조각, 어림인가, 상대 기간인가)].
    (출력 모양은 예전 그대로. check_numbers는 자리까지 있는 _said_numbers를 쓴다)"""
    return [(x["v"], x["unit"], x["frag"], x["approx"], x["relative"]) for x in _said_numbers(text)]


def numbers_in(text):
    """문장 속 '숫자 + 단위' 목록 [(값, 단위, 원문 조각)]. 규칙은 _scan 설명."""
    return [(v, u, f) for v, u, f, _, _ in _scan(text)]


def _scan(text):
    """문장 속 '숫자 + 단위' 목록: [(값, 단위, 원문 조각)].

    예: "하루 평균 천이백 통" → [(1200.0, "통", "천이백 통")], "6개월" → [(6.0, "개월", "6개월")]
    단위는 UNITS 표로 통일한다(퍼센트·프로 → %, 달 → 개월, 번 → 회)
    규칙 (구현기록 5·7):
    - 한 글자 한자어 수(영·공·이·사·오·일·구)는 건너뛴다. '운영 시간'의 '영', '이 분야'를 숫자로 읽지 않으려고. 대신 진짜 "이 분"(2분)도 놓친다
    - 고유어 수 + "분"은 사람("두 분")으로 본다
    출력 칸 끝 두 개는 원문에서의 시작·끝 자리(numbers_at이 앞뒤 낱말을 볼 때 씀)
    - 어림수("수십 번", "몇백 명")는 건너뛴다 / 사람 낱말 뒤 "N분"은 사람(명)으로 본다 (구현기록 114)
    """
    out = []
    for m in NUM_RE.finditer(text):
        # "수십 번"·"몇백 명"·띄어 쓴 "몇 백 명"·"수 십 번" — 정해진 값이 아님. 한자어 수(sino)가 십·백·천·만으로 시작할 때만:
        # 아라비아 숫자("점수90점")는 sino가 없어 건너뛰지 않는다 (PR #111 리뷰 2: 예전 `(sino or "")[:1] in ...`은 ""라 늘 참이었음)
        # 앞 낱말까지 보는 이유: Whisper가 "몇 백"·"수 십"으로 띄어 적을 때가 있다 (PR #111 리뷰 3)
        sino = m.group("sino") or m.group("mix")  # 섞인 표기("백 2십")도 어림수 앞 글자 규칙을 똑같이 받는다
        vague = m.start() > 0 and (text[m.start() - 1] in VAGUE_BEFORE or _prev_word(text, m.start()) in VAGUE_BEFORE)
        if vague and sino and sino[0] in "십백천만":
            continue
        if m.group("mix"):
            # 섞인 표기·띄어 쓴 큰 수 (구현기록 129). 자릿수 순서가 틀리면 숫자로 읽지 않는다(_mix_ok)
            if not _mix_ok(m.group("mix")):
                continue
            v = float(sino_value(m.group("mix")))
            unit = m.group("u0")
        elif m.group("dig"):
            v = float(m.group("dig").replace(",", ""))
            v *= {"만": 1e4, "억": 1e8, "천": 1e3}.get(m.group("big"), 1)
            unit = m.group("u1")
        elif m.group("sino"):
            s = m.group("sino")
            # 소수점이 붙으면("일 점 오 배" = 1.5배) 한 글자여도 숫자다 — "일 점 오"를 일반 낱말로 볼 일이 없음 (구현기록 129, T4 ①)
            if (len(s) == 1 and s in "영공이사오일구" and not m.group("frac")
                    and not (s in "일이삼사오" and m.group("u2") in ("년", "개월"))):
                # "일 년"·"이 년"은 기간으로 읽는다(메시지 숫자 확인에서 "일 년 동안 남겨 둡니다"를 놓침, 구현기록 114)
                continue  # '운영 시간'의 '영', '이 분야', '사 일' 같은 일반 낱말과 헷갈리는 한 글자 (진짜 '이 분'도 놓친다)
            v = float(sino_value(s))
            if m.group("frac"):
                v += float("0." + "".join(str(SINO[c]) for c in m.group("frac")))
            unit = m.group("u2")
        else:
            v = native_value(m.group("nat").replace(" ", ""))
            unit = m.group("u3")
            if v is None:
                continue
            if unit == "분":  # 고유어 수 + 분은 사람("두 분")이다. 시간은 한자어 수("이 분")로 읽는다
                unit = "명"
        if unit == "인" and not m.group("dig"):
            continue  # '인'은 "20인"처럼 아라비아 숫자 뒤일 때만 단위 ("백인"·"삼인방"은 사람 수로 안 읽음, 구현기록 129)
        if unit == "번" and text[m.end():m.end() + 1] == "지":
            # "40-50번지"·"123번지"는 주소 — 횟수(회)로 읽지 않는다. 읽었더니 대본을 줄이며 주소를 빼면
            # 뜻 검사가 "빠짐: 50번"으로 'AI로 고치기'를 거절했다 (12/4 인서 님)
            continue
        if unit == "분" and _prev_word(text, m.start()).startswith(PERSON_WORDS):
            unit = "명"  # "상담사 2분의 검토 시간" — 사람 2명
        out.append((v, UNITS[unit], m.group(0), m.start(), m.end()))
    return out


# 낱말 끝 조사(은·는·을·를…)를 떼서 같은 낱말끼리 비교한다. STOP은 겹쳐도 같은 항목의 증거가 아닌 흔한 말
JOSA = re.compile(r"(으로|에서|에게|까지|부터|이나|이라|입니다|합니다|은|는|이|가|을|를|의|에|로|과|와|도|만|을)$")
STOP = {"그리고", "그래서", "저희", "우리", "있습니다", "합니다", "하겠습니다", "있는", "하는", "됩니다", "약", "평균"}


def stems(text):
    """문장의 낱말 앞 2글자 집합 (숫자·조사·흔한 말·단위 낱말 빼고). "같은 항목을 말하나"를 볼 때 쓴다.
    예: "하루 평균 천이백 통을 처리합니다" → {"하루", "처리"}
    llm.py의 메시지 전달 낱말 겹침(30%)도 이 함수로 잰다 (구현기록 8)."""
    toks = re.findall(r"[가-힣A-Za-z]{2,}", re.sub(NUM_RE, " ", text))
    out = set()
    for t in toks:
        t = JOSA.sub("", t)
        if len(t) >= 2 and t not in STOP and t not in UNITS and t[:2] not in UNITS:
            out.add(t[:2])  # 단위 낱말('시간', '개월')은 겹쳐도 같은 항목이라는 증거가 아니다
    return out


def doc_sentences(text, source):
    """문서를 문장(마침표·줄바꿈 기준)으로 나누고, 숫자+단위가 있는 문장만 남긴다.
    출력: [{"text": 문장, "source": "제안서"/"RFP"}]"""
    parts = re.split(r"(?<=[.!?。])\s+|\n+", text or "")
    return [{"text": p.strip(), "source": source} for p in parts if p.strip() and numbers_in(p)]


# ── 숫자 판정 상태 (구현기록 130 = T4 ②③, 구현기록 131 = T8) ─────────────────
# 예전에는 문서와 값이 다르면 무조건 "틀림"(제안서)·"질문 나올 수 있음"(RFP) 둘 중 하나였다. 11/27 녹화 6편에서 남은 오탐
# 4건은 발표자 실수가 아니었다: 받아 적기 오류 "300개와" → "300개월" 2건, 발표자가 바로 고쳐 말한 "2시간 24시간"·
# "2분이 2시간씩" 2건(구현기록 114). 이런 것을 확신 있게 "틀림"으로 내면 리포트 전체를 믿지 못하게 된다 → 보류 상태를 둔다
ST_WRONG = "틀림"                          # 제안서(우리 문서)와 다름 — 발표자 실수
ST_RFP = "질문 나올 수 있음"                 # RFP와 다름 — 일부러 다르게 제안했을 수도
ST_CHECK = "확인해 보세요"                   # 숫자 상식 검사·소리 비교에 걸림: 받아 적기 오류일 수 있음 (T4 ②)
ST_CORRECTED = "고쳐 말함 — 확인해 보세요"    # 같은 문장에서 바로 뒤 같은 종류 숫자로 고친 앞 값 (T4 ③). 고친 뒤 값은 문서와 그대로 대조 (구현기록 167)
ST_UNSURE = "판정 불가 — 사람 확인"          # 받아 적기 확신값도 낮고 상식·소리 검사도 걸림: 엔진이 판정하지 않음 (T8)
SURE_STATUSES = (ST_WRONG, ST_RFP)          # 확정 판정. 질문 재료(pipeline.coach_materials·qa)에는 이 둘만 넣는다 (구현기록 131)

# [설계값] 받아 적기 확신값(words[].prob) 기준 0.70. 근거: Whisper 단어 확신값으로 오류를 가려낸 연구(CHI 2025)에서
# 기준 0.70일 때 정밀도 0.48·재현율 0.54 — 표시한 것의 절반은 실제로 맞는 단어라 단독으로는 "틀림/맞음"을 못 가린다.
# 그래서 이 값만으로는 상태를 바꾸지 않고, 상식 검사·소리 비교가 함께 걸릴 때만 "판정 불가"로 둔다(설계 문서 T3·T8).
# 우리 자료의 값은 정답 전사(T1)로 다시 맞춘다. 11/27 녹화06은 확신값 0.70 미만 단어가 2.4%
LOW_PROB = 0.70

# 숫자 상식 검사 ① (T4 ②): 셈 대상 낱말 뒤에 기간 단위가 오면 이상하다 — "질문 300개월", "문서 50년".
# 11/27 녹화06에서 "질문 300개와 근거 문서"가 "질문 300개월 근거 문서"로 적힘(확신값 0.735·0.953 — 확신값만으론 못 잡음).
# 낱말 목록은 우리 데모·녹화 대본(한빛시 콜센터)에 나온 셈 대상에서 출발한 [설계값]. 시간·분은 "전화 3분"(통화 길이)처럼
# 정상일 수 있어 넣지 않고 개월·년만 본다
COUNT_NOUNS = ("질문", "문의", "문서", "자료", "전화", "민원", "항목", "사례", "답변", "기능", "화면", "직원", "상담사",
               "상담원", "부서", "건수", "데이터", "페이지", "문항", "시나리오", "서비스")
ODD_AFTER_COUNT = ("개월", "년")
# 이상한 단위를 낼 때 "원래 이 단위였을 수 있음" 힌트 (받아 적기가 헷갈리는 소리: 개와 ↔ 개월)
UNIT_SOUND_HINT = {"개월": "개"}
# 고쳐 말함 (T4 ③): 두 숫자 사이가 빈칸·쉼표나 짧은 조사("2분이 2시간씩"의 '이')·"아니(라)"뿐이면 바로 이어 말한 것으로 본다
CORRECTION_GAP = re.compile(r"^[\s,.…·]*(?:이|가|은|는|아니|아니고|아니라|아니요|말고)?[\s,.…·]*$")
# 기간 단위 크기 차례. "2분이 2시간"처럼 작은 단위 → 큰 단위로 이어 말하면 고친 것, "1년 6개월"·"2시간 30분"처럼
# 큰 → 작은 차례면 한 값을 나눠 말한 것(고쳐 말함 아님)
DURATION_RANK = {"초": 0, "분": 1, "시간": 2, "일": 3, "주": 4, "개월": 5, "년": 6}


def _word_spans(text, words):
    """문장 글자 속 단어마다 (시작, 끝, 확신값). pipeline이 문장을 단어를 빈칸으로 이어 만들므로 차례대로 찾는다.
    words가 없거나(SRT로 다시 분석, 시험) 못 찾으면 빈 목록 → 확신값을 모르는 숫자는 "판정 불가"가 되지 않는다."""
    spans, cur = [], 0
    for w in words or []:
        tok = (w.get("word") or "").strip()
        i = text.find(tok, cur) if tok else -1
        if i < 0:
            continue
        spans.append((i, i + len(tok), w.get("prob")))
        cur = i + len(tok)
    return spans


def _sentence_words(s, words):
    """문장 시각 안의 단어들 (pipeline의 A.sentences가 묶은 단어와 같은 것). 0.01초 여유는 반올림 차이."""
    end = s.get("end", s["start"])
    return [w for w in words or [] if w["start"] >= s["start"] - 0.01 and w["end"] <= end + 0.01]


def _span_prob(spans, a, b):
    """글자 자리 [a, b)에 걸친 단어들의 확신값 중 가장 낮은 값. 확신값이 하나도 없으면 None."""
    ps = [p for x, y, p in spans if x < b and y > a and p is not None]
    return min(ps) if ps else None


def _odd_unit(text, x):
    """숫자 상식 검사: 셈 대상 낱말 바로 뒤에 기간 단위("질문과 300개월")면 이유 문장, 아니면 None (T4 ②, 구현기록 130)."""
    noun = JOSA.sub("", _prev_word(text, x["a"]))
    if x["unit"] in ODD_AFTER_COUNT and noun.endswith(COUNT_NOUNS):
        hint = UNIT_SOUND_HINT.get(x["unit"])
        return (f"셈 대상 '{noun}' 뒤에 '{x['unit']}' — 받아 적기 오류일 수 있음"
                + (f"('{hint}'를 '{x['unit']}'로 적었을 수 있음)" if hint else ""))
    return None


def _correction(text, nums, i):
    """nums[i]가 바로 뒤에 이어 말한 같은 종류 숫자로 고친(철회한) 값이면 이유 문장, 아니면 None (T4 ③, 구현기록 130·167).
    같은 종류 = 단위가 같거나, 둘 다 기간이고 작은 단위 → 큰 단위 차례("2분이 2시간씩").
    철회한 앞 값만 보류한다 (PR #126 리뷰 2, 구현기록 167): 예전엔 고친 뒤의 최종 값도 "고쳐 말함"으로 보류해서
      제안서 370통에 "200통, 아니 300통"이라고 하면 최종 300통 ↔ 370통 차이가 질문 재료(coach_materials·qa)에서 빠졌다.
      최종 값은 발표자가 고쳐서 확정한 말이라 문서와 그대로 대조한다(맞으면 맞음, 다르면 틀림)."""
    def pair(p, q):
        if not CORRECTION_GAP.match(text[p["b"]:q["a"]]):
            return False
        if p["unit"] == q["unit"]:
            return True
        rp, rq = DURATION_RANK.get(p["unit"]), DURATION_RANK.get(q["unit"])
        return rp is not None and rq is not None and rp < rq
    x = nums[i]
    if i + 1 < len(nums) and pair(x, nums[i + 1]):
        return f"바로 이어 고쳐 말함: '{x['frag']}' → '{nums[i + 1]['frag']}'"
    return None


def _sound_alike_value(a, b):
    """두 값을 한자어로 읽었을 때 받아 적기가 헷갈릴 만큼 비슷한가: 글자 수가 같고 한 글자만 다르며 그 글자가
    모음이 같고 첫소리나 받침 중 하나만 다름. 예: 300 "삼백" ↔ 400 "사백"(O), 300 ↔ 370 "삼백칠십"(X, 글자 수 다름),
    62 "육십이" ↔ 52 "오십이"(X, 모음 다름). 정수가 아니면 보지 않음 (T4 ②, 구현기록 130)"""
    ra, rb = sino_read(a), sino_read(b)
    if not ra or not rb or len(ra) != len(rb) or ra == rb:
        return None
    diff = [(x, y) for x, y in zip(ra, rb) if x != y]
    if len(diff) == 1 and _sound_alike(*diff[0]):
        return f"소리가 비슷한 값('{ra}' ↔ 문서 '{rb}') — 받아 적기 오류일 수 있음"
    return None


def number_status(base, prob, odd=None, sound=None, corrected=None):
    """숫자 대조 한 건의 상태를 정한다 (구현기록 130·131). base는 문서 쪽으로 정한 "틀림"/"질문 나올 수 있음".
    차례: ① 확신값 < LOW_PROB 이고 상식 검사나 소리 비교가 걸림 → 판정 불가(T8)
          ② 상식 검사·소리 비교만 걸림 → 확인해 보세요 ③ 고쳐 말함 → 고쳐 말함 — 확인해 보세요 ④ 나머지 → base
    확신값을 모르면(None: SRT·시험) ①은 걸리지 않는다 — 확신값 없이 "판정 불가"로 내리면 사람이 고친 자막도 의심하게 됨"""
    if (odd or sound) and prob is not None and prob < LOW_PROB:
        return ST_UNSURE
    if odd or sound:
        return ST_CHECK
    if corrected:
        return ST_CORRECTED
    return base


DOC_DURATION_MAX = 10000  # 문서 속 기간 숫자 상한(분·시간·일·개월·년 모두 1만 넘는 값은 제안서에 쓰일 일이 없음) [설계값]
NUM_WIN = 20  # 숫자 앞뒤 몇 글자를 "그 숫자의 항목"으로 보나 [설계값, 질문 재료 qa_materials.NUM_WINDOW와 같은 값]


def _num_window(text, a, b):
    """숫자(text[a:b]) 앞뒤 NUM_WIN글자. 표 한 줄("항목 | 현재 | 목표")이면 첫 칸(항목 이름) + 그 숫자가 든 칸 —
    앞뒤 글자 창이 옆 칸 숫자까지 덮지 않게 (qa_materials.match_proposal과 같은 규칙, 구현기록 162·170)."""
    if "|" not in text:
        return text[max(0, a - NUM_WIN):b + NUM_WIN]
    cells, pos = text.split("|"), 0
    for k, cell in enumerate(cells):
        if pos + len(cell) >= a:
            return cells[0] + " " + cell if k else cell
        pos += len(cell) + 1
    return text[max(0, a - NUM_WIN):b + NUM_WIN]


# ── 발화 ↔ 문서 짝짓기 보강 (구현기록 185, 12/1 디지털새싹 시험) ───────────────────────────────────
# ① 합계 숫자: "…체계로 총 5,000명을 교육합니다"는 문장 낱말이 제안서 "총 목표 인원은 6,000명"과 하나도 안 겹쳐(본부·권역·체계 ↔ 목표·인원)
#    후보에 못 들고, '교육' 하나 겹친 "새싹B 기본·특화 3,750명을 교육한다"와 짝지어졌다. "총·전체·합계"가 붙은 숫자는 같은 단위의
#    "총 …" 숫자끼리 먼저 맞댄다(문서에 그런 숫자가 없으면 예전 규칙 그대로). '모두'는 "모두 3곳"처럼 합계가 아닐 때가 많아 뺐다 [설계값]
TOTAL_WORD = re.compile(r"(?:^|\s)(?:총|전체|합계|통틀어)(?:\s|$)")
TOTAL_LEFT = 14  # 숫자 앞 몇 글자 안(같은 괄호·쉼표 마디, 다른 숫자 앞에서 끊음)에 합계 낱말이 있나 [설계값: "총 목표 인원은 " 길이]
# ② 제안서와 다른데 RFP와는 같은 값: 예전엔 후보 문서 어디에든 같은 값이 있으면 '맞음'이라, 제안서 "강사료는 시간당 12만원"인데
#    발표에서 RFP 상한과 같은 "10만원"이라고 하면 놓쳤다. 제안서 쪽 짝이 숫자 앞뒤 낱말 STRONG_WIN개 이상 겹치면(같은 항목이 확실)
#    RFP와 같아도 제안서와 다르다고 낸다. 2개 [설계값]: 1개로는 '교육'·'운영' 같은 흔한 낱말 하나로 엉뚱한 짝이 확정될 수 있어서
STRONG_WIN = 2


def _is_total(text, a):
    """text[a]에서 시작하는 숫자 앞에 합계 낱말(총·전체·합계·통틀어)이 있나. 빈칸을 줄인 뒤 앞 TOTAL_LEFT글자를 보되
    여는 괄호·쉼표·다른 숫자에서 끊는다 — "6,000명(방과후 4,000명"의 4,000은 '총' 마디가 아니다."""
    left = re.sub(r"\s+", " ", text[:a])[-TOTAL_LEFT:]
    left = re.split(r"[(（,，|]|\d", left)[-1]
    return bool(TOTAL_WORD.search(" " + left + " "))


# 건·통은 같은 단위지만 "들어온 300건"과 "줄어든 300건"은 다른 양이다.
# 숫자에 붙은 표현만 본다. 다른 숫자·표의 옆 칸·다음 절의 동사를 가져오지 않는다.
COUNT_PREDICATE = re.compile(
    r"^\s*(?:가량|정도)?\s*(?:만큼|씩|이|가|을|를|의)?\s*"
    r"(?:(?:전화|통화|문의|요청|신고|민원|주문)(?:이|가|을|를)?\s*)?"
    r"(?:(?P<decrease>감소|절감|줄어|줄었|줄였|줄여|줄이|줄인|줄일|줄입)"
    r"|(?P<increase>증가|늘어|늘었|늘렸|늘려|늘리|늘린|늘릴|늘립)"
    r"|(?P<volume>유입|접수|들어(?:오|온|옵|왔|와|옴|올)))"
)
COUNT_LABEL = re.compile(
    r"(?:(?P<decrease>감소량|감소\s*건수|절감량)|(?P<increase>증가량|증가\s*건수)"
    r"|(?P<volume>(?:유입|접수)(?:량|\s*건수)))"
    r"(?:은|는|이|가|:)?\s*(?:(?:하루|평균|총|약)\s*)*$"
)
COUNT_ENDPOINT = re.compile(r"^\s*(?:에서|까지|으로|로)(?:\s|$)")


def _count_role(text, a, b):
    """명시한 건수의 성격. '80건으로 감소'의 80은 감소량이 아니라 도달한 건수다."""
    right = text[b:]
    predicate = COUNT_PREDICATE.match(right)
    if predicate:
        return predicate.lastgroup
    label = COUNT_LABEL.search(text[:a].rstrip())
    if label:
        return label.lastgroup  # "감소량은 80건으로 추산"은 여전히 감소량
    return "volume" if COUNT_ENDPOINT.match(right) else None


def check_numbers(sentences, proposal_text="", rfp_text="", words=None):
    """발표에서 말한 숫자를 우리 문서·RFP의 같은 항목 숫자와 맞댄다. LLM을 쓰지 않아 빠르고 매번 같다.

    입력: sentences 받아 적은 문장 [{"start", "text"}], proposal_text 우리 문서(제안서, 없으면 발표 자료+스크립트), rfp_text RFP
    출력: {"mismatches": [{t 말한 시각, said 말한 조각, said_value, unit, sentence, source, doc 문서 문장,
                           doc_value, doc_frag, kind "틀림"(우리 문서와 다름)/"질문 나올 수 있음"(RFP와 다름), overlap 겹친 낱말 수}],
          "matched": 맞은 숫자 수, "docs": 숫자가 있는 문서 문장 수}. 문서가 없으면 None
          words(선택): 받아 적은 단어 [{start, end, word, prob}] — 숫자 단어의 확신값을 볼 때 (구현기록 131)
    상태 칸 (구현기록 130·131, 형식 번호는 pipeline.SCHEMA_VERSION 주석):
    - kind: 화면에 보일 상태. 예전 두 값(틀림·질문 나올 수 있음)에 "확인해 보세요"·"고쳐 말함 — 확인해 보세요"·
            "판정 불가 — 사람 확인"이 더해진다. 칸 이름·자리는 그대로라 예전 읽는 쪽(백엔드는 글자 그대로 넘김,
            프론트는 '틀림'이면 빨강 나머지는 주황)이 깨지지 않는다
    - status: kind와 같은 값(새로 읽는 쪽이 쓰는 이름), base_kind: 보류하지 않았다면 냈을 값,
      checks: 보류한 이유 문장 목록, prob: 그 숫자 단어의 확신값 중 가장 낮은 값(모르면 null)
    같은 항목 찾기 규칙 (구현기록 5·7):
    - 단위가 같고, 낱말(앞 2글자)이 1개 이상 겹치는 문서 문장을 같은 항목 후보로 본다. 이 1개 기준은 근거 기록 없음
    - 건수의 유입·증가·감소가 양쪽에 명시되면 같은 성격의 수치끼리 비교한다. 한쪽이 불명확하면 기존 낱말 비교를 사용한다.
    - 제안서 후보에 같은 값이 있으면 맞은 것으로 친다. RFP에만 있으면 아래의 제안서 근거 강도도 본다.
    - 다르면 문서마다 후보 문장들의 같은 단위 숫자 중 숫자 앞뒤 낱말이 가장 많이 겹치고(_num_window), 같으면 값이 가까운 것과
      비교해 낸다(구현기록 170 — 예전엔 문장 전체 겹침이 가장 큰 문장 안에서만 골랐다).
      겹치는 후보가 없으면 판정하지 않는다
    - 낱말이 우연히 겹쳐 엉뚱한 문장과 짝지을 수 있어서, 화면에는 두 문장을 나란히 보여 준다
    """
    # ── 1) 문서 문장마다 숫자와 낱말을 미리 뽑아 둔다
    docs = doc_sentences(proposal_text, "제안서") + doc_sentences(rfp_text, "RFP")
    if not docs:
        return None
    for d in docs:
        d["nums"] = _scan(d["text"])
        d["count_roles"] = {a: _count_role(d["text"], a, b) for _, unit, _, a, b in d["nums"] if unit == "건"}
        d["stems"] = stems(d["text"])
    # ── 2) 말한 숫자마다 같은 항목 후보를 찾고, 같은 값이 있는지 본다
    found, ok = [], 0
    for s in sentences:
        nums = _said_numbers(s["text"])
        if not nums:
            continue
        st = stems(s["text"])
        spans = _word_spans(s["text"], _sentence_words(s, words)) if words else []
        for i, x in enumerate(nums):
            v, unit, frag, approx, relative = x["v"], x["unit"], x["frag"], x["approx"], x["relative"]
            if relative:
                continue  # "다음 두 달" — 일정표 누적 월과 비교할 수 없음 (구현기록 114)
            count_role = _count_role(s["text"], x["a"], x["b"]) if unit == "건" else None
            # 같은 값으로 치는 폭: 어림으로 말했으면("약 60%") 문서 값의 ±5%, 아니면 정확히 같아야 함
            tol = (lambda dv: abs(dv) * APPROX_TOL) if approx else (lambda dv: 1e-6)
            win = stems(_num_window(s["text"], x["a"], x["b"]))
            total = _is_total(s["text"], x["a"])
            # ── 3) 문서마다 짝 하나씩 고른다(같은 값이 없을 때 비교할 숫자)
            #     짝 고르기 (구현기록 170): 숫자 바로 앞뒤 낱말 겹침(NUM_WIN) → 값이 가까운 순 → 문장 겹침 순.
            #     예전엔 문장 전체 겹침이 가장 큰 문장 안에서만 골랐다. 11/30 데모 미리 점검에서 "반복 문의의 절반만 … 하루 삼백 통"이
            #     낱말 3개 겹친 "하루 평균 1,200건 … 약 744건 반복 문의" 문장의 744건과 짝지어졌다 — 정답 370통은 표 한 줄
            #     "하루 전화 상담 건수 | 1,200건 | 약 830건 (하루 370통 감소)"에 있어 문장 겹침이 1개뿐. 숫자 앞뒤만 보면 744건 주변
            #     ("그중 62%(약 744건)가 답이 정해진")은 말한 숫자 주변("맡아도 하루 삼백 통의 통화가")과 안 겹치고 370통 주변("하루")은 겹친다.
            #     숫자 앞뒤가 같은 만큼 겹치면 예전처럼 값이 가까운 것을 고른다.
            #     기간 단위인데 상식 밖으로 큰 문서 숫자(DOC_DURATION_MAX 초과, 예 "1조 개월")는 숫자 읽기 잡음이라 짝 후보에서 뺀다 —
            #     11/30 회귀에서 숫자 앞뒤 기준으로 바꾸자 실제 자료 세션 하나의 "3개월"이 이런 값과 짝지어졌다(예전 짝은 6개월)
            #     합계 숫자(①, 구현기록 185)면 후보 = 문서 전체에서 같은 단위의 "총 …" 숫자(문장 낱말 겹침과 상관없이). 없으면 예전 후보
            by_context = {"제안서": {}, "RFP": {}}
            for d in docs:
                src = d["source"]
                overlap = len(st & d["stems"])
                for dv, du, df, da, db in d["nums"]:
                    if du != unit:
                        continue
                    doc_role = d["count_roles"].get(da)
                    if count_role and doc_role and count_role != doc_role:
                        continue
                    same_total = total and _is_total(d["text"], da)
                    if not same_total and (not overlap or (du in DURATION_RANK and dv > DOC_DURATION_MAX)):
                        continue
                    # 같은 항목임이 명시된 후보를 먼저, 다음으로 합계끼리의 짝을 우선한다.
                    context = (bool(count_role and doc_role), same_total)
                    near_overlap = len(win & stems(_num_window(d["text"], da, db)))
                    option = (near_overlap, -abs(dv - v), 0 if same_total else overlap, d, (dv, du, df))
                    by_context[src].setdefault(context, []).append(option)
            picks = {src: groups[max(groups)] if groups else [] for src, groups in by_context.items()}
            same = {src: any(abs(z[4][0] - v) <= tol(z[4][0]) for z in o) for src, o in picks.items()}
            if not picks["제안서"] and not picks["RFP"]:
                continue  # 같은 항목 후보가 없음 → 판정 안 함 (예전과 같음)
            # 제안서 쪽에 같은 값이 있으면 맞음. RFP 쪽에만 같은 값이 있으면, 제안서 짝이 같은 항목으로 확실할 때(②)만 틀림으로 낸다
            strong = max(picks["제안서"], key=lambda z: z[:3]) if picks["제안서"] else None
            rfp_same_only = same["RFP"] and not same["제안서"]
            if same["제안서"] or (rfp_same_only and not (strong and strong[0] >= STRONG_WIN)):
                ok += 1
                continue
            for src in ("제안서", "RFP"):
                if rfp_same_only and src == "RFP":
                    continue  # RFP와는 같은 값 — RFP 쪽 차이는 없음
                opts = picks[src]
                if not opts:
                    continue
                pick = max(opts, key=lambda z: z[:3])
                d, near, best_o = pick[3], pick[4], pick[2]
                # ── 4) 상태 정하기 (구현기록 130·131): 상식 검사·소리 비교·고쳐 말함·확신값을 보고 확정할지 보류할지
                base = ST_WRONG if src == "제안서" else ST_RFP
                odd, sound, corr = _odd_unit(s["text"], x), _sound_alike_value(v, near[0]), _correction(s["text"], nums, i)
                prob = _span_prob(spans, x["a"], x["b"])
                status = number_status(base, prob, odd, sound, corr)
                found.append({"t": s["start"], "said": frag, "said_value": v, "unit": unit, "sentence": s["text"],
                              "source": src, "doc": d["text"], "doc_value": near[0], "doc_frag": near[2],
                              "kind": status, "overlap": best_o,
                              "status": status, "base_kind": base, "checks": [c for c in (odd, sound, corr) if c],
                              "prob": None if prob is None else round(prob, 3),
                              # ② RFP 값과는 같은데 제안서와 다름(구현기록 185) — 화면·질문에서 "RFP 기준엔 맞지만 제안서와 다름"을 보이려고
                              "same_as_rfp": bool(rfp_same_only and src == "제안서"),
                              "_win": pick[0]})
    # 같은 문장·같은 숫자를 제안서와 RFP 둘 다에서 잡으면 제안서 쪽만 남긴다
    seen, uniq = set(), []
    for f in sorted(found, key=lambda f: (f["t"], f["source"] != "제안서")):
        k = (f["t"], f["said_value"], f["unit"])
        if k not in seen:
            seen.add(k)
            uniq.append(f)
    # ③ 한 문장에서 말한 숫자 여러 개가 같은 문서 숫자 하나와 짝지어지면, 숫자 앞뒤 낱말이 가장 많이 겹친 것만 남긴다(구현기록 185).
    #    "기존 강사풀 100명과 1만 2천여 명 교육 실적이"에서 100명(강사풀 ↔ 강사풀)과 1만 2천여 명(교육 실적) 둘 다 제안서 "강사풀 120명"과
    #    짝지어져, 다른 항목인 교육 실적까지 "틀림"이 됐다. 같은 문서 숫자는 문장 안에서 한 항목의 값일 것이므로 더 가까운 쪽 하나만
    #    고쳐 말한 짝("200통, 아니 300통")은 원래 같은 항목을 두 번 말한 것이라 이 규칙에서 뺀다 — 넣었더니 철회한 200통이 남고
    #    최종 값 300통이 지워졌다(test_judge_status corrected_final, 구현기록 167). 철회한 값과 그 바로 뒤 값은 둘 다 그대로 둔다
    corrected_t = {f["t"] for f in uniq if f["kind"] == ST_CORRECTED}
    best = {}
    for f in uniq:
        if f["t"] in corrected_t:
            continue
        k = (f["t"], f["source"], f["doc"], f["doc_frag"])
        if k not in best or f["_win"] > best[k]["_win"]:
            best[k] = f
    uniq = [f for f in uniq if f["t"] in corrected_t or best[(f["t"], f["source"], f["doc"], f["doc_frag"])] is f]
    for f in uniq:
        f.pop("_win", None)
    return {"mismatches": uniq, "matched": ok, "docs": len(docs)}


# ── 용어 ───────────────────────────────────────────────────
# ── 용어 점검에 쓰는 LLM 답 형식과 지시문 (용어마다 다른 이름 최대 3개: 구현기록 9)
TERMS_SCHEMA = {"type": "object", "properties": {"terms": {"type": "array", "items": {"type": "object", "properties": {
    "term": {"type": "string"}, "variants": {"type": "array", "items": {"type": "object", "properties": {
        "name": {"type": "string"}, "quote": {"type": "string"}}, "required": ["name", "quote"]}}},
    "required": ["term", "variants"]}}}, "required": ["terms"]}
TERMS_SYSTEM = """너는 발표 용어를 점검한다. 공식 용어 목록과 전사문을 받는다.
공식 용어마다, 발표자가 같은 대상을 공식 용어가 아닌 다른 이름으로 부른 곳을 찾아라.
- name: 발표자가 쓴 다른 이름 (예: 공식 용어 'AI 민원 안내 서비스'를 '민원봇'이라고 부름)
- quote: 그 이름이 들어간 전사문 구절을 고치지 말고 그대로 복사 (10~40자)
공식 용어를 그대로 쓴 곳, 띄어쓰기만 다른 곳, 대명사(이것, 이 서비스)는 넣지 않는다. 용어마다 다른 이름은 최대 3개. 없으면 빈 목록. 한국어로 답한다."""


def _jamo(ch):
    """한글 한 글자를 (첫소리, 모음, 받침) 번호로 나눈다. 한글이 아니면 None."""
    c = ord(ch) - 0xAC00
    return (c // 588, (c % 588) // 28, c % 28) if 0 <= c < 11172 else None


def _sound_alike(x, y):
    """받아쓰기가 헷갈리는 글자인가: 모음이 같고, 첫소리나 받침 중 하나만 다름 (시/씨, 기/끼, 빛/비)."""
    jx, jy = _jamo(x), _jamo(y)
    return bool(jx and jy) and jx[1] == jy[1] and (jx[0] == jy[0] or jx[2] == jy[2])


def _typo_window(w, b):
    """같은 길이의 두 글이 받아쓰기 오타 정도로만 다른가. 세 글자 이상이면 두 글자까지 (다른 글자는 모두 소리가 비슷해야 함)."""
    diff = [(x, y) for x, y in zip(w, b) if x != y]
    return 0 < len(diff) <= (2 if len(b) >= 3 else 1) and all(_sound_alike(*d) for d in diff)


def _near(a, b):
    """받아쓰기 오타 정도의 차이인가 ('한빛씨' ↔ '한빛시'). 공식 용어의 일부이거나,
    같은 길이 구간에서 소리가 비슷한 글자 하나만 다르면 같은 말로 본다. '민원봇'처럼 다른 글자가 들어가면 다른 이름."""
    # 영어 용어를 한글 소리로 적은 것("데이터 옵스" ↔ "DataOps", "AI 에이전트 플랫폼" ⊃ "AI Agent")도 같은 말 (구현기록 40)
    sa, sb = phonetic.sound(a), phonetic.sound(b)
    if sa and sb and (phonetic.same(a, b) or (min(len(sa), len(sb)) >= phonetic.SHORT and (sa in sb or sb in sa))):
        return True
    a, b = llm.norm(a), llm.norm(b)
    if not a or not b:
        return False
    if a in b or b in a:
        return True
    if len(a) < len(b):
        a, b = b, a
    for i in range(len(a) - len(b) + 1):
        if _typo_window(a[i:i + len(b)], b):
            return True
    return False


def _used(term, sentences):
    """공식 용어를 썼는가. 받아쓰기 오타('한비씨')와 한글 소리로 적은 것('데이터 옵스' = DataOps)은 쓴 것으로 친다."""
    t = llm.norm(term)
    whole = "".join(llm.norm(s["text"]) for s in sentences)
    if t in whole:
        return True
    if any(_typo_window(whole[i:i + len(t)], t) for i in range(0, max(1, len(whole) - len(t) + 1))):
        return True
    return phonetic.find(term, " ".join(s["text"] for s in sentences))[0] > 0


def check_terms(sentences, terms, warn=None, words=None):
    """공식 용어를 발표에서 썼는지, 같은 대상을 다른 이름으로 불렀는지 본다.

    입력: sentences 받아 적은 문장, terms 공식 용어 목록(발표 건 용어 + 전략의 용어), warn 경고를 쌓을 리스트
    출력: {"terms": [{"term", "used": 그대로 썼나, "variants": [{"name": 다른 이름, "quote": 말한 구절, "t": 시각}]}], "model"}
          용어나 문장이 없으면 None
    순서: ① 썼나는 코드가 본다(받아쓰기 오타 정도면 쓴 것으로) ② 다른 이름은 LLM이 후보와 인용을 낸다(1번만 물음)
          ③ 코드가 걸러낸다 — 인용이 전사문에 없거나, 이름이 인용 안에 없거나, 공식 용어의 일부·오타 정도면 버림
    관련 기록: 구현기록 9·10·10-2
    words(선택, 구현기록 131): 받아 적은 단어 [{start, end, word, prob}]. 주면 상태 칸을 더 채운다 —
      용어마다 status("썼음"/"안 씀"/"판정 불가 — 사람 확인"), 다른 이름마다 status("다른 이름"/"판정 불가 — 사람 확인")·prob.
      예전 칸(term·used·variants의 name·quote·t)은 그대로
    """
    terms = [t.strip() for t in terms or [] if t and t.strip()]
    if not terms or not sentences:
        return None
    res = {t: {"term": t, "used": _used(t, sentences), "variants": []} for t in terms}
    lst = "\n".join(f"- {t}" for t in terms)
    build = lambda part: f"공식 용어:\n{lst}\n\n전사문:\n" + llm.fmt_sents(part)
    got = llm._ask_views(TERMS_SYSTEM, TERMS_SCHEMA, build, [("용어", sentences)], warn, votes=1)
    for _, out in got.get("용어", []):
        for x in out.get("terms", []):
            r = res.get((x.get("term") or "").strip())
            if not r:
                continue
            for v in x.get("variants", []):
                name, quote = (v.get("name") or "").strip(), v.get("quote", "")
                t = llm.locate(quote, sentences) if llm.in_text(name, quote, 2) else None
                if t is None or _near(name, r["term"]):
                    continue  # 공식 용어의 일부이거나 받아쓰기 오타 정도의 차이 ('한빛씨')
                if all(llm.norm(name) != llm.norm(e["name"]) for e in r["variants"]):
                    # 판정 불가 (T8, 구현기록 131): 여기까지 온 다른 이름은 이미 소리 비교(_near)에서 공식 용어와 다르다고 나온 것.
                    # 그 이름 단어의 받아 적기 확신값까지 낮으면, 발표자가 다른 이름을 쓴 건지 공식 용어를 받아 적기가 잘못
                    # 적은 건지 엔진이 가릴 수 없다 → "다른 이름" 대신 "판정 불가 — 사람 확인"
                    prob = _name_prob(name, t, sentences, words)
                    st = ST_UNSURE if prob is not None and prob < LOW_PROB else TERM_VARIANT
                    r["variants"].append({"name": name, "quote": quote, "t": t, "status": st,
                                          "prob": None if prob is None else round(prob, 3)})
    for r in res.values():
        r["status"] = _term_status(r)
    return {"terms": list(res.values()), "model": llm.LLM_MODEL}


# 용어 판정 상태 (구현기록 131, T8). 예전 칸(used·variants)은 그대로 두고 status만 더한다
TERM_USED, TERM_NOT_USED, TERM_VARIANT = "썼음", "안 씀", "다른 이름"


def _term_status(r):
    """용어 한 개의 상태: 그대로 썼으면 "썼음". 안 썼는데 다른 이름 후보가 모두 "판정 불가"면 공식 용어를 말했는데
    받아 적기가 틀렸을 수도 있어 "판정 불가 — 사람 확인", 나머지는 "안 씀"."""
    if r["used"]:
        return TERM_USED
    if re.search(r"[a-z]", phonetic.comparison_key(r["term"])):
        return ST_UNSURE
    if r["variants"] and all(v.get("status") == ST_UNSURE for v in r["variants"]):
        return ST_UNSURE
    return TERM_NOT_USED


def _name_prob(name, t, sentences, words):
    """다른 이름(name)을 이루는 단어들의 확신값 중 가장 낮은 값. 인용이 시작한 문장(시각 t) 안에서, 조사를 뗀 글자가
    이름에 들어 있거나 이름을 품은 단어만 본다. 단어·확신값이 없으면 None (판정 불가로 내리지 않음)."""
    if not words:
        return None
    s = next((x for x in sentences if x["start"] == t), None)
    if s is None:
        return None
    n = llm.norm(name)
    ps = []
    for w in _sentence_words(s, words):
        wn = JOSA.sub("", llm.norm(w.get("word") or ""))
        if wn and w.get("prob") is not None and (wn in n or n in wn):
            ps.append(w["prob"])
    return min(ps) if ps else None
