"""규정 점검 RC1~RC6 — 점수 밖 "확인해 보세요" (결정기록 35, 구현기록 140·141).

왜: 공공 제안발표의 감점·실격은 대부분 절차에서 나온다(PM 직접 발표, 발표자료 회사 식별 금지, 경쟁사 비방 감점,
    제안서 밖 약속은 효력 없음). 절차는 글자로 정해져 있어 규칙 코드로 위치를 찾을 수 있다
    (설계: docs/질의응답재료_규정점검_고도화.html 5절).
무엇을 하지 않나: 감점 여부를 정하지 않는다. 감점은 평가위원이 공고마다 다르게 정하고 규칙 점검은 오탐이 있어서,
    점수에 넣으면 오탐이 곧 억울한 감점이 된다(결정기록 35). 그래서 결과는 위치(쪽·시각)·근거·"확인해 보세요"뿐이고
    report.rule_checks 칸에만 들어가며 total·items에는 영향이 없다. 문구에 "감점됩니다"를 쓰지 않는다.
LLM: 쓰지 않는다. RC6만 이미 돈 용어 점검(crosscheck.check_terms, AI 후보 + 코드 인용 확인) 결과를 묶어 보인다.

점검별 상태 세 가지 (화면 문구 하나로 — 공통 번호표 "확인해 보세요"):
  - "확인해 보세요": 규칙에 걸린 곳이 있음(items에 위치)
  - "걸린 곳 없음": 입력이 있어 점검했는데 걸린 곳이 없음
  - "확인 안 함": 점검에 필요한 입력이 없음(예: PM 이름을 안 넣음). 엔진이 못 본 것을 "문제 없음"으로 보이지 않게 따로 둔다

입력칸(발표 건, 엔진 API만 — 화면은 프론트 몫): presenter_name·presenter_role·pm_name(RC1), qa_time_limit_min(RC2),
    company_names(RC3), competitor_names(RC4). 저장 형식은 server._apply_project.
"""
import re

from . import crosscheck as C, llm
from .messages import parse_slides_text

ST_FLAG = "확인해 보세요"   # 규칙에 걸린 곳이 있음 (공통 번호표의 화면 문구 하나)
ST_CLEAR = "걸린 곳 없음"   # 점검했고 걸린 곳 없음
ST_SKIP = "확인 안 함"      # 필요한 입력이 없어 점검하지 않음


# ── 공용 도우미 ─────────────────────────────────────────────
def names_list(v):
    """발표 건의 이름 목록 칸(company_names·competitor_names)을 목록으로. 목록이든 "가, 나\n다" 글이든 받는다.
    빈 값·중복을 빼고 앞뒤 빈칸을 지운다. server._apply_project가 저장할 때도 이 함수를 쓴다(저장·점검 규칙이 같게)."""
    if not v:
        return []
    items = v if isinstance(v, (list, tuple)) else re.split(r"[,\n、/;]+", str(v))
    out = []
    for x in items:
        x = str(x or "").strip()
        if x and x not in out:
            out.append(x)
    return out


# 이름 바로 뒤에 붙어도 "같은 낱말"로 보는 조사·서술어 (그 밖의 한글이 붙으면 다른 낱말의 일부일 수 있음)
NAME_TAIL = ("으로", "에서", "에게", "께서", "이다", "입니다", "이며", "이고", "하고", "와", "과", "은", "는", "이", "가",
             "을", "를", "의", "에", "도", "로", "만", "랑", "社")


def find_name(name, text):
    """글 안에서 이름(회사명·약칭·경쟁사명)이 나온 곳: [(시작, 끝, 낱말 전체인가)].

    규칙: 이름의 글자 사이 빈칸은 있어도 없어도 같게("큐 랩" = "큐랩"), 영문은 대소문자 무시.
    낱말 전체인가(whole): 바로 앞 글자가 한글·영문이 아니고, 바로 뒤가 한글·영문이 아니거나 조사(NAME_TAIL)로 시작하면 True.
      예: 약칭 "한빛"이 "한빛시"에서 나오면 뒤에 '시'가 붙어 False → 다른 낱말의 일부일 수 있음(설계 5절 오탐 위험 "한빛")
    이름이 1글자면 오탐이 너무 많아 찾지 않는다([설계값]).
    """
    core = re.sub(r"\s+", "", name or "")
    if len(core) < 2:
        return []
    pat = r"\s*".join(map(re.escape, core))
    out = []
    for m in re.finditer(pat, text or "", re.I):
        a, b = m.start(), m.end()
        before = text[a - 1] if a > 0 else ""
        after = text[b:b + 3]
        word_char = lambda ch: bool(ch) and bool(re.match(r"[가-힣A-Za-z]", ch))
        whole = not word_char(before) and (not word_char(after[:1]) or after.startswith(NAME_TAIL))
        out.append((a, b, whole))
    return out


def _clip(text, a, b, pad=25):
    """찾은 곳 앞뒤 pad글자를 붙인 짧은 인용(화면에 보일 위치 문장)."""
    s, e = max(0, a - pad), min(len(text), b + pad)
    return ("…" if s > 0 else "") + text[s:e].strip() + ("…" if e < len(text) else "")


def _check(cid, label, status, message, items=None, **extra):
    """점검 하나의 결과 모양. items: [{where: "slide"/"speech"/None, slide, t, quote, why, flag}]
    flag=False인 항목은 참고(상태를 "확인해 보세요"로 올리지 않음, 예: 다른 낱말의 일부일 수 있는 회사명)."""
    return {"id": cid, "label": label, "status": status, "message": message, "items": items or [], **extra}


def _status(items):
    return ST_FLAG if any(i.get("flag") for i in items) else ST_CLEAR


# ── RC1 PM 발표 (구현기록 140) ───────────────────────────────
# 고양 RFP·기재부 훈령: 제안서의 PM(사업책임자)이 직접 발표·답변하지 않으면 발표 없이 서면 평가(보조자 5인 이내 배석 답변은 가능).
# 엔진은 얼굴·목소리로 PM인지 알 수 없다 → 사용자 입력(발표자 이름·역할, 제안서의 PM 이름)끼리만 대조한다.
PM_ROLE = re.compile(r"PM|사업\s*책임자|총괄\s*책임자|프로젝트\s*(?:관리자|매니저)|사업\s*관리자|사업\s*총괄", re.I)
# 이름 뒤에 붙여 적곤 하는 직함("김민준 PM", "김민준 책임") — 떼고 비교한다
TITLE_TAIL = re.compile(r"(?:PM|님|책임|수석|선임|이사|상무|전무|부장|차장|과장|팀장|대표|본부장|센터장|위원)+$", re.I)


def _person(n):
    return TITLE_TAIL.sub("", llm.norm(n or ""))


def same_person(a, b):
    """입력한 두 이름이 같은 사람인가: 빈칸·문장부호·끝 직함을 떼고 같거나, 2글자 이상이면서 한쪽이 다른 쪽을 품음."""
    x, y = _person(a), _person(b)
    return bool(x and y) and (x == y or (min(len(x), len(y)) >= 2 and (x in y or y in x)))


def check_pm(project):
    """RC1. 입력: presenter_name·presenter_role·pm_name. 출력: 점검 결과(_check).

    - 셋 다 비면 "확인 안 함"(입력을 안 하면 아무것도 못 본다 — 설계 5절)
    - 발표자 이름과 PM 이름이 모두 있으면 이름끼리 대조: 다르면 "확인해 보세요"
    - 이름 한쪽이 비면: 역할이 PM이면 "걸린 곳 없음"(역할 입력 기준), 아니면 "확인해 보세요"(설계: "입력이 다르거나 비면")
    """
    p = project or {}
    name, role, pm = (str(p.get(k) or "").strip() for k in ("presenter_name", "presenter_role", "pm_name"))
    inputs = {"presenter_name": name, "presenter_role": role, "pm_name": pm}
    label, warn = "PM 발표", "이 공고는 PM이 직접 발표해야 할 수 있습니다"
    if not (name or role or pm):
        return _check("RC1", label, ST_SKIP, "발표자·PM 이름을 넣지 않아 점검하지 않음", inputs=inputs)
    if name and pm:
        if same_person(name, pm):
            return _check("RC1", label, ST_CLEAR, f"발표자 {name} = 제안서 PM {pm} (입력 기준)", inputs=inputs)
        return _check("RC1", label, ST_FLAG, f"발표자({name})와 제안서 PM({pm})이 다릅니다. {warn}",
                      [{"where": None, "why": f"발표자 {name} ≠ PM {pm}", "flag": True}], inputs=inputs)
    empty = "제안서 PM 이름" if not pm else "발표자 이름"
    if role and PM_ROLE.search(role):
        return _check("RC1", label, ST_CLEAR, f"발표자 역할이 '{role}' (입력 기준, {empty}이 비어 이름은 대조 안 함)",
                      inputs=inputs)
    why = f"발표자 역할 '{role}'이 PM이 아님" if role else f"{empty}이 비어 대조하지 못함"
    return _check("RC1", label, ST_FLAG, f"{why}. {warn}", [{"where": None, "why": why, "flag": True}], inputs=inputs)


# ── RC2 시간 (구현기록 140) ──────────────────────────────────
# 공고가 업체당 시간을 정한다(고양 30분, 교과서연구재단 15+15분). 넘겼을 때의 불이익은 공고에서 확인하지 못해
# 감점이라고 하지 않고 "확인해 보세요"만. 15% 넘게 남김은 준비한 내용을 다 말했는지 보라는 뜻 [설계값, 설계 5절·8절 확인 대상]
LEFT_RATIO = 0.15


def _mmss(sec):
    """초 → "5분" / "1분 26초" / "46초". 0초는 떼어 "5분 0초"처럼 어색하지 않게 (구현기록 168)."""
    sec = int(round(sec))
    if sec < 60:
        return f"{sec}초"
    return f"{sec // 60}분" + (f" {sec % 60}초" if sec % 60 else "")


def _eul(word):
    """'분'·'초'로 끝나는 시간 글 뒤 목적격 조사: 분 → 을, 초 → 를 ("5분을", "13초를")."""
    return "을" if word.endswith("분") else "를"


def _pct(x):
    """비율 표시. 반올림하면 기준(15%)과 같아 보이는 값(15.3%)은 소수 한 자리까지 — "15%, 15% 넘게" 같은 모순 문구를 막는다."""
    return f"{x:.0%}" if abs(round(x * 100) - x * 100) < 0.05 or round(x * 100) != round(LEFT_RATIO * 100) else f"{x:.1%}"


def check_time(project, duration, start=0.0):
    """RC2. 입력: time_limit_min(발표), qa_time_limit_min(질의응답, 새 칸), duration(리허설 길이 초 = report.duration).

    duration은 report.time(pipeline.time_info)과 같은 값을 써서 두 칸의 넘긴 초·남긴 초가 어긋나지 않게 한다.
    질의응답 시간은 리허설 영상에 없어 재지 않고 입력값만 함께 보인다. 비어 있으면 나눠 넣으라는 안내(hint)를 단다
    (업체당 합계만 주는 공고가 있어서 — 설계 5절).
    start: 녹화 앞 점검 대화를 뺀 발표 시작 시각(초, pretalk). 제한 시간은 발표 길이(duration − start)로 재고, 넘긴 위치(t)는
    영상 시각(start + 제한)으로 낸다 — 영상 이동은 원래 시각이라서(#236 지원 님 리뷰 P2, 구현기록 204)
    """
    p = project or {}
    start = float(start or 0)
    limit, qa_lim = p.get("time_limit_min"), p.get("qa_time_limit_min")
    extra = {"limit_sec": None, "qa_limit_sec": float(qa_lim) * 60 if qa_lim else None,
             "duration": round(max(0.0, float(duration or 0) - start), 1), "left_ratio_max": LEFT_RATIO}
    if not qa_lim:
        extra["hint"] = "질의응답 시간을 넣지 않음 — 공고가 발표+질의응답 합계만 주면 나눠 넣으세요"
    if not limit:
        return _check("RC2", "시간", ST_SKIP, "발표 제한 시간을 넣지 않아 점검하지 않음", **extra)
    lim = float(limit) * 60
    dur = max(0.0, float(duration or 0) - start)  # 발표 길이(점검 대화 뺌)
    over, left = dur - lim, lim - dur
    extra.update(limit_sec=lim, over_sec=round(max(0.0, over), 1), left_sec=round(max(0.0, left), 1),
                 left_ratio=round(max(0.0, left) / lim, 3) if lim else None)
    if over > 0:
        why = f"제한 {_mmss(lim)}{_eul(_mmss(lim))} {_mmss(over)} 넘김"
        return _check("RC2", "시간", ST_FLAG, why, [{"where": "speech", "t": round(start + lim, 1), "why": why, "flag": True}], **extra)
    if lim and left / lim > LEFT_RATIO:
        why = f"제한 {_mmss(lim)} 중 {_mmss(left)} 남김({_pct(left / lim)}, {LEFT_RATIO:.0%} 넘게) — 준비한 내용을 다 말했는지"
        return _check("RC2", "시간", ST_FLAG, why, [{"where": "speech", "t": round(start + dur, 1), "why": why, "flag": True}], **extra)
    return _check("RC2", "시간", ST_CLEAR, f"제한 {_mmss(lim)} 안, {_mmss(max(0.0, left))} 남김", **extra)


# ── RC3 회사 식별 (구현기록 140) ─────────────────────────────
# 블라인드 공고: 발표자료에 회사 식별 표기 금지(고양 RFP). 공고 문구는 "발표자료 표기" 기준이라 슬라이드 글자가 본 점검,
# 발화에서 말한 회사명은 따로 표시(where=speech). 이미지 속 로고·글자는 슬라이드 글자 추출에 없어 못 본다 → limits에 적음
def check_company(project, sents):
    """RC3. 입력: company_names(회사명·약칭·제품명·대표자명, 사용자 입력), slides_text("[슬라이드 N]" 묶음), 문장(발화).

    출력 items: 슬라이드 {where: "slide", slide, quote, why, flag}, 발화 {where: "speech", t, quote, why, flag}.
    다른 낱말의 일부(find_name whole=False, 예: 약칭 "한빛" ↔ 발주처 "한빛시")는 flag=False로 참고만.
    """
    p = project or {}
    names = names_list(p.get("company_names"))
    limits = "이미지(로고·그림 속 글자)는 점검 안 함"
    if not names:
        return _check("RC3", "회사 식별", ST_SKIP, "회사명 목록을 넣지 않아 점검하지 않음", limits=limits, names=[])
    slides = parse_slides_text(p.get("slides_text", ""))
    items = []
    for s in slides:
        for nm in names:
            for a, b, whole in find_name(nm, s["text"]):
                items.append({"where": "slide", "slide": s["n"], "quote": _clip(s["text"], a, b), "name": nm, "flag": whole,
                              "why": f"슬라이드 {s['n']}에 회사 식별 낱말 '{nm}'" if whole
                              else f"슬라이드 {s['n']}의 '{s['text'][a:b + 2].strip()}' — 다른 낱말의 일부일 수 있음"})
    for s in sents or []:
        for nm in names:
            for a, b, whole in find_name(nm, s["text"]):
                items.append({"where": "speech", "t": s["start"], "quote": _clip(s["text"], a, b), "name": nm, "flag": whole,
                              "why": f"발화에서 회사명 '{nm}' (공고 문구는 발표자료 표기 기준 — 발화는 따로 확인)" if whole
                              else f"발화의 '{s['text'][a:b + 2].strip()}' — 다른 낱말의 일부일 수 있음"})
    if not slides and not sents:
        return _check("RC3", "회사 식별", ST_SKIP, "슬라이드 글자·발화가 없어 점검하지 않음", limits=limits, names=names)
    st = _status(items)
    n_slide = sum(1 for i in items if i["flag"] and i["where"] == "slide")
    n_speech = sum(1 for i in items if i["flag"] and i["where"] == "speech")
    msg = (f"슬라이드 {n_slide}곳·발화 {n_speech}곳에서 회사 식별 낱말" if st == ST_FLAG
           else "슬라이드 글자·발화에서 회사 식별 낱말을 찾지 못함" + ("" if slides else " (슬라이드 글자 없음 — 발화만 봄)"))
    return _check("RC3", "회사 식별", st, msg, items, limits=limits, names=names, slides_checked=len(slides))


# ── RC4 경쟁사 (구현기록 140) ────────────────────────────────
# 경쟁사 비방: 기술능력평가 0.1점 감점(2024.9.13 시행, 보도·2차 출처). 비방 판단은 주관적이라(오탐 위험 높음) 위치만.
# 실명 → 확인해 보세요 / 비교 표현 + 낮추는 말이 한 문장에 → 확인해 보세요 / 이름 없이 우리 강점만 말함(고스팅)은 표시 안 함
COMPARE = re.compile(r"타사|경쟁\s*사|경쟁\s*업체|타\s*업체|다른\s*업체|다른\s*회사|타\s*회사|기존\s*업체|기존\s*사업자|"
                     r"(?<![A-Za-z])[A-Z]\s?사(?=[\s은는이가의와과보도를을에,.]|$)")
# 낮추는 말 [설계값 — 설계 5절 "못·부족·실패"에서 출발]. '잘못'의 '못'은 앞이 한글이라 안 잡힘
BELITTLE = re.compile(r"(?<![가-힣])못|부족|실패|뒤처|뒤떨어|낙후|떨어지|떨어집|떨어져|불안정|느리|느립|느려|비싸|비쌉|"
                      r"문제가\s*많|한계가|허술|엉터리")


def check_competitor(project, sents):
    """RC4. 입력: competitor_names(경쟁사 이름, 사용자 입력), 발화 문장, 슬라이드 글자.

    출력 items: 실명 {why "경쟁사 실명 'X'"}, 비교+낮춤 {why "비교 표현 '타사' + 낮추는 말 '부족'"}. 모두 flag=True.
    경쟁사 이름을 안 넣어도 비교+낮춤은 본다(그래서 "확인 안 함"이 아니라 note에 실명은 못 봤다고 적음).
    """
    p = project or {}
    names = names_list(p.get("competitor_names"))
    slides = parse_slides_text(p.get("slides_text", ""))
    if not sents and not slides:
        return _check("RC4", "경쟁사", ST_SKIP, "발화·슬라이드 글자가 없어 점검하지 않음", names=names)
    units = [("speech", s["start"], None, s["text"]) for s in sents or []] + [("slide", None, s["n"], s["text"]) for s in slides]
    items = []
    for where, t, n, text in units:
        loc = {"where": where, "t": t} if where == "speech" else {"where": where, "slide": n}
        for nm in names:
            for a, b, whole in find_name(nm, text):
                if whole:
                    items.append({**loc, "quote": _clip(text, a, b), "name": nm, "flag": True, "why": f"경쟁사 실명 '{nm}'"})
        cm, bm = COMPARE.search(text), BELITTLE.search(text)
        if cm and bm:
            items.append({**loc, "quote": _clip(text, min(cm.start(), bm.start()), max(cm.end(), bm.end())), "flag": True,
                          "why": f"비교 표현 '{cm.group(0)}' + 낮추는 말 '{bm.group(0)}'"})
    st = _status(items)
    note = None if names else "경쟁사 이름을 넣지 않아 실명은 점검 안 함(비교 표현만 봄)"
    msg = f"{len(items)}곳 — 비방인지는 평가위원 판단, 위치만 보임" if st == ST_FLAG else "경쟁사 실명·낮추는 비교 표현을 찾지 못함"
    return _check("RC4", "경쟁사", st, msg, items, names=names, note=note)


# ── RC5 제안서 밖 약속 (구현기록 141) ────────────────────────
# 공고마다 "발표·답변도 제안서를 기준으로 봄"(교과서연구재단 "같은 효력" / 영주시 "제안서 우선"(검색 요약) / 고양 "제안서 외
# 의사표시 불인정"). 발화의 약속 표현이 제안서 문장에서 안 보이면 "제안서에서 찾지 못한 약속".
PROMISE_WORDS = re.compile(r"무상|무료|보장|추가\s*비용\s*(?:없이|없는|없음|없습니다|부담\s*없)|비용\s*부담\s*없이|책임지고|평생|전액")
AFTER_STAFF = re.compile(r"^\s*(?:을|를|이|의|씩)?\s*(?:추가\s*)?(?:상주\s*)?(?:로\s*)?투입")       # "N명 투입"
AFTER_WITHIN = re.compile(r"^\s*(?:안에|이내|내에|내로|만에)")                                 # "N개월 안에"
WITHIN_UNITS = ("개월", "년", "주", "일", "시간")
NEAR_NUM = 15  # 약속 낱말 앞뒤 몇 글자 안의 숫자를 그 약속의 숫자로 보나("무상 유지보수 2년"의 2년) [설계값]
CLOSEST_MIN = 2  # "가장 가까운 제안서 문장"으로 보여 줄 최소 낱말 겹침 [설계값, 질문 재료 LINK_MIN과 같은 값]


def promises_in(text):
    """문장 속 약속 표현: [{frag 화면용 조각, kind 약속 종류, word 약속 낱말, nums [(값, 단위)] 그 약속의 숫자, a, b}].

    종류: 낱말(무상·무료·보장·추가 비용 없이·책임지고·평생·전액) / "N명 투입" / "N개월 안에"(개월·년·주·일·시간 + 안에·이내·내에·만에)
          / "24시간"(값 24·단위 시간). 숫자는 crosscheck._scan 규칙 그대로(섞인 표기·한자어 수 포함, 구현기록 129).
    낱말 약속의 숫자: 낱말 앞뒤 NEAR_NUM글자 안에서 쉼표·마침표를 넘지 않는 가장 가까운 숫자 하나("무상 유지보수 2년"의 2년,
      "2년 무상"의 2년). 쉼표를 넘지 않게 한 이유: "무상 유지보수 2년, 24시간 무료 상담"에서 '무료'가 앞 마디의 2년까지 끌어와
      두 약속이 한 덩어리가 되었다(11/30 확인).
    그 숫자가 숫자 약속(N명 투입 등)으로도 잡혔으면 낱말 약속 하나로 합친다(두 번 세지 않게, 예 "24시간 무료 상담").
    """
    nums = [(v, u, f, a, b) for v, u, f, a, b in C._scan(text)]
    out = []
    for v, u, f, a, b in nums:
        if u == "명" and AFTER_STAFF.match(text[b:]):
            m = AFTER_STAFF.match(text[b:])
            out.append({"kind": "N명 투입", "word": "투입", "nums": [(v, u)], "a": a, "b": b + m.end()})
        elif u in WITHIN_UNITS and AFTER_WITHIN.match(text[b:]):
            m = AFTER_WITHIN.match(text[b:])
            out.append({"kind": "N개월 안에", "word": m.group(0).strip(), "nums": [(v, u)], "a": a, "b": b + m.end()})
        elif u == "시간" and v == 24:
            out.append({"kind": "24시간", "word": "24시간", "nums": [(v, u)], "a": a, "b": b})
    words = []
    for m in PROMISE_WORDS.finditer(text):
        best = None
        for v, u, f, a, b in nums:
            gap = (m.start() - b) if b <= m.start() else (a - m.end())  # 낱말과 숫자 사이 글자 수
            between = text[b:m.start()] if b <= m.start() else text[m.end():a]
            if gap < 0 or gap > NEAR_NUM or re.search(r"[,.;，]", between):
                continue
            if best is None or gap < best[0]:
                best = (gap, v, u, a, b)
        a, b = m.start(), m.end()
        nn = []
        if best:
            nn = [(best[1], best[2])]
            a, b = min(a, best[3]), max(b, best[4])
        words.append({"kind": "낱말", "word": m.group(0), "nums": nn, "a": a, "b": b})
    # 숫자 약속이 낱말 약속 범위와 겹치면 낱말 약속에 합친다(숫자 약속을 뺀다). 낱말 약속끼리는 합치지 않는다
    out = [o for o in out if not any(o["a"] < w["b"] and o["b"] > w["a"] for w in words)] + words
    for o in out:
        o["frag"] = text[o["a"]:o["b"]].strip()
    return sorted(out, key=lambda o: o["a"])


def _split_doc(text):
    """문서를 문장(마침표·줄바꿈)으로. 숫자 없는 문장도 남긴다(crosscheck.doc_sentences는 숫자 있는 것만)."""
    return [x.strip(" -·\t") for x in re.split(r"(?<=[.!?。])\s+|\n+", text or "") if x.strip(" -·\t")]


# 마디 자르기 (구현기록 188): 세미콜론과 "~이고/~이며/~하고/~하며/~되고/~되며/~으며" 뒤(쉼표가 붙어도) 빈칸에서 자른다.
# 쉼표만으로는 자르지 않는다 (#163 자기 리뷰, 12/2): 쉼표는 한 약속 안에서도 찍힌다. 제안서 "유지보수는 설치 후, 무상으로 제공한다"를
# 쉼표에서 자르면 '무상' 마디가 "무상으로 제공한다"만 남아 발표 "유지보수를 무상으로 해 드립니다"와 다른 낱말이 안 겹쳐 RC5 오탐이 났다.
# 받아쓰기(STT)가 붙이는 쉼표도 위치가 들쭉날쭉해 말 쪽도 같은 규칙. 쉼표로만 나뉜 두 약속은 develop처럼 문장 단위로 본다(나빠지지 않음)
# 낱말 약속(무상 등)은 문장 전체가 아니라 그 약속이 든 마디끼리 맞춰 본다 — 12/1 디지털새싹 가상 세트에서 발표 "참가비는 전액 무상이고
# 수료생 전원에게 태블릿을 무상으로 지급합니다"의 두 번째 '무상'(태블릿)이 제안서 "참가비는 전액 무상이며, 노트북·태블릿은 대여 키트로
# 제공"의 '무상'(참가비)과 같은 약속으로 넘어가 심은 RC5를 놓쳤다. 연결 어미 목록은 디새·한빛 발표 말투에서 나온 것만 [설계값]
CLAUSE_CUT = re.compile(r"[;；]\s*|(?<=이고|이며|하고|하며|되고|되며|으며)[,，]?\s+")
# "점검을 실시하며, 비용은 무상"에서 비용은 바로 앞의 점검을 받는다.
# "교육 비용은 무상"처럼 새 대상이 나오면 별도 마디로 둔다.
COST_CONTINUATION = re.compile(r"(?:(?:그|해당)\s+)?(?:비용|요금)(?:은|는|이|가)(?=\s)")
SUBJECT_NOUN = re.compile(r"(?<![가-힣A-Za-z0-9])([가-힣A-Za-z0-9]{2,}?)(?:은|는|이|가|을|를|도)(?=\s|[.,;]|$)")


def _clause_spans(text):
    start = 0
    for cut in CLAUSE_CUT.finditer(text):
        if COST_CONTINUATION.match(text, cut.end()):
            continue
        yield start, cut.end()
        start = cut.end()
    yield start, len(text)


def _clause_at(text, a, b):
    """text[a:b](약속 조각)가 든 마디. 조각이 마디 경계를 넘으면 걸친 마디를 모두 이어 준다."""
    return "".join(text[lo:hi] for lo, hi in _clause_spans(text) if lo < b and a < hi)


def _same_clause(sentence, promise, doc_sentence):
    """낱말 약속이 문서 문장 안 '같은 약속 낱말이 든 마디'와 다른 낱말도 1개 이상 겹치나.

    말한 마디에서 약속 낱말 말고 남는 낱말이 없으면("무상입니다") 가릴 근거가 없어 문장 단위 판정(True)을 그대로 둔다."""
    if "a" not in promise:
        return True
    ctx = C.stems(_clause_at(sentence, promise["a"], promise["b"])) - C.stems(promise["word"])
    if not ctx:
        return True
    word = llm.norm(promise["word"])
    ctx = ctx - {"제공", "진행", "실시"} or ctx
    for lo, hi in _clause_spans(doc_sentence):
        clause = doc_sentence[lo:hi]
        if word in llm.norm(clause) and ctx & C.stems(clause):
            return True
    return False


def find_in_doc(sentence, promise, doc_sents):
    """약속 하나가 문서(제안서) 문장에 있나. 출력: (있는 문장 또는 None, 가장 가까운 문장 또는 None, 겹친 낱말 수).

    같은 약속으로 보는 문서 문장 (설계 5절 "숫자·낱말이 겹치는 제안서 문장"):
      ① 말한 문장과 낱말(crosscheck.stems, 앞 2글자)이 1개 이상 겹치고
      ② 약속에 숫자가 있으면 그 숫자(값·단위)가 모두 그 문서 문장에 있고, 숫자가 없으면 약속 낱말(무상 등)이 그 문장에 있음
         + 그 낱말이 든 마디끼리 다른 낱말이 1개 이상 겹침(_same_clause, 구현기록 188 — 한 문장에 '무상'이 두 대상에 붙을 때)
    예: 말 "무상 유지보수 2년" ↔ 제안서 "무상 유지보수 1년" → ①은 맞지만 ②(2년)가 없어 "찾지 못함", 가장 가까운 문장으로 보여 줌
    낱말 1개 기준은 숫자 대조(check_numbers)와 같은 값(근거 기록 없음, 구현기록 5·7)
    """
    spoken = sentence
    if promise.get("kind") == "낱말" and not promise["nums"] and "a" in promise:
        spoken = _clause_at(sentence, promise["a"], promise["b"])
    st = C.stems(spoken)
    # 낱말 하나만 겹쳐도 '태블릿은'처럼 명시된 대상이 문서 한 곳에서 정확히 확인되면 비교 근거로 쓴다.
    subjects = {n for n in SUBJECT_NOUN.findall(spoken) if len(n) >= 3} if not promise["nums"] else set()
    word = llm.norm(promise["word"])
    best, best_o, near = None, 0, None
    near_rank, tied = (0, 0), False
    for d in doc_sents:
        o = len(st & C.stems(d))
        if o < 1:
            continue
        doc_words = {C.JOSA.sub("", w) for w in re.findall(r"[가-힣A-Za-z0-9]+", d)} if subjects else set()
        rank = (len(subjects & doc_words), o)
        if rank > near_rank:
            near, near_rank, tied = d, rank, False
        elif rank == near_rank and d != near:
            tied = True
        if promise["nums"]:
            have = C.numbers_in(d)
            ok = all(any(abs(hv - v) < 1e-6 and hu == u for hv, hu, _ in have) for v, u in promise["nums"])
        else:
            ok = bool(word) and word in llm.norm(d) and _same_clause(sentence, promise, d)
        if ok and o > best_o:
            best, best_o = d, o
    if best is None and promise.get("kind") == "24시간":
        # "24시간"은 값이 그 자체로 약속(운영 시간)이라 제안서가 표 한 칸("저녁·주말 응대 | 불가 | 24시간")에만 적어도 같은 약속이다.
        # 11/30 녹화 6편 중 1편에서 말한 문장과 표 줄의 낱말이 하나도 안 겹쳐 "제안서 밖 약속" 오탐이 났다 → 24시간은 낱말 겹침 없이
        # 숫자(24·시간)만 있으면 찾은 것으로 본다. 다른 숫자 약속(N명 투입·N개월 안에)은 같은 숫자가 다른 뜻으로 자주 나와 그대로 둔다 (구현기록 168)
        for d in doc_sents:
            if any(abs(hv - 24) < 1e-6 and hu == "시간" for hv, hu, _ in C.numbers_in(d)):
                best, best_o = d, len(st & C.stems(d))
                break
    # 낱말 겹침 2개 미만일 때는 마디의 대상 명사가 한 문장에만 정확히 맞아야 비교 근거를 붙인다.
    subject_hits, near_o = near_rank
    if near_o < CLOSEST_MIN and (not subject_hits or tied):
        near = None
    return best, near, (best_o if best else near_o)


def check_promises(project, sents):
    """RC5. 입력: 발화 문장, proposal_text(제안서), rfp_text(참고 표시용).

    출력 items: {where: "speech", t, quote(말한 문장), frag(약속 조각), kind, why, flag: True,
                 closest: 가장 가까운 제안서 문장(없으면 None), in_rfp: RFP 문장에는 있나}
    제안서가 요약본이면 찾지 못한 약속이 많이 뜬다(설계 5절 오탐 위험 중간) → proposal_chars(제안서 글자 수)를 함께 낸다.
    제안서가 없으면 "확인 안 함"(발표 자료와 맞대면 '제안서 밖'이 아니라 다른 점검이 된다).
    """
    p = project or {}
    prop = p.get("proposal_text") or ""
    if not prop.strip():
        return _check("RC5", "제안서 밖 약속", ST_SKIP, "제안서를 넣지 않아 점검하지 않음", proposal_chars=0)
    if not sents:
        return _check("RC5", "제안서 밖 약속", ST_SKIP, "발화가 없어 점검하지 않음", proposal_chars=len(prop))
    docs, rfp = _split_doc(prop), _split_doc(p.get("rfp_text") or "")
    items, seen = [], set()
    for s in sents:
        for pr in promises_in(s["text"]):
            found, near, _ = find_in_doc(s["text"], pr, docs)
            if found:
                continue
            clause = _clause_at(s["text"], pr["a"], pr["b"]).strip(" ,;，；.")
            word_only = pr["kind"] == "낱말" and not pr["nums"]
            key = (llm.norm(pr["frag"]), s["start"], clause if word_only else "")
            if key in seen:
                continue
            seen.add(key)
            in_rfp = find_in_doc(s["text"], pr, rfp)[0] is not None if rfp else False
            # clause: 약속이 든 마디(구현기록 188). 낱말 약속은 조각이 '무상' 한 낱말이라 질문 재료가 무엇이 무상인지 보이려고 쓴다
            items.append({"where": "speech", "t": s["start"], "quote": s["text"], "frag": pr["frag"], "kind": pr["kind"],
                          "clause": clause, "word_only": word_only, "flag": True, "closest": near, "in_rfp": in_rfp,
                          "why": f"제안서에서 찾지 못한 약속 '{pr['frag']}'" + (" (RFP에는 있음)" if in_rfp else "")})
    st = _status(items)
    msg = (f"제안서에서 찾지 못한 약속 {len(items)}곳" if st == ST_FLAG else "말한 약속 표현을 모두 제안서 문장에서 찾음")
    return _check("RC5", "제안서 밖 약속", st, msg, items, proposal_chars=len(prop),
                  limits="제안서 글이 요약본이면 찾지 못한 약속이 더 많이 뜸")


# ── RC6 공식 용어 (구현기록 141) ─────────────────────────────
# 새 규칙 없음: crosscheck.check_terms 결과(공식 용어를 썼나는 코드, 다른 이름은 AI 후보 + 코드 인용 확인)를 묶어 보인다
def check_terms_group(terms):
    """RC6. 입력: report.terms(check_terms 결과, 없으면 None). 출력 items: 안 쓴 용어, 다른 이름으로 부른 곳(시각·인용).
    다른 이름 status가 "판정 불가 — 사람 확인"(받아 적기 확신값 낮음, 구현기록 131)이면 why에 그렇게 적는다."""
    if not terms or not terms.get("terms"):
        return _check("RC6", "공식 용어", ST_SKIP, "공식 용어가 없거나 용어 점검(AI 판정)을 하지 않아 점검하지 않음")
    items = []
    pending = []
    for r in terms["terms"]:
        if r.get("status") == C.ST_UNSURE and not r.get("variants"):
            pending.append(r["term"])
            continue
        for v in r.get("variants") or []:
            unsure = v.get("status") == C.ST_UNSURE
            items.append({"where": "speech", "t": v.get("t"), "quote": v.get("quote", ""), "term": r["term"], "name": v["name"],
                          "flag": True, "status": v.get("status"),
                          "why": f"'{v['name']}'(으)로 부름 — 공식 용어 '{r['term']}'" + (" (받아 적기 확신값 낮음 — 판정 불가)" if unsure else "")})
        if not r.get("used") and not r.get("variants"):
            items.append({"where": None, "term": r["term"], "flag": True, "why": f"공식 용어 '{r['term']}'를 발표에서 쓰지 않음"})
    st = _status(items)
    detail = f"{len(items)}곳" if st == ST_FLAG else "공식 용어를 그대로 씀"
    if pending:
        detail = (f"{len(items)}곳 · " if items else "") + "판정 보류: " + ", ".join(pending)
        if not items:
            st = ST_SKIP
    return _check("RC6", "공식 용어", st, detail, items,
                  limits="영어 용어를 소리대로 받아 적으면 다른 이름으로 잡힐 수 있음")


# ── [E3] 규정 대상 자동 후보 (구현기록 201) ──────────────────
# 왜: RC1(PM)·RC3(회사 식별)은 발표 건의 pm_name·company_names 칸이 있어야 돈다. 팀 앱에는 이 칸을 넣는 화면이 없어 늘 "확인 안 함"이었다
#     (계획 9-1: 확인 칸은 있으면 좋음, 엔진 자동 후보는 반드시). → 제안서 글에서 코드로 후보를 찾는다(LLM 없음).
# 방법: PM = "사업 책임자(PM)"·"PM" 바로 뒤의 사람 이름(한글 2~4자, 직함은 뗌) / 회사 = "주식회사 X"·"(주)X"·"㈜X"·"X 주식회사" → 짧은 이름 X.
#   사용자가 넣은 값이 있으면 그것만 쓴다(자동 후보는 빈 칸만 채움). 점검 결과에 auto 칸(찾은 값·원문)을 남겨 화면이 "자동 후보"라고 보일 수 있게
# 한계: 표 칸이 어긋나 뽑힌 글(이름이 다른 줄)은 못 찾음. 경쟁사(RC4)는 제안서에 없어 자동 후보 없음 — 비교+낮춤 표현은 지금처럼 이름 없이 봄
_PM_RE = re.compile(r"(?:사업\s*책임자|총괄\s*책임자|프로젝트\s*매니저)\s*(?:\(\s*PM\s*\))?\s*[:：|]?\s*(?P<n>[가-힣]{2,4})(?=[\s,|)(·]|$)"
                    r"|(?<![A-Za-z])PM\s*[:：|]?\s*(?P<m>[가-힣]{2,4})(?=[\s,|)(·]|$)")
_NOT_NAME = {"직접", "발표", "선정", "지정", "변경", "이름", "성명", "경력", "역할", "투입", "포함", "책임", "담당", "필수", "이상", "본인"}
# PM 이름이라는 긍정 근거 (지원 님 #231 재리뷰 3, 구현기록 207): 줄·칸 끝에 온 "자격"·"요건" 같은 요건 제목을 이름으로 잡던 것.
#   ① 흔한 한국 성씨로 시작(국가통계 성씨 상위 — 100위 밖 성씨는 놓칠 수 있음, 놓치면 "확인 안 함"이라 안전한 쪽)
#   ② 요건·서류 제목 낱말이 아님. 둘 다 맞아야 후보. 첫 후보가 걸러지면 다음 "사업 책임자(PM) …"를 계속 본다
_SURNAMES = set("김이박최정강조윤장임한오서신권황안송류전홍고문양손배백허유남심노하곽성차주우구민진나지엄채원천방공현함변염여추도소석선설마길연위표명기반라왕금옥육인맹제모남궁탁국어은편용예봉경봉사부가복태목형피두감음빈동온호범좌팽승간상시갈단견당화창")
_REQ_WORDS = {"자격", "요건", "제출", "서류", "경력", "등급", "기준", "조건", "사항", "업무", "역할", "선임", "배치", "기술", "인력", "평가", "증빙",
              "충족", "해당", "이상", "미만", "필수", "우대", "명시", "기재", "작성", "구성", "제안", "사업", "책임", "관리", "교체", "변경",
              # 지원 님 #231 재리뷰 4(구현기록 208): 성씨 글자로 시작하는 PM 문단 낱말 — "권한"(권)·"부재"(부)를 이름으로 잡았다
              "권한", "부재", "공석", "미정", "겸임", "대리", "대행", "임명", "지정", "선정", "승인", "보고", "결정", "정보", "현황", "연락",
              "소속", "직위", "직급", "성명", "학력", "전담", "상주", "투입", "참여", "수행", "교육", "보안", "안전", "품질", "일정", "위임",
              "위원", "협의", "조정", "통제", "주관", "총괄", "지휘", "감독", "검토", "확인", "부여", "부서", "부문", "고객", "기간", "신규",
              "조직", "전문", "경험", "이력", "실적", "자료", "문서", "양식", "별첨", "첨부", "참조", "아래", "하기", "다음", "없음", "미기재"}


_COMPOUND = ("남궁", "황보", "제갈", "선우", "독고", "사공", "서문")
_PM_TITLE_AFTER = re.compile(r"\s*(?:PM|님|책임|수석|선임|이사|상무|전무|부장|차장|과장|팀장|대표|본부장|센터장|위원|박사)(?![가-힣])")


def _looks_like_name(n):
    if len(n) == 4 and not n.startswith(_COMPOUND):
        return False  # 4자는 복성만 — "인수인계"·"현장투입" 같은 문단 제목(재리뷰 5)
    return n[0] in _SURNAMES and n not in _REQ_WORDS and not any(w in n for w in ("자격", "요건", "서류", "경력"))


# PM 이름 바로 뒤: 칸·줄 끝이거나 직함 (구현기록 206)
_PM_AFTER = re.compile(r"\s*(?:$|[\n|,·)(/]|(?:PM|님|책임|수석|선임|이사|상무|전무|부장|차장|과장|팀장|대표|본부장|센터장|위원|박사)(?![가-힣]))", re.M)
_OWN_ROLE = re.compile(r"제안\s*사|제안\s*업체|주관\s*(?:사|기관|업체)|대표\s*(?:사|수급)|당사|우리\s*회사")
_OTHER_ROLE = re.compile(r"협력\s*(?:사|업체)|하도급|공동\s*수급|구성원|참여\s*(?:사|업체)|컨소시엄\s*구성|파트너")
_CO_RE = re.compile(r"(?:주식회사|\(주\)|㈜)\s*(?P<a>[가-힣A-Za-z0-9]{2,15})|(?P<b>[가-힣A-Za-z0-9]{2,15})\s*(?:주식회사|\(주\)|㈜)")


def auto_targets(project):
    """제안서(+회사 소개) 글 → {"pm_name": {value, quote}|None, "company_names": {value: [..], quote}|None}."""
    p = project or {}
    text = "\n".join(str(p.get(k) or "") for k in ("proposal_text", "company_text"))
    # PM 후보 고르기 (지원 님 #231 재리뷰 5, 구현기록 210 — 낱말 목록을 늘리는 대신 근거의 세기로 고른다):
    #   센 근거 = "사업 책임자(PM) 김하늘"처럼 역할 말 + 이름 / 약한 근거 = "PM 김하늘"(문단 제목 "PM 인수인계"·"PM 현장투입"과 모양이 같음).
    #   ① 센 근거가 있으면 그것만 본다 — 서로 다른 이름이 둘 이상이면 확정하지 않음(RC1 보류)
    #   ② 센 근거가 없으면 약한 근거는 "PM: 김하늘"·"PM | 김하늘"처럼 칸 구분이 있거나 뒤에 직함이 붙을 때만
    #   이름 꼴: 흔한 성씨로 시작, 요건 낱말 아님, 2~3자(복성 남궁·황보·제갈·선우·독고·사공·서문만 4자), 뒤가 칸·줄 끝이나 직함
    strong, weak = [], []
    for m in _PM_RE.finditer(text):
        n = TITLE_TAIL.sub("", m.group("n") or m.group("m") or "")
        if len(n) < 2 or n in _NOT_NAME or not _looks_like_name(n) or not _PM_AFTER.match(text, m.end()):
            continue
        cand = {"value": n, "quote": _clip(text, m.start(), m.end())}
        if m.group("n"):
            strong.append(cand)
        elif re.match(r"\s*[:：|]", text[m.start() + 2:m.start() + 6]) or _PM_TITLE_AFTER.match(text, m.end()):
            weak.append(cand)
    pool = strong or weak
    names = list(dict.fromkeys(c["value"] for c in pool))
    pm = pool[0] if len(names) == 1 else None
    # 회사: 모든 법인 이름을 모아 역할로 고른다 (지원 님 #231 리뷰 P2, 구현기록 203 — "협력사: 주식회사 나무솔" 다음 줄
    #   "제안사: 주식회사 큐랩"에서 첫 이름(나무솔)을 제안사로 확정해 RC3가 "걸린 곳 없음"이 됨).
    #   ① 같은 줄 이름 앞에 제안사·주관사·대표사 같은 역할 말 → 그 회사 ② 역할 말이 없으면 협력사·하도급 등으로 표시된 이름을 빼고
    #   남은 회사가 하나뿐일 때만 ③ 그래도 여럿이면 확정하지 않음(company_names None, candidates에 후보) → RC3 "확인 안 함 + 후보 안내"
    found, prev_end = [], 0
    for m in _CO_RE.finditer(text):
        short = m.group("a") or m.group("b")
        short = C.JOSA.sub("", short) if len(short) > 2 else short  # "큐랩이"·"나무솔과" → 이름만
        # 역할 말은 이 이름과 같은 칸에서만 본다(지원 님 재리뷰 1): 줄 시작·칸 구분(| ; , 탭)·앞 회사 이름 뒤 중 가장 가까운 곳부터.
        #   "제안사: 주식회사 큐랩 | 협력사: 주식회사 나무솔"에서 나무솔이 앞 칸의 "제안사"를 물려받지 않게. 칸에 둘 다 있으면 이름에 가까운 쪽
        cell = max(text.rfind("\n", 0, m.start()), *(text.rfind(ch, 0, m.start()) for ch in "|;,\t"), prev_end - 1) + 1
        head = text[cell:m.start()]
        mo = [x.end() for x in _OWN_ROLE.finditer(head)]
        mt = [x.end() for x in _OTHER_ROLE.finditer(head)]
        role = None if not (mo or mt) else "own" if (mo and (not mt or mo[-1] > mt[-1])) else "other"
        prev_end = m.end()
        found.append({"short": short, "full": re.sub(r"\s+", " ", m.group(0)).strip(), "quote": _clip(text, m.start(), m.end()),
                      "role": role})
    co, candidates = None, []
    # 제안사 역할 회사가 서로 다르게 둘 이상이면(제안사 큐랩 · 주관사 나무솔) 확정하지 않는다(지원 님 재리뷰 1). 같은 회사 반복은 하나로
    own = list(dict.fromkeys(f["short"] for f in found if f["role"] == "own"))
    rest = list(dict.fromkeys(f["short"] for f in found if f["role"] != "other"))
    name = own[0] if len(own) == 1 else (None if own else (rest[0] if len(rest) == 1 else None))
    pick = next((f for f in found if f["short"] == name), None) if name else None
    if pick:
        # 짧은 이름만: "큐랩"이 "주식회사 큐랩" 안에서도 낱말 전체로 잡혀, 정식 이름까지 넣으면 같은 곳을 두 번 센다
        co = {"value": [pick["short"]], "full": pick["full"], "quote": pick["quote"]}
    elif found:
        candidates = list(dict.fromkeys(f["short"] for f in found))
    return {"pm_name": pm, "company_names": co, "company_candidates": candidates}


def _with_auto(project):
    """빈 칸(pm_name·company_names)만 자동 후보로 채운 발표 건 사본 + 채운 것 목록."""
    p = dict(project or {})
    got = auto_targets(p)
    used = {}
    if not str(p.get("pm_name") or "").strip() and got["pm_name"]:
        p["pm_name"] = got["pm_name"]["value"]
        used["pm_name"] = got["pm_name"]
    if not names_list(p.get("company_names")) and got["company_names"]:
        p["company_names"] = got["company_names"]["value"]
        used["company_names"] = got["company_names"]
    return p, used


# ── 묶기 ────────────────────────────────────────────────────
def check_all(project, sents, duration, terms=None, start=0.0):
    """규정 점검 6가지를 묶어 report.rule_checks로. 발표 건이 없으면 None(숫자 대조 crosscheck와 같은 규칙).

    출력: {"in_score": False, "checks": [RC1~RC6], "flagged": 걸린 점검 수, "skipped": 확인 안 한 점검 수, "note"}
    [E3] pm_name·company_names가 비면 제안서에서 찾은 후보로 점검하고, 그 점검에 auto {칸: 값, quote} 를 붙인다
    """
    if not project:
        return None
    project, used = _with_auto(project)  # [E3] 빈 칸만 제안서에서 찾은 후보로
    many = [] if names_list(project.get("company_names")) else auto_targets(project).get("company_candidates") or []
    rc3 = (_check("RC3", "회사 식별", ST_SKIP, f"제안서에 회사가 여럿({', '.join(many)}) — 우리 회사를 정하지 못해 점검하지 않음. "
                  "회사명을 넣으면 점검함", candidates=many) if many else check_company(project, sents))
    checks = [check_pm(project), check_time(project, duration, start), rc3,
              check_competitor(project, sents), check_promises(project, sents), check_terms_group(terms)]
    # [E3] 자동 후보를 쓴 점검에 표시: auto = 찾은 값·원문, 문구 끝에 "(제안서에서 찾은 후보)"
    for c in checks:
        key = {"RC1": "pm_name", "RC3": "company_names"}.get(c["id"])
        if key in used:
            c["auto"] = {key: used[key]["value"], "quote": used[key]["quote"]}
            if key == "pm_name" and not str(project.get("presenter_name") or project.get("presenter_role") or "").strip():
                # 발표자 입력이 없으면 대조가 아니라 알림: "발표자 이름이 비어 대조하지 못함"보다 무엇을 볼지 말한다
                c["message"] = f"제안서의 PM 후보 {used[key]['value']} — 발표자가 PM인지 확인해 보세요"
            c["message"] += " (제안서에서 찾은 후보)"
    return {"in_score": False, "checks": checks,
            "flagged": sum(c["status"] == ST_FLAG for c in checks), "skipped": sum(c["status"] == ST_SKIP for c in checks),
            "note": "점수에 넣지 않음. 감점 여부는 공고·평가위원이 정함 — 엔진은 위치만 보임"}
