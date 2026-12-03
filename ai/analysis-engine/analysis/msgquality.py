"""꼭 전달할 메시지 품질 경고 (핵심메시지 S9, 구현기록 156). 전부 규칙 코드, LLM 안 씀, 점수 밖.

왜: 자동 추출이든 사용자가 직접 넣은 것이든, 메시지가 "평가위원 머릿속에 남을 문장"인지 아무도 보지 않았다. 판정(전달했나)은
    메시지가 좋다는 전제에서만 뜻이 있다. 1절 전문가 권고(한 문장, 혜택 먼저, 숫자에 단위·기준, 근거 가까이, 상투어 피하기,
    장 제목만 읽어도 흐름이 서기)를 점검 항목으로 옮긴 것이다 — 실증된 규칙이 아니라서 화면 문구는 "확인해 보세요"이고 점수에 안 넣는다
    (규정 점검과 같은 자리, 결정기록 35의 생각과 같음).

점검 (메시지마다, code → 뜻)
  long        60자 넘음. 추출 지시문(messages.SYSTEM)이 20~60자를 요구하는 것과 같은 상한
  two_claims  한 문장에 주장이 둘 이상: 문장 끝 표시(. ? !) 뒤에 글이 더 있거나, "…며·…주고·…이고·또한·그리고"로 주장을 잇고 40자 넘음("하고"는 꾸밈말로 흔해 뺌)
  means_first 수단이 앞, 혜택이 뒤: 앞 절반에 "~를 통해·도입해·기반으로…"가 있고 그 뒤에야 "줄·단축·향상…" 같은 혜택 낱말이 나옴
  bare_number 단위 없는 숫자: 아라비아 숫자인데 엔진 숫자 규칙(crosscheck.numbers_in)이 단위를 못 찾음(연도·장 번호 꼴은 뺌)
  no_baseline 바뀜을 말하는데 비교 기준이 없음: "줄·단축·향상·증가"(뒤가 "~지 않/못"이면 뺌)와 단위 붙은 숫자가 함께 있는데 "기존·현재·대비·에서·연간·하루…"가 없음
  no_evidence 근처에 증거가 없음: 근거 장(슬라이드 글자 + 그 장 대본)이 주어졌고, 메시지가 혜택·최상급을 말하는데 그 장에 숫자도
              실적 낱말(실적·사례·검증·인증·시범·PoC…)도 없음
  cliche      상투 문구 사전(analysis/cliches_ko.txt, 직접 작성 100개)에 걸림
발표 전체
  title_flow  장 제목만 이어 읽어 흐름이 서나: 표지·목차·마무리를 뺀 제목 중 "주제 낱말뿐"(숫자도 서술어도 없고 12자 이하이거나
              GENERIC_TITLES에 있음)이 절반 이상이고 3개 이상이면 경고
기준값은 모두 설계값(근거 기록 없음): 60자·40자·절반·12자·3개. 사람 판정 대비 경고 정밀도는 아직 안 잼(S9 기준) — 고칠 때 이 줄을 고친다
"""
import re
from pathlib import Path

from . import crosscheck

CLICHE_FILE = Path(__file__).with_name("cliches_ko.txt")
MAX_LEN = 60          # 추출 지시문 20~60자의 상한
TWO_CLAIM_LEN = 40    # 잇는 말이 있어도 이보다 짧으면 한 주장으로 봄("빠르고 정확하게 답한다")
TITLE_SHORT = 12      # 주제 낱말뿐인 제목으로 볼 길이
TITLE_MIN = 3         # 제목 흐름 경고를 낼 최소 주제형 제목 수

# 수단 표시: 앞에 오면 "무엇으로"를 먼저 말하는 문장
MEANS = re.compile(r"(을|를|으로|로)?\s*(통해|통하여|활용하여|활용해|이용하여|이용해|도입하여|도입해|기반으로|바탕으로|"
                   r"구축하여|구축해|적용하여|적용해|연계하여|연계해|접목하여|접목해)")
# 혜택 낱말: 평가위원이 얻는 것(줄어듦·늘어남·빨라짐)
# 낱말 줄기는 어미까지 붙여 적는다: "줄·늘·높·낮"만 쓰면 "줄기·오늘·밤낮없이"에 걸렸다(로컬 발표 건 4개 확인, 구현기록 156)
_UPDOWN = r"줄이|줄어|줄여|줄인|줄입|줄일|늘리|늘어|늘려|늘린|늘립|높이|높아|높여|높인|높입|낮추|낮춥|낮춰|낮아|낮게"
BENEFIT = re.compile(_UPDOWN + r"|감소|단축|절감|향상|개선|증가|빨라|빠르|없애|없앱|확대|해소")
# 바뀜을 말하는 낱말(기준 시점이 필요한 것)
CHANGE = re.compile(_UPDOWN + r"|감소|단축|절감|향상|개선|증가|확대")
# 비교 기준·기준 시점 표시
BASELINE = re.compile(r"기존|현재|지금|대비|에서|→|부터|기준|전년|작년|올해|내년|연간|연\s|하루|매일|매월|월\s?평균|"
                      r"분기|주당|건당|1인당|도입\s?전|이전|예전|종전|\d{4}\s?년")
# 최상급·평가어(증거가 필요한 말)
SUPERLATIVE = re.compile(r"최고|최상|최적|최초|유일|가장|1위|으뜸|선도|독보")
# 증거 낱말: 근거 장에 이게 있으면 "근처에 증거가 있다"
EVIDENCE = re.compile(r"실적|사례|검증|인증|레퍼런스|구축\s?경험|수행\s?경험|특허|시범|파일럿|PoC|POC|시험\s?결과|실증|"
                      r"만족도\s?조사|설문|수상|운영\s?경험")
# 한 문장에 주장을 잇는 말
# "~며"는 이음 어미로만 쓰여 넓게, "~고"는 "최고·보고·광고" 같은 명사가 있어 동사 꼴(주고·모으고·붙이고…)과 쉼표 붙은 꼴만
# "하고"는 "안심하고 쓸 수 있는"처럼 꾸미는 말로 흔해 뺀다(로컬 발표 건에서 오탐, 구현기록 156)
JOIN = re.compile(r"[가-힣]며\s*,?\s|(주|되|이|으|있|없|만들|열|늘리|줄이|높이|낮추)고\s*,?\s|고\s*,|또한|그리고|뿐만\s?아니라|동시에")
# 숫자 앞뒤로 단위가 없어도 되는 꼴: 연도(2026), "1단계", "제3", 장·쪽 번호
NUMBER_OK = re.compile(r"(19|20)\d{2}|\d+\s*(단계|차|번째|위|등|급|세대|부|항|조|호|장|쪽)|제\s?\d+")
# 주제 낱말만인 장 제목의 흔한 꼴(제안 발표 목차 낱말)
GENERIC_TITLES = {"개요", "목차", "회사 소개", "회사소개", "사업 개요", "사업개요", "사업 이해", "사업이해", "제안 개요", "제안개요",
                  "추진 전략", "추진전략", "추진 일정", "추진일정", "추진 체계", "추진체계", "수행 방안", "수행방안", "기술 방안",
                  "기술방안", "관리 방안", "관리방안", "지원 방안", "지원방안", "기대 효과", "기대효과", "보안 대책", "보안대책",
                  "품질 관리", "품질관리", "위험 관리", "위험관리", "교육 훈련", "교육훈련", "유지 보수", "유지보수", "투입 인력",
                  "투입인력", "일정", "조직", "결론", "요약", "현황", "현황 분석", "현황분석", "문제점", "개선 방향", "개선방향",
                  "목표", "전략", "구성", "시스템 구성", "시스템구성", "아키텍처", "차별화 전략", "차별화전략"}
# 흐름 판단에서 빼는 장(표지·목차·마무리)
SKIP_TITLES = re.compile(r"^(목차|contents|감사합니다|감사|q\s?&\s?a|질의\s?응답|thank)", re.I)
PREDICATE = re.compile(r"(다|니다|함|됨|음|임|요|까|[!?])\s*[.]?$")

_CACHE = {}


def cliches():
    """상투 문구 사전을 읽는다(한 번만). 출력: [(원래 문구, 띄어쓰기 뺀 소문자)]."""
    if "c" not in _CACHE:
        rows = []
        for line in CLICHE_FILE.read_text(encoding="utf-8").splitlines():
            t = line.strip()
            if t and not t.startswith("#"):
                rows.append((t, re.sub(r"\s+", "", t).lower()))
        _CACHE["c"] = rows
    return _CACHE["c"]


def _warn(code, text):
    return {"code": code, "text": text, "status": "확인해 보세요"}


def check_message(text, evidence=None):
    """메시지 한 문장의 품질 경고 목록 [{code, text, status: "확인해 보세요"}]. 걸린 것이 없으면 [].

    입력: text 메시지, evidence 근거 장 글(슬라이드 글자 + 그 장 대본, 모르면 None → no_evidence는 안 봄)
    """
    t = (text or "").strip()
    out = []
    if not t:
        return out
    if len(t) > MAX_LEN:
        out.append(_warn("long", f"{len(t)}자로 깁니다({MAX_LEN}자 이하로 줄이면 기억에 남기 쉽습니다)"))
    # 문장 끝 표시 뒤에 글이 더 있으면 두 문장. 소수점(3.5)은 숫자 사이라 빼고 본다
    body = re.sub(r"(?<=\d)\.(?=\d)", "", t)
    if re.search(r"[.?!]\s*\S", body.rstrip(".?! ")) or (len(t) > TWO_CLAIM_LEN and JOIN.search(t)):
        out.append(_warn("two_claims", "한 문장에 주장이 둘 이상 들어 있습니다(하나만 남기거나 둘로 나눠 보세요)"))
    m = MEANS.search(t)
    if m and m.start() < len(t) / 2:
        b = BENEFIT.search(t, m.end())
        if b and not BENEFIT.search(t[:m.start()]):
            out.append(_warn("means_first", f"수단(“…{m.group(0).strip()}”)이 앞, 얻는 것이 뒤에 있습니다(얻는 것을 앞에 두어 보세요)"))
    nums = crosscheck.numbers_in(t)
    covered = " ".join(f for _, _, f in nums)
    # 영어에 붙은 숫자(N2SF·B2B·5G)는 이름의 일부라 뺀다(로컬 발표 건에서 "N2SF의 2" 오탐, 구현기록 156)
    for d in re.finditer(r"(?<![A-Za-z])\d[\d,]*(?:\.\d+)?(?![A-Za-z])", t):
        if d.group(0) in covered:
            continue
        around = t[max(0, d.start() - 1):d.end() + 4]
        if not NUMBER_OK.search(around):
            out.append(_warn("bare_number", f"숫자 '{d.group(0)}'에 단위가 없습니다(건·%·분처럼 단위를 붙여 보세요)"))
            break
    # 단위가 붙은 숫자가 있을 때만 본다(단위 없는 숫자는 bare_number가 이미 알림 — 같은 숫자로 두 번 알리지 않게).
    # 바뀜 낱말 뒤가 "~지 않/못"이면 바뀜을 말한 게 아니다("90%에 못 미치면 확대하지 않습니다"는 기준선이지 바뀜이 아님).
    # "%·배"만 있고 바뀜 낱말이 없으면("만족도 95%") 수준을 말한 것이라 보지 않는다
    changed = [c for c in CHANGE.finditer(t) if not re.match(r"[가-힣]{0,3}지\s?(않|못)", t[c.end():])]
    if nums and changed and not BASELINE.search(t):
        out.append(_warn("no_baseline", "바뀌는 크기는 있는데 비교 기준(기존 대비·언제부터·하루/연간)이 없습니다"))
    if evidence is not None and (BENEFIT.search(t) or SUPERLATIVE.search(t)):
        ev = evidence or ""
        if not re.search(r"\d", ev) and not EVIDENCE.search(ev):
            out.append(_warn("no_evidence", "근거 장(슬라이드·대본)에 숫자나 실적이 없습니다(주장을 받칠 근거를 가까이 두어 보세요)"))
    flat = re.sub(r"\s+", "", t).lower()
    hit = [orig for orig, key in cliches() if key in flat]
    # 긴 문구에 든 짧은 문구는 한 번만("효율성 극대화"에 걸리면 "극대화"는 따로 안 냄)
    hit = [h for h in hit if not any(h != o and re.sub(r"\s+", "", h) in re.sub(r"\s+", "", o) for o in hit)]
    if hit:
        out.append(_warn("cliche", "상투 문구: " + ", ".join(f"“{h}”" for h in hit[:3])
                         + " — 숫자·대상으로 바꾸면 더 남습니다"))
    return out


def _topic_only(title):
    t = title.strip()
    if not t:
        return False
    if t.replace(" ", "") in {g.replace(" ", "") for g in GENERIC_TITLES}:
        return True
    return not re.search(r"\d", t) and not PREDICATE.search(t) and len(t) <= TITLE_SHORT


def check_titles(titles):
    """장 제목만 이어 읽어 흐름이 서나. 출력: {"ok", "topic_only": [주제형 제목], "checked": 본 제목 수, "warning"} 또는 None(제목 3개 미만).

    첫 장(표지)과 목차·마무리 장은 뺀다. 주제형 = 숫자도 서술어도 없는 12자 이하 제목이거나 GENERIC_TITLES에 있는 것."""
    body = [t for i, t in enumerate(titles or []) if i > 0 and t.strip() and not SKIP_TITLES.match(t.strip())]
    if len(body) < TITLE_MIN:
        return None
    topic = [t for t in body if _topic_only(t)]
    bad = len(topic) >= TITLE_MIN and len(topic) * 2 >= len(body)
    return {"ok": not bad, "checked": len(body), "topic_only": topic,
            "warning": _warn("title_flow", f"장 제목 {len(body)}개 중 {len(topic)}개가 주제 낱말뿐입니다(예: "
                             + ", ".join(f"“{x}”" for x in topic[:3]) + "). 제목을 주장 문장으로 쓰면 제목만 읽어도 흐름이 섭니다")
            if bad else None}


def evidence_for(slide, slides, by):
    """메시지 근거 장 글 = 그 장 슬라이드 글자 + 그 장 대본(messages.support와 같은 범위). 장 번호를 모르면 None."""
    if slide is None:
        return None
    return next((s["text"] for s in slides if s["n"] == slide), "") + " " + by.get(slide, "")


def for_messages(msgs, slides_text="", script_text="", titles=None):
    """메시지 목록의 품질 경고 묶음 (리포트 message_quality 칸, /messages/auto 응답 quality 칸).

    입력: msgs [{id?, text, slide?}], 발표 건의 slides_text·script_text
    출력: {"messages": [{id, text, warnings}], "warned": 경고가 하나라도 있는 메시지 수, "title_flow": check_titles 결과,
           "status": "확인해 보세요"(점수 밖)} — 메시지도 슬라이드도 없으면 None
    """
    from . import messages as M
    slides = M.parse_slides_text(slides_text or "", titles)
    by = M.script_by_slide(script_text or "") if script_text else {}
    if not msgs and not slides:
        return None
    rows = []
    for i, m in enumerate(msgs or []):
        ev = evidence_for(m.get("slide"), slides, by) if slides or by else None
        rows.append({"id": m.get("id", f"후보{i + 1}"), "text": m.get("text", ""), "warnings": check_message(m.get("text", ""), ev)})
    return {"messages": rows, "warned": sum(1 for r in rows if r["warnings"]),
            "title_flow": check_titles(M.slide_titles(slides)) if slides else None, "status": "확인해 보세요"}
