"""숫자의 조건·뜻이 바뀌었는지 코드로 확인한다 (W-E2, 12/3 작업문서 F6·C7·W8 E12).

왜: 대본 다시 쓰기(script_rewrite)는 숫자 값·단위만 확인했다. 그래서 숫자는 같아도 뜻이 바뀐 수정안이 통과했다.
    예) "정답률 기준은 95% 이상" → "정답률 95%를 달성했다"(기준을 실적으로), "미달 항목은 확대하지 않는다" → "확대한다"(부정).
    제안 발표에서 기준과 실적, 조건의 방향을 바꿔 말하면 평가위원 질문으로 바로 이어진다(한빛시 12/2 90%↔95%).
    같은 검사를 부분 연습(W-E3 C6)이 원문 조건 대 실제 발언(content), 고른 대사 대 실제 발언(line_check)에 쓴다.
무엇을: 원문을 문장(사실) 단위로 나눠, 문장마다 아래를 뽑고 새 글의 가장 비슷한 문장(또는 이어진 두 문장)과 맞춘다.
  - 숫자: crosscheck.numbers_in의 (값, 단위). 같은 값·단위가 새 글에 없으면 누락, 같은 단위의 다른 값이 있으면 변경
          "1개 부서" ↔ "한 부서"처럼 고유어 수는 같은 값으로 본다(뒤 낱말이 같을 때만)
  - 경계: 숫자 바로 뒤의 이상·이하·미만·초과·이내·안쪽·까지, 숫자 뒤 "에 못 미치/미달"(= 미만). 빠지면 누락, 다르면 변경
  - 부정: 않·없·못·안·불가·아니·제외·금지. "못 미치다"는 경계라 부정에서 뺀다. 원문과 새 글이 다르면 변경
  - 기준·실적: 원문이 기준·목표·예상(현재·미래형)인데 새 글이 과거형 실적("…했습니다", "달성")이면 변경. 반대도 변경
  - 범위: 전체·모든·전부·일부·평균·누적·최대·최소·미달·해당. 원문에 없던 말이 생기면 "새로 주장", 있던 말이 빠지면 누락
  - 숫자가 없어도 경계·부정+범위가 있는 문장("미달 항목은 확대하지 않습니다")은 따로 지킬 사실로 본다
  - "못 미치다"·"미치지 못하다"·숫자 뒤 "미만"과 "미달"은 같은 말로 본다(조치의 "하지 않는다"는 부정으로 따로 지킴, #403 F6)
판정: 맞는 문장을 못 찾으면 누락(문장째). 원문에 지킬 사실이 없거나 새 글이 비면 ok None(판단 보류)
한계: 낱말 목록 규칙이라 목록 밖 표현("밑돌다", "웃돌다")은 못 본다. 의미가 같은 다른 낱말("늘다"↔"증가")은 문장 맞추기가
      글자 겹침이라 짧은 문장에서 놓칠 수 있다. 지표가 바뀐 것(정답률 95% → 응답률 95%)은 문장 맞추기 점수로만 간접 반영
"""
import re

from . import crosscheck, llm

# ── 낱말 목록 [설계값: W8 E12 사례 14개 + 한빛시 자료의 조건 문장] ─────────────────────────────
_BOUND_AFTER = [  # 숫자 바로 뒤(몇 글자 안)에 오는 경계 → 기호
    (re.compile(r"^\s*(?:을|를|이|가|은|는|의)?\s*(이상|부터)"), "이상"),
    # "안쪽으로·안쪽이면"도 이내와 같은 말(#403 F6: "삼 분 안쪽으로" → "삼 분 이내로"가 경계 변경으로 거절됨).
    # "2층 안쪽", "3번 안쪽 자리"처럼 장소를 뜻하는 안쪽은 경계가 아니라서 뒤에 으로·이면이 올 때만 본다(#405 승민 님 리뷰)
    (re.compile(r"^\s*(?:을|를|이|가|은|는|의)?\s*(이하|이내|까지|안쪽(?:으로|이면|이라면)|안으로|안에)"), "이하"),
    (re.compile(r"^\s*(?:에|을|를|이|가)?\s*(미만|못\s*미치|미치지\s*못|미달|안\s*되)"), "미만"),
    # "넘게·넘는"은 그 값을 포함하지 않음(초과) — "95% 이상" ↔ "95% 넘게"는 정확히 95%일 때 뜻이 다름(#328 지원 님 리뷰 2)
    (re.compile(r"^\s*(?:을|를|이|가|은|는)?\s*(초과|넘(?:는|으면|을|어|게)?)"), "초과"),
]
_BOUND_WORDS = re.compile(r"이상|이하|미만|초과|이내|못\s*미치|미치지\s*못|미달")
_NEG = re.compile(r"않|없|(?<!\S)안\s|(?<!\S)못\s*(?!미치)|불가|아니|제외|금지")
_NOT_NEG = re.compile(r"못\s*미치|미치지\s*못")  # 경계(미만)라 부정으로 세지 않음 ("90%에 미치지 못하면" — 한빛시 1차 발언)
# 과거형 실적: "줄였습니다", "달성했습니다", "기록했다", "됐습니다" / 명사로 끝나는 "95% 달성"(목표 표지가 없을 때)
_PLAN = re.compile(r"목표|기준|예정|계획|예상|하겠|할\s*것|ㄹ\s*것|도록|이어야|해야|되어야|돼야|것으로\s*(?:봅|보|예상|전망)")
_SCOPE = ("전체", "모든", "전부", "일부", "평균", "누적", "최대", "최소", "미달", "해당")
_NATIVE = {1: "한|하나", 2: "두|둘", 3: "세|셋", 4: "네|넷", 5: "다섯", 6: "여섯", 7: "일곱", 8: "여덟", 9: "아홉", 10: "열"}
_SENT_SPLIT = re.compile(r"(?<=[.?!。])\s+|\n+|(?<=다)\s+(?=\S)|(?<=요)\s+(?=\S)")
MATCH_MIN = 0.2  # 문장 맞추기 최소 점수(글자 두 개 묶음 겹침) [설계값: E12 정상 의역 4개가 0.3~0.6, 다른 문장끼리는 0.1 아래]


def _norm_text(t):
    """비교 전에 같은 말로 맞춤: '못 미치' → '미달'(작업문서 W-E2: 동치), 천 단위 쉼표 제거."""
    t = re.sub(r"(?<=\d),(?=\d{3})", "", t or "")
    return t


def sentences(text):
    """글 → 문장 목록(빈 문장 뺌). 마침표·줄바꿈·'…다 '·'…요 ' 뒤에서 자른다."""
    return [s.strip() for s in _SENT_SPLIT.split(_norm_text(text)) if s and s.strip()]


def _bound(sent, end):
    tail = sent[end:end + 12]
    for pat, sym in _BOUND_AFTER:
        if pat.search(tail):
            return sym
    return None


def _next_word(sent, end):
    m = re.match(r"\s*([가-힣A-Za-z]{2,})", sent[end:])
    return m.group(1) if m else None


_PARTICLE = re.compile(r"(으로|에서|은|는|이|가|을|를|의|에|도|과|와|로)$")


def _metric(sent, a):
    """숫자 바로 앞의 지표 낱말(조사 뗌). 예 "정확도는 90%" → "정확도". 없으면 None."""
    toks = re.findall(r"[가-힣A-Za-z]{2,}", sent[:a])
    if not toks:
        return None
    t = _PARTICLE.sub("", toks[-1])
    return t if len(t) >= 2 else None


def _metric_in(hit, a, metrics):
    """새 글에서 위치 a의 숫자 앞에 가장 가까이 나온 원문 지표 낱말."""
    best, at = None, -1
    for m in metrics:
        i = hit.rfind(m, 0, a)
        if i > at:
            best, at = m, i
    return best


def _is_neg(sent):
    return bool(_NEG.search(_NOT_NEG.sub(" ", sent)))


# 결과를 말하는 동사(과거형): 앞에 '기준'·'목표'가 있어도 실적 서술 — "기준인 95% 이상을 달성했습니다"(#328 지원 님 재리뷰)
_RESULT = re.compile(r"달성\s*(?:했|하였|됐|되었|해\s*냈|함)|기록(?:했|하였)|이뤘|이루었|거뒀|거두었|줄(?:었|였)|늘(?:었|렸)|"
                     r"올(?:랐|렸)|떨어졌|낮췄|높였|넘(?:었|겼)|나왔")
_PAST = re.compile(r"(었|았|였|했|됐|웠|켰|렸|췄|쳤)(습니다|다|어요|죠|고|으며|는데)")
# 기준을 정하는 말 — 과거형이어도 기준 설명("기준을 95% 이상으로 정했습니다")
_SET = re.compile(r"목표|기준|정했|정하였|설정|두었|뒀|잡았")
_DAL_NOUN = re.compile(r"달성(?!\s*(?:목표|기준|하겠|할|해야|하도록|을\s*목표|했|하였|됐|되었|해\s*냈|함))")


def _mode(sent):
    """'actual'(실적) / 'plan'(기준·목표·예상·현재형).

    실적: ① 결과 동사 과거형(달성했·줄였·늘었·기록했 …) — '기준'·'목표'가 앞에 있어도
         ② 그 밖의 과거형인데 기준·목표를 정하는 말이 없음
         ③ 명사로 끝나는 "95% 달성"인데 앞에 목표·기준이 없음
    """
    if _RESULT.search(sent):
        return "actual"
    if _PAST.search(sent) and not _SET.search(sent):
        return "actual"
    m = _DAL_NOUN.search(sent)
    if m and not re.search(r"목표|기준", sent[:m.start()]):
        return "actual"
    return "plan"


def _scope(sent):
    s = sent.replace(" ", "")
    found = {w for w in _SCOPE if w in s}
    if re.search(r"못\s*미치|미치지\s*못", sent):
        found.add("미달")
    # 숫자 바로 뒤 경계가 미만(미만·미달·못 미치·미치지 못)이면 "미달"과 같은 뜻으로 센다(#403 F6).
    # 전에는 "90%에 미치지 못하면"만 범위 미달이 되고 "90% 미만이면"은 아니어서, 같은 뜻으로 고친 글이
    # "빠짐: 범위: 미달"로 거절됐다(W9 제안 30, AI로 고치기 3번 연속). 원문(fact)·새 글(compare의 hit) 모두 이 함수를 쓴다
    if _minus_bound(sent):
        found.add("미달")
    return found


def _minus_bound(sent):
    """숫자 바로 뒤 경계가 미만인 곳이 있으면 참 — 범위 "미달"이 글에 쓴 말이 아니라 경계에서 왔는지 가릴 때 쓴다."""
    return any(_bound(sent, b) == "미만" for _, _, _, _, b in crosscheck._scan(sent))


def _written_minus(sent):
    """숫자 경계 밖에서 따로 쓴 "미달"(미달·못 미치·미치지 못) — "기준에 못 미치는 항목", "미달 항목".
    "90%에 미치지 못하면"처럼 숫자 바로 뒤 경계는 숫자 비교가 지키므로 가린 뒤 찾는다."""
    for _, _, _, _, b in reversed(crosscheck._scan(sent)):
        tail = sent[b:b + 12]
        for pat, sym in _BOUND_AFTER:
            m = pat.search(tail)
            if m:
                if sym == "미만":
                    sent = sent[:b] + " " * m.end() + sent[b + m.end():]
                break
    return "미달" in sent.replace(" ", "") or bool(re.search(r"못\s*미치|미치지\s*못", sent))


def fact(sent):
    """문장 하나의 사실: 숫자(값·단위·원문·경계·뒤 낱말)·부정·기준/실적·범위. 지킬 것이 없으면 None."""
    nums = []
    for v, u, frag, a, b in crosscheck._scan(sent):
        nums.append({"v": v, "u": u, "frag": frag, "bound": _bound(sent, b), "noun": _next_word(sent, b),
                     "a": a, "metric": _metric(sent, a)})
    neg, scope = _is_neg(sent), _scope(sent)
    has_bound = bool(_BOUND_WORDS.search(sent))
    if not nums and not has_bound and not (neg and scope):
        return None
    return {"sent": sent, "nums": nums, "neg": neg, "mode": _mode(sent), "scope": scope}


def facts(text):
    return [f for f in (fact(s) for s in sentences(text)) if f]


def _grams(t):
    t = llm.norm(t)
    return {t[i:i + 2] for i in range(len(t) - 1)} or {t}


def _score(a, b):
    ga, gb = _grams(a), _grams(b)
    return len(ga & gb) / len(ga | gb) if ga and gb else 0.0


def _windows(sents):
    """새 글 문장 하나 또는 이어진 두 문장(한 문장을 둘로 나눠 쓴 경우)."""
    out = list(sents)
    out += [f"{a} {b}" for a, b in zip(sents, sents[1:])]
    return out


def _best(f, cands):
    """원문 사실에 가장 맞는 새 글 조각. 같은 숫자가 있으면 가산. 없으면 None."""
    best, top = None, 0.0
    vals = {(n["v"], n["u"]) for n in f["nums"]}
    for c in cands:
        s = _score(f["sent"], c)
        if vals and any((v, u) in vals for v, u, _ in crosscheck.numbers_in(c)):
            s += 0.3
        if s > top:
            best, top = c, s
    return best if top >= MATCH_MIN else None


def _has_native(text, v, noun):
    """'1개 부서' ↔ '한 부서'처럼 고유어 수 + 같은 낱말이 있는가."""
    words = _NATIVE.get(int(v)) if float(v).is_integer() else None
    return bool(words and noun and re.search(rf"(?<![가-힣])(?:{words})\s*{re.escape(noun[:2])}", text))


def _piece(n):
    return n["frag"] + (f" {n['bound']}" if n["bound"] else "")


def compare(source, said):
    """원문(source)의 사실이 새 글(said)에 그대로 있는가.

    출력: {"ok": True/False/None, "missing": [빠진 조각], "changed": ["원문 조각 → 새 글 조각"], "facts": 원문 사실 수}
      ok None = 원문에 지킬 사실이 없거나 새 글이 비어 판단 보류
    """
    src = facts(source)
    new_sents = sentences(said)
    if not src or not new_sents:
        return {"ok": None, "missing": [], "changed": [], "facts": len(src)}
    cands = _windows(new_sents)
    missing, changed = [], []
    for f in src:
        hit = _best(f, cands)
        if hit is None:
            missing.append(f["sent"])
            continue
        hit_nums = [{"v": v, "u": u, "frag": frag, "bound": _bound(hit, b), "a": a} for v, u, frag, a, b in crosscheck._scan(hit)]
        # 지표 짝(#328 지원 님 리뷰 1): 한 문장에 지표가 둘 이상이면, 같은 값이 새 글에서도 같은 지표 뒤에 있어야 함.
        # "정확도는 90%이고 응답률은 95%" → "정확도는 95%이고 응답률은 90%"는 값은 다 있지만 짝이 바뀜. 지표 하나뿐인 문장은 안 봄(의역 허용)
        metrics = {n["metric"] for n in f["nums"] if n["metric"]}
        paired = len(f["nums"]) >= 2 and len(metrics) >= 2
        seen = {}  # 같은 값·단위가 한 문장에 여러 번이면 나온 순서대로 짝(첫 번째에만 몰지 않게)
        before_nums = len(missing) + len(changed)
        for n in f["nums"]:
            same = [m for m in hit_nums if m["u"] == n["u"] and abs(m["v"] - n["v"]) < 1e-9]
            k = seen.get((n["v"], n["u"]), 0)
            seen[(n["v"], n["u"])] = k + 1
            same = same[k:] or same[-1:]
            if not same:
                other = [m for m in hit_nums if m["u"] == n["u"]]
                if other:
                    changed.append(f"{_piece(n)} → {_piece(other[0])}")
                elif not _has_native(hit, n["v"], n["noun"]):
                    missing.append(_piece(n))
                continue
            m = same[0]
            if paired and n["metric"]:
                now = _metric_in(hit, m["a"], metrics)
                if now and now != n["metric"]:
                    changed.append(f"{n['metric']} {n['frag']} → {now} {m['frag']}")
            if n["bound"] and not m["bound"]:
                missing.append(_piece(n))
            elif n["bound"] and m["bound"] != n["bound"]:
                changed.append(f"{_piece(n)} → {_piece(m)}")
            elif not n["bound"] and m["bound"]:
                changed.append(f"{n['frag']} → {_piece(m)}")
        if f["neg"] != _is_neg(hit):
            changed.append(f"부정: \"{f['sent']}\" → \"{hit}\"")
        hit_mode = _mode(hit)
        if f["nums"] or f["scope"] or _BOUND_WORDS.search(f["sent"]):
            if f["mode"] != hit_mode:
                what = "기준·예상 → 실적" if hit_mode == "actual" else "실적 → 기준·예상"
                changed.append(f"{what}: \"{f['sent']}\" → \"{hit}\"")
        hit_scope = _scope(hit)
        if len(missing) + len(changed) > before_nums:
            # 숫자·경계가 이미 변경·누락으로 잡힌 문장: 경계(미만)에서 온 "미달"까지 범위로 또 적으면 같은 말이 두 줄이 된다
            # ("90% 이상 → 90% 미만" + "새로 주장: 미달", #405 승민 님 리뷰). 글에 직접 쓴 미달은 그대로 비교한다
            if "미달" in hit_scope and "미달" not in f["scope"] and not _written_minus(hit):
                hit_scope = hit_scope - {"미달"}  # 새 글의 미달이 바뀐 경계에서만 왔음 → "새로 주장: 미달" 중복
            if "미달" in f["scope"] and "미달" not in hit_scope and not _written_minus(f["sent"]):
                hit_scope = hit_scope | {"미달"}  # 원문의 미달이 빠진 경계에서만 왔음 → "빠짐: 범위: 미달" 중복
        for w in sorted(hit_scope - f["scope"]):
            changed.append(f"새로 주장: {w}")
        for w in sorted(f["scope"] - hit_scope):
            missing.append(f"범위: {w}")
    return {"ok": not missing and not changed, "missing": missing, "changed": changed, "facts": len(src)}


def changed_conditions(old, new):
    """대본 다시 쓰기용(C7): 바뀌었거나 빠진 조건 조각 목록, 없으면 []. 문장째 빠진 사실도 넣는다(조치 문장 삭제)."""
    r = compare(old, new)
    if r["ok"] is None:
        return []
    return r["changed"] + [f"빠짐: {m}" for m in r["missing"]]
