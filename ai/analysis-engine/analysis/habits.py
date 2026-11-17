"""말버릇 찾기 (개인버릇_조사 6절 1단계, 구현기록 74, 결정기록 26 묶음 ③)

받아 적은 낱말과 대본을 비교해 "대본에 없는데 말할 때 반복되는 것"을 버릇 후보로 낸다. 점수에는 넣지 않는다
(개인버릇_조사 1절: 버릇이 다 나쁜 것은 아니고, 감점 근거가 약함). 리포트의 다른 칸과 같이 다룬다(보는 사람을 따로 나누지 않음, 결정기록 28).

찾는 것
  1) 문장 시작 말투(openers): 문장 첫 낱말 중 대본보다 훨씬 자주 나온 것 ("자", "그래서", "일단")
  2) 말끝(endings): "~것 같습니다·같아요"처럼 자신 없어 보이는 표현, 문장 끝이 "~요"인지 "~니다"인지 비율
  3) 자주 쓰는 어구(phrases): 1~3낱말 묶음 중 대본보다 몇 번 더 나온 것
  4) 같은 말 두 번(repeats): 연달아 같은 낱말 ("그 그", "저희 저희")
방법(구현기록 74): 받아 적은 문장과 대본을 Kiwi 형태소로 나눠(analysis/morph.py — 분석 때만 따로 띄움) 비교한다.
  대본의 영어(AI Agent)는 소리로 읽어(phonetic.read_word: 에이전트) 받아 적은 한글과 맞춘다.
  어구는 명사·외국어·숫자·조사만으로 된 묶음은 뺀다(내용 낱말이나 받아 적기 오류 "통화"가 버릇으로 잡히지 않게).
  형태소 분석이 실패하면 띄어쓰기 낱말로 대신 찾는다(_find_words)
가정과 한계
  - 받아 적기 오류가 버릇처럼 보일 수 있다 → 대본 낱말과 글자가 80% 이상 비슷한 것은 뺀다(오인식으로 봄)
  - 대본이 없으면 1)·3)은 "대본에 없는"을 판단할 수 없어 알려진 말버릇 낱말(DISCOURSE)만 본다
  - 같은 말 두 번은 Whisper가 지우는 경우가 많아 실제보다 적게 나온다
"""
import re
from collections import Counter
from difflib import SequenceMatcher

from .audio import FILLER_MARKERS, is_filler, sentences

# 대본이 없을 때도 보는 말버릇 낱말(조사·어미 아닌 담화 표지). FILLER_MARKERS(군말로 세는 것)보다 넓다 — 근거: 개인버릇_조사 3절 예시
DISCOURSE = FILLER_MARKERS | {"그래서", "그리고", "일단", "사실", "약간", "좀", "진짜", "정말", "아무래도", "그런데", "근데",
                              "그러면", "그럼", "이렇게", "어떻게", "뭔가", "어쨌든", "아무튼", "결국"}
HEDGE = re.compile(r"것\s?같(습니다|아요|은데|고|다)|거\s?같(습니다|아요|은데|고|다)")  # 자신 없어 보이는 말끝
RULES = {
    "opener_min": 4,         # 문장 시작 말투: 대본보다 이만큼 이상 더 나와야(설계값, 근거 기록 없음)
    "opener_share": 0.12,    # 그리고 전체 문장의 이 비율 이상(설계값)
    "phrase_extra": 3,       # 어구: 대본보다 이만큼 이상 더(설계값)
    "phrase_per_min": 0.4,   # 그리고 분당 이 횟수 이상(설계값)
    "no_script_per_min": 1.0,  # 대본이 없을 때는 이만큼(흔한 접속사 "그리고" 분당 0.7번이 잡혀서 올림, 구현기록 74)
    "hedge_min": 3,          # "것 같다" 이 횟수 이상이면 알림(설계값)
    "similar": 0.8,          # 대본 낱말과 이만큼 비슷하면 받아 적기 오류로 보고 뺌(설계값)
}


def _clean(w):
    """낱말에서 한글·영문·숫자만 남긴다(문장부호·쉼표 제거)."""
    return re.sub(r"[^0-9A-Za-z가-힣]", "", w)


def _script_tokens(script):
    """대본 글자 → 문장 목록(낱말 목록). [슬라이드]·[손 들기] 같은 태그와 / // 쉼표는 뺀다."""
    if not script or not script.strip():
        return None
    text = re.sub(r"\[[^\]]*\]", " ", script).replace("//", " ").replace("/", " ")
    sents = [s.split() for s in re.split(r"[.?!\n]+", text)]
    return [[_clean(w) for w in s if _clean(w)] for s in sents if s]


def _ngrams(toks, n):
    return [" ".join(toks[i:i + n]) for i in range(len(toks) - n + 1)]


def _looks_scripted(text, script_set):
    """받아 적기 오류로 대본 낱말이 조금 다르게 적힌 것인가(글자 80% 이상 같음)."""
    return any(SequenceMatcher(None, text, s).ratio() >= RULES["similar"] for s in script_set if abs(len(s) - len(text)) <= 2)


def _find_words(words, script, duration):
    """(대신 쓰는 길) 형태소 분석을 못 할 때 띄어쓰기 낱말로 말버릇 후보를 찾는다.

    입력: words = 받아 적은 낱말 [{start, end, word}], script = 대본 글자(없으면 ""), duration = 길이(초)
    출력: {openers, endings, phrases, repeats, script_used, rules} — 칸마다 근거 횟수·시각(t, 최대 5개)을 붙인다.
          아무것도 기준을 못 넘으면 빈 목록. 점수에는 쓰지 않는다
    """
    minutes = max(duration, 1) / 60
    sents = [[w for w in s if _clean(w["word"]) and not is_filler(w["word"])] for s in sentences(words)]
    sents = [s for s in sents if s]
    scr = _script_tokens(script)
    out = {"openers": [], "endings": {}, "phrases": [], "repeats": [], "script_used": scr is not None, "rules": RULES}
    if not sents:
        return out

    # ── 1) 문장 시작 말투
    spoken_open = Counter(_clean(s[0]["word"]) for s in sents)
    script_open = Counter(s[0] for s in scr if s) if scr else Counter()
    script_set = {w for s in scr for w in s} if scr else set()
    for w, n in spoken_open.most_common():
        extra = n - script_open.get(w, 0)
        if extra < RULES["opener_min"] or n / len(sents) < RULES["opener_share"]:
            continue
        if scr is None and w not in DISCOURSE:
            continue
        times = [round(s[0]["start"], 1) for s in sents if _clean(s[0]["word"]) == w][:5]
        out["openers"].append({"word": w, "count": n, "script_count": script_open.get(w, 0),
                               "share": round(n / len(sents), 2), "times": times})

    # ── 2) 말끝: "것 같다" 류와 "~요/~니다" 비율
    ends = [" ".join(_clean(w["word"]) for w in s[-3:]) for s in sents]
    hedges = [(e, s[-1]["end"]) for e, s in zip(ends, sents) if HEDGE.search(e)]
    script_hedge = sum(1 for s in scr if HEDGE.search(" ".join(s[-3:]))) if scr else 0
    style = Counter("요" if e.endswith("요") else "니다" if e.endswith("니다") else "기타" for e in ends)
    out["endings"] = {"yo": style["요"], "nida": style["니다"], "other": style["기타"],
                      "hedge": {"count": len(hedges), "script_count": script_hedge,
                                "flag": len(hedges) - script_hedge >= RULES["hedge_min"],
                                "times": [round(t, 1) for _, t in hedges[:5]]}}

    # ── 3) 자주 쓰는 어구(1~3낱말). 대본보다 phrase_extra 이상, 분당 phrase_per_min 이상
    toks = [(_clean(w["word"]), w["start"]) for s in sents for w in s]
    words_only = [t for t, _ in toks]
    script_ng = Counter()
    if scr:
        for s in scr:
            for n in (1, 2, 3):
                script_ng.update(_ngrams(s, n))
    seen_spans = []
    for n in (3, 2, 1):  # 긴 어구부터: 짧은 것이 긴 것 안에 들어 있으면 긴 것만 남긴다
        for g, c in Counter(_ngrams(words_only, n)).most_common():
            extra = c - script_ng.get(g, 0)
            if extra < RULES["phrase_extra"] or c / minutes < RULES["phrase_per_min"]:
                continue
            if scr is None and not all(t in DISCOURSE for t in g.split()):
                continue
            if scr is not None and script_ng.get(g, 0) == 0 and _looks_scripted(g, set(script_ng)):
                continue  # 대본 어구가 조금 다르게 받아 적힌 것
            if any(g in big for big in seen_spans):
                continue
            seen_spans.append(g)
            idx = [i for i in range(len(words_only) - n + 1) if " ".join(words_only[i:i + n]) == g]
            out["phrases"].append({"text": g, "count": c, "script_count": script_ng.get(g, 0),
                                   "per_min": round(c / minutes, 2), "times": [round(toks[i][1], 1) for i in idx[:5]]})
    out["phrases"] = sorted(out["phrases"], key=lambda p: -(p["count"] - p["script_count"]))[:8]

    # ── 4) 같은 말 두 번(연달아). 군말·한 글자 조사는 뺀다
    for a, b in zip(toks, toks[1:]):
        if a[0] == b[0] and len(a[0]) >= 1 and b[1] - a[1] < 1.5:
            out["repeats"].append({"word": a[0], "t": round(a[1], 1)})
    return out


# ── 형태소 기준 (기본 길) ────────────────────────────────────────────
OPENER_TAGS = {"IC", "MAJ", "MAG"}                 # 문장 시작 버릇으로 보는 품사: 감탄사·접속부사·일반부사 ("자", "그래서", "이제")
ADVERB_TAGS = {"IC", "MAJ", "MAG"}                 # 한 형태소짜리 어구 후보(말버릇 낱말 "좀", "약간", "사실")
LEXICAL = {"MAG", "MAJ", "IC", "VV", "VA", "NNG", "NNP", "NNB", "NP", "MM"}  # 뜻이 있는 형태소(어구에 하나는 있어야 함)
EDGE_SEC = 15                                       # 처음·마지막 이만큼 안의 인사는 버릇에서 뺀다(설계값, 근거 기록 없음)
CONTENT_ONLY = ("NN", "NP", "NR", "SL", "SN", "SH", "J", "XSN", "XPN", "SF", "SP", "SS", "SE", "SO", "SW", "SB")


def _key(form, tag):
    """비교에 쓰는 형태소 글자. 외국어(SL)는 소리로 읽은 한글로(대본 "Agent" ↔ 받아 적은 "에이전트")."""
    if tag == "SL":
        from .phonetic import read_word
        return read_word(form) or form.lower()
    return form


def _content_only(tags):
    return all(t.startswith(CONTENT_ONLY) for t in tags)


def find(words, script, duration):
    """말버릇 후보를 찾는다 (형태소 기준, 실패하면 낱말 기준).

    입력: words = 받아 적은 낱말 [{start, end, word}], script = 대본 글자(없으면 ""), duration = 길이(초)
    출력: {openers, endings, phrases, repeats, script_used, method: "morph"|"words", rules}
          칸마다 근거 횟수·시각(t, 최대 5개). 기준을 못 넘으면 빈 목록. 점수에는 쓰지 않는다
    """
    from . import morph
    minutes = max(duration, 1) / 60
    sents = [[w for w in s if _clean(w["word"]) and not is_filler(w["word"])] for s in sentences(words)]
    sents = [s for s in sents if s]
    scr = _script_tokens(script)
    spoken_txt = [" ".join(_clean(w["word"]) for w in s) for s in sents]
    script_txt = [" ".join(s) for s in scr] if scr else []
    res = morph.tokenize(spoken_txt + script_txt)
    if res is None:
        out = _find_words(words, script, duration)
        out["method"] = "words"
        return out
    sp_m, sc_m = res[:len(spoken_txt)], res[len(spoken_txt):]

    # 형태소 글자 위치 → 그 낱말의 시작 시각
    def times_of(i):
        offs, pos = [], 0
        for w in sents[i]:
            offs.append((pos, w["start"]))
            pos += len(_clean(w["word"])) + 1
        return lambda c: max((t for p, t in offs if p <= c), default=offs[0][1])

    clock = [times_of(i) for i in range(len(sents))]
    sp = [[(_key(f, g), g, clock[i](c)) for f, g, c, _ in m if not (g == "IC" and is_filler(f))] for i, m in enumerate(sp_m)]
    sc = [[(_key(f, g), g) for f, g, _, _ in m if not (g == "IC" and is_filler(f))] for m in sc_m]
    sp, sc = [s for s in sp if s], [s for s in sc if s]
    out = {"openers": [], "endings": {}, "phrases": [], "repeats": [], "script_used": scr is not None,
           "method": "morph", "rules": RULES}
    if not sp:
        return out

    # ── 1) 문장 시작 말투: 첫 형태소가 감탄사·접속부사·일반부사인 것
    op_sp = Counter(s[0][0] for s in sp if s[0][1] in OPENER_TAGS)
    op_sc = Counter(s[0][0] for s in sc if s[0][1] in OPENER_TAGS)
    for w, n in op_sp.most_common():
        if n - op_sc.get(w, 0) < RULES["opener_min"] or n / len(sp) < RULES["opener_share"]:
            continue
        if scr is None and w not in DISCOURSE:
            continue  # 대본이 없으면 "대본에 없는 말"을 알 수 없어 알려진 말버릇 낱말만
        out["openers"].append({"word": w, "count": n, "script_count": op_sc.get(w, 0), "share": round(n / len(sp), 2),
                               "times": [round(float(s[0][2]), 1) for s in sp if s[0][0] == w][:5]})

    # ── 2) 말끝: 마지막 끝맺는 어미(EF)가 "~요"인지 "~다"인지, "것/거 + 같" (자신 없어 보이는 말끝)
    def hedge(s):
        tail = s[-5:]
        return any(a[0] in ("것", "거") and b[0] == "같" for a, b in zip(tail, tail[1:]))
    efs = [next((k for k, g, *_ in reversed(s) if g == "EF"), "") for s in sp]
    hs = [s for s in sp if hedge(s)]
    h_sc = sum(1 for s in sc if hedge(s))
    out["endings"] = {"yo": sum(e.endswith("요") for e in efs), "nida": sum(e.endswith("다") for e in efs),
                      "other": sum(not (e.endswith("요") or e.endswith("다")) for e in efs),
                      "hedge": {"count": len(hs), "script_count": h_sc, "flag": len(hs) - h_sc >= RULES["hedge_min"],
                                "times": [round(float(s[-1][2]), 1) for s in hs[:5]]}}

    # ── 3) 자주 쓰는 어구: 형태소 2~4개 묶음 + 부사·감탄사 하나짜리. 명사·조사뿐인 묶음은 뺀다
    def grams(seq, n):
        return [tuple(seq[i:i + n]) for i in range(len(seq) - n + 1)]
    sc_count = Counter()
    for s in sc:
        for n in (1, 2, 3, 4):
            sc_count.update(" ".join(k for k, _ in g) for g in grams(s, n))
    # 다른 칸에서 이미 센 자리(문장 시작 버릇의 첫 형태소, "것/거 같…" 말끝, 같은 형태소 연달아)는 어구에서 뺀다
    opener_words = {o["word"] for o in out["openers"]}
    blocked = set()
    for si, s in enumerate(sp):
        if s[0][0] in opener_words:
            blocked.add((si, 0))
        for j in range(len(s) - 1):
            if s[j][0] in ("것", "거") and s[j + 1][0] == "같":
                blocked.update((si, x) for x in range(j, len(s)))  # "것 같습니다"는 끝까지 말끝
            if s[j][0] == s[j + 1][0]:
                blocked.update({(si, j), (si, j + 1)})
    cand = {}
    for si, s in enumerate(sp):
        for n in (4, 3, 2, 1):
            for j in range(len(s) - n + 1):
                g = s[j:j + n]
                tags = [x[1] for x in g]
                if any((si, x) in blocked for x in range(j, j + n)):
                    continue
                if (n == 1 and tags[0] not in ADVERB_TAGS) or (n > 1 and _content_only(tags)):
                    continue
                if not any(tg in LEXICAL for tg in tags):
                    continue  # 어미·접사만의 조각("하 ㅂ니다")은 말투가 아니라 문법
                if scr is None and not (n == 1 and g[0][0] in DISCOURSE):
                    continue  # 대본이 없으면 알려진 말버릇 낱말 하나짜리만(예시 음성에서 "같은", "답하", "바로"가 잡혔음)
                k = " ".join(x[0] for x in g)
                cand.setdefault(k, []).append(round(float(g[0][2]), 1))
    # 인사 빼기: 처음·마지막 EDGE_SEC초 안에서만 나온 어구·반복("감사합니다. 감사합니다")은 끝인사라 버릇이 아니다(설계값)
    t_first, t_last = sents[0][0]["start"], sents[-1][-1]["end"]
    edge = lambda ts: all(x - t_first < EDGE_SEC or t_last - x < EDGE_SEC for x in ts)  # noqa: E731
    kept = []
    for k, ts in sorted(cand.items(), key=lambda kv: (-len(kv[0].split()), -len(kv[1]))):
        if edge(ts):
            continue
        c = len(ts)
        if c - sc_count.get(k, 0) < RULES["phrase_extra"] or c / minutes < RULES["phrase_per_min"]:
            continue
        if scr is None and c / minutes < RULES["no_script_per_min"]:
            continue
        if any(f" {k} " in f" {big} " and c - len(cand[big]) < RULES["phrase_extra"] for big in kept):
            continue  # 더 긴 어구 안에 들어 있고 횟수도 비슷하면 긴 것만(훨씬 자주 나오면 짧은 것도 따로 남긴다)
        kept.append(k)
        out["phrases"].append({"text": k, "count": c, "script_count": sc_count.get(k, 0),
                               "per_min": round(c / minutes, 2), "times": ts[:5]})
    out["phrases"] = sorted(out["phrases"], key=lambda p: -(p["count"] - p["script_count"]))[:8]

    # ── 4) 같은 말 두 번(연달아, 낱말 기준 — 형태소로 나누면 "그 그"가 조사와 섞임)
    toks = [(_clean(w["word"]), w["start"]) for s in sents for w in s]
    out["repeats"] = [{"word": a[0], "t": round(a[1], 1)} for a, b in zip(toks, toks[1:])
                      if a[0] == b[0] and b[1] - a[1] < 1.5 and not edge([a[1]])]
    return out
