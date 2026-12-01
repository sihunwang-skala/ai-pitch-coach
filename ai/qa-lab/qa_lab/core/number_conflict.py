"""Do two numbers describe the SAME thing with a different value?
A wrong "contradiction" accuses the speaker, replaces the tailored follow-up and can interrupt them, so this is deliberately strict:
the words written right before each number (its label) must name the same item. Sharing words somewhere else in the sentence is not enough."""
from __future__ import annotations
import re
from .quantities import QTY_RX, parse, is_calendar_year

_JOSA = re.compile(r"(으로는|에서는|으로|에서|에게|까지|부터|보다|에는|은|는|이|가|을|를|와|과|로|에|의|도|만)$")
_BREAK = re.compile(r"[,，;:()\[\]|•○●□■※✓❶❷❸❹❺▶·]|\s-\s|[.?!]\s|\s{3,}")        # a wide gap is a table cell border
_NEXT_THING = re.compile(r"\s{3,}|\||\d")                                                            # "이상/이내" belongs to a number only up to the next cell or number
# words that say how much / when, not WHAT: dropped from a label
_FILLER = {"총", "약", "최소", "최대", "연간", "평균", "이상", "이내", "이하", "정도", "각각", "별도", "추가", "추가로", "그리고", "또는", "및", "중", "그중", "그", "이", "각", "계약", "후", "전", "당", "대략", "까지"}
# words shared by many different items: never enough ON THEIR OWN to say two numbers are about the same thing
_GENERIC = {"비율", "인원", "목표", "시간", "기간", "만족", "만족도", "점수", "규모", "과정", "교육", "프로그램", "운영", "사업", "학생", "강사", "전문", "차시", "비용", "단가", "금액", "예산", "수", "횟수", "기준", "계획", "참여", "대상", "전체", "합계", "수준", "연수", "권역", "지역"}
_RANGE_AFTER = re.compile(r"^\s?(부터|까지|~|∼|-|번째)"); _RANGE_BEFORE = re.compile(r"(~|∼|\d\S{0,3}부터)\s?$")          # "3차시부터 5…" is a range; "계약일부터 6개월" is an amount
_UPPER = re.compile(r"^[^,.]{0,14}?(이내|이하|미만|넘을 수 없|넘지|초과할 수 없|초과 불가)")
_LOWER = re.compile(r"^[^,.]{0,14}?(이상|초과해야|넘어야)|^\s?(을|를)?\s?포함")          # "800명 포함" is a part that must at least be there
_CORRECTED = re.compile(r",\s*아[,\s]\s*(?:죄송합니다[.,]?\s*)?|(?:아\s)?죄송합니다[.,]?\s*|정정(?:하겠습니다|합니다|할게요)[.,:]?\s*")

def drop_corrected(text: str) -> str:
    """"14차시, 아 16차시": only what comes after a spoken self-correction counts, when a number follows it."""
    hits = list(_CORRECTED.finditer(text or ""))
    return text[hits[-1].end():] if hits and re.search(r"\d", text[hits[-1].end():]) else text

def _word(w: str) -> str:
    return _JOSA.sub("", w) if len(w) > 2 else w

def mentions(sentence: str) -> list[dict]:
    """Each number with a unit, with the (up to 4) content words just before it inside the same clause."""
    out, last_end = [], 0
    whole = sentence or ""; sentence = drop_corrected(whole)
    carried = [] if sentence == whole else [_word(w) for w in re.findall(r"[가-힣A-Za-z][가-힣A-Za-z0-9]*", whole[:QTY_RX.search(whole).start()] if QTY_RX.search(whole) else "")]
    for m in QTY_RX.finditer(sentence or ""):
        raw = m.group(0).strip(); before = sentence[last_end:m.start()]; after = sentence[m.end():]; last_end = m.end()
        unit, value = parse(raw)
        if value is None or is_calendar_year(raw) or _RANGE_AFTER.match(after) or _RANGE_BEFORE.search(before): continue     # "3차시부터 5차시까지" names positions, not amounts
        clause = _BREAK.split(before)[-1]
        words = [_word(w) for w in re.findall(r"[가-힣A-Za-z][가-힣A-Za-z0-9]*", clause)]
        label = [w for w in words if w not in _FILLER and len(w) >= 2][-4:] or [w for w in carried if w not in _FILLER and len(w) >= 2][-4:]     # the corrected value keeps the item's name
        cells = [c for c in re.split(r"\s{3,}|\|", whole) if c.strip()]
        if not label and len(cells) >= 2 and not re.search(r"\d", cells[0]):                      # a table cell with only a value is named by its row
            label = [w for w in (_word(x) for x in re.findall(r"[가-힣A-Za-z][가-힣A-Za-z0-9]*", cells[0])) if w not in _FILLER and len(w) >= 2][-4:]
        out.append({"raw": raw, "unit": unit, "value": value, "label": label, "bound": "upper" if _UPPER.match(_NEXT_THING.split(after)[0]) else "lower" if _LOWER.match(_NEXT_THING.split(after)[0]) else ""})
    return out

def _same_word(a: str, b: str) -> bool:
    return a == b or (min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)))

def same_item(a: list[str], b: list[str], ratio: bool = False) -> bool:
    if not a or not b: return False
    codes = lambda ws: {c for w in ws for c in re.findall(r"[가-힣]+([A-Z])", w)}       # "제품A" and "제품B" are different items
    if codes(a) and codes(b) and not codes(a) & codes(b): return False
    shared = [w for w in a if any(_same_word(w, v) for v in b)]
    if len(shared) >= 2 and any(w not in _GENERIC for w in shared): return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    if len(a) == len(b) == 1: return a[0] not in _GENERIC and _same_word(a[0], b[0])      # "학급은 30명" / "학급은 20명 이내"
    # one shared word counts only when it is specific AND the subject of the longer label ("간접비는 직접비의 …": 직접비 is only the base)
    if len(short) != 1 or len(short[0]) < 3 or short[0] in _GENERIC: return False
    return _same_word(short[0], long_[0]) or (not ratio and _same_word(short[0], long_[-1]))     # for a ratio the last word is its base ("직접비의 5%"), not the item

def violates(said: dict, ref: dict) -> bool:
    if said["unit"] != ref["unit"] or said["value"] == ref["value"]: return False
    if ref["bound"] == "upper": return said["value"] > ref["value"]
    if ref["bound"] == "lower": return said["value"] < ref["value"]
    return True

def find_conflict(text: str, references: list[tuple[str, str]]) -> tuple[str, str, str] | None:
    """references = [(id, sentence)]. -> (id, reference number, said number), or None.
    No conflict when ANY reference about the same item agrees with the said value (documents often state several valid figures)."""
    refs = [(rid, m) for rid, s in references for m in mentions(s)]
    for said in mentions_by_sentence(text):
        about = [(rid, m) for rid, m in refs if m["unit"] == said["unit"] and same_item(said["label"], m["label"], said["unit"] in ("%", "%p", "퍼센트"))]
        if not about or any(not violates(said, m) for _, m in about): continue
        rid, m = about[0]
        return rid, m["raw"], said["raw"]
    return None

def mentions_by_sentence(text: str):
    for sent in re.split(r"(?<!\d)\.|\.(?!\d)|[?!\n]", text or ""):
        yield from mentions(sent)
