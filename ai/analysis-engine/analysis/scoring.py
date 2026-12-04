"""기준표(rubric.json)로 측정값을 점수로 바꾸고, 구간별 잘한 점·고칠 점을 뽑는다. 전부 규칙 코드.

점수 순서: 지표 값 → part_score(지표 점수 1~5) → score_items(비중대로 섞어 항목 점수) → total(항목 평균 = 종합)
AI(LLM)는 점수를 내지도 가감하지도 않는다(기준표 1.3, #409 — 1.2까지는 llm.coach가 ±1 조정).
구간 지적: find_segments가 10초 창마다 규칙에 걸리는 곳을 찾는다.
기준표 이력: v0.1~v0.6 (rubric.json의 changes, 결정기록 3·11)
"""
import copy
import math
import re

import numpy as np

# 발표 상황: 결정·승인·예산 요청 / 사과·해명 (결정기록 5) / 청중 참여(W-E7, 12/3 작업문서 C1 — 청중 참여형 유형이면 백엔드가 보냄)
CONTEXTS = ("request", "apology", "engagement")


def apply_context(rubric, context):
    """발표자가 고른 상황(여러 개 가능)의 조정·구성 체크를 기준표에 더한 사본. 없으면 그대로.

    입력: rubric = rubric.json 전체, context = 고른 상황 목록(예: ["request"])
    출력: 바뀐 기준표 사본(원본은 그대로). applied_context에 적용한 상황을 적는다.
    하는 일: 상황별 adjust(지표 비중·기준 바꾸기, basis 앞에 "[상황 이름]"), checks(구성 체크 추가),
             skip_checks(맞지 않는 체크 빼기, 예: 사과에는 "결론 먼저(S2)"를 뺌)
    상황은 AI가 짐작하지 않고 발표자가 고른다 — 짐작이 틀리면 기준 전체가 틀어지므로 (결정기록 5)
    """
    ctx = [c for c in CONTEXTS if c in (context or [])]
    if not ctx:
        return rubric
    r = copy.deepcopy(rubric)
    skip = set()
    for c in ctx:
        conf = r["contexts"][c]
        for a in conf.get("adjust", []):
            part = next(p for p in r["items"][a["item"]]["parts"] if p["metric"] == a["metric"])
            for f in a.get("drop", []):
                part.pop(f, None)
            part.update({k: v for k, v in a.items() if k not in ("item", "metric", "drop", "basis")})
            part["basis"] = f"[{conf['label']}] {a['basis']}"
        if "structure" in r["items"]:
            r["items"]["structure"]["checks"] += conf.get("checks", [])
        skip |= set(conf.get("skip_checks", []))
    if "structure" in r["items"]:
        r["items"]["structure"]["checks"] = [x for x in r["items"]["structure"]["checks"] if x["id"] not in skip]
    r["applied_context"] = ctx
    return r


def round1(x):
    """소수 1자리 사사오입(.5는 늘 올림). 점수 반올림은 모두 이것으로 (구현기록 218).

    왜: 파이썬 round는 짝수 반올림인 데다 1.15가 컴퓨터에선 1.1499…라, 항목 두 개 평균이 x.x5일 때(아주 흔함) 위·아래가
        들쭉날쭉했다 — (1.0, 1.3) → 1.1(내림), (4.1, 4.2) → 4.2(올림). 총점 0.1 = 100점으로 2.5점이라 회차 비교가 흔들린다.
    방법: total_100과 같은 보정(+1e-9)으로 표현 오차를 넘긴 뒤 내림
    """
    return None if x is None else math.floor(x * 10 + 0.5 + 1e-9) / 10


def part_score(value, p):
    """지표 값 하나를 1~5점으로 바꾼다(기준표의 지표 설정 p대로). 값이 없으면 None(측정 불가).

    방식(p["type"]):
      - higher(클수록 좋음): x1이면 1점, x5면 5점, 그 사이는 직선
      - lower(작을수록 좋음): x5 이하면 5점, x1 이상이면 1점, 그 사이는 직선
      - range(범위 안이 좋음): ideal 범위 안이면 5점, 벗어난 만큼 tol당 4점씩 깎음(tol은 아래·위 따로 줄 수 있음)
    출력: 1.0~5.0 사이로 자른 점수(소수 2자리)
    """
    if value is None:
        return None
    t = p["type"]
    if t == "higher":
        x1, x5 = p["x1"], p["x5"]
        s = 1 + 4 * (value - x1) / (x5 - x1)
    elif t == "lower":
        x5, x1 = p["x5"], p["x1"]
        s = 1 + 4 * (x1 - value) / (x1 - x5)
    else:  # range
        lo, hi = p["ideal"]
        tol_lo, tol_hi = p["tol"] if isinstance(p["tol"], list) else (p["tol"], p["tol"])
        off = (lo - value) / tol_lo if value < lo else (value - hi) / tol_hi if value > hi else 0
        s = 5 - 4 * off
    score = round(max(1.0, min(5.0, s)), 2)
    # 백엔드는 5.0을 기준 충족으로 표시하므로 문턱 바로 밖의 실제 차이를 보존한다.
    return s if score == 5 and s < 5 else score


def fmt(rubric, key, v):
    """지표 값을 리포트에 보일 글자로(예: "336음절/분", "97%"). 값이 없으면 "측정 불가"."""
    if v is None:
        return "측정 불가"
    meta = rubric["metrics"][key]
    if meta.get("shoulder"):  # 몸 흔들림: "0.065배" 대신 "어깨너비의 약 6%" (팀 요청 4절 5번)
        return f"어깨너비의 약 {v * 100:.0f}%"
    if meta.get("pct"):
        percent = v * 100
        if 0 < percent < 0.1:
            return "0.1% 미만"
        if 99.9 < percent < 100:
            return "99.9% 초과"
        return f"{percent:.1f}".removesuffix(".0") + "%"
    return f"{v:.{meta['fmt']}f}{meta['unit']}"


def part_value_text(rubric, key, value, part):
    text = fmt(rubric, key, value)
    if value is None or not rubric["metrics"][key].get("pct"):
        return text
    bounds = part["ideal"] if part["type"] == "range" else [part["x5"]]
    for bound in bounds:
        if value != bound and text == fmt(rubric, key, bound):
            return f"{text} {'초과' if value > bound else '미만'}"
    return text


def target_text(rubric, key, p):
    """지표의 만점 기준을 글자로(예: "기준 260음절/분~350음절/분", "85% 이상이면 만점", "한 번도 없으면 만점")."""
    f = lambda v: fmt(rubric, key, v)
    if p["type"] == "range":
        return f"기준 {f(p['ideal'][0])}~{f(p['ideal'][1])}"
    # 사용자가 읽는 문장이라 "100% 이상", "0.0회/분 이하" 대신 쉬운 말로 (팀 요청 4절 4번)
    if p["type"] == "higher":
        if rubric["metrics"][key].get("pct") and p["x5"] >= 1:
            return "모두 통과하면 만점"
        return f"{f(p['x5'])} 이상이면 만점"
    if p["x5"] == 0:
        return "한 번도 없으면 만점"
    return f"{f(p['x5'])} 이하면 만점"


def score_items(metrics, rubric):
    """지표 값들로 항목 점수(발화 속도·전달력·자신감·톤앤매너, 구성)를 낸다.

    입력: metrics = {지표 이름: 값}(audio·motion 등에서 모은 것), rubric = 기준표(상황 적용 뒤)
    출력: {항목 id: {label, desc, rule_score(규칙 점수), score(최종, 처음엔 규칙 점수와 같음), llm_adjust(0),
                    parts(지표별 값·점수·비중·기준·출처), evidence(근거 문장), missing(못 잰 지표), coverage(잰 비중 합),
                    in_total(종합에 넣는지), status}}
    항목 점수 = 잰 지표들의 비중 가중 평균(못 잰 지표는 빼고 남은 비중으로 나눔), 100점 표시에만 정수 반올림.
    기준값: 잰 비중이 그 항목 전체 비중의 절반 미만이면 항목 점수를 내지 않음(남은 지표만으로 만점이 나오는 것 방지) — 근거 기록 없음(설계값)
    coverage = 잰 비중 ÷ 전체 비중(0~1). 예전엔 비중 합 절댓값이라 상황(결정 요청)이 비중을 늘리면(전달력 1.2) 같은 측정인데
    0.5 기준을 넘나들어 총점에 들어가는 항목 수가 바뀌었다(구현기록 218)
    """
    items = {}
    for iid, item in rubric["items"].items():
        parts, wsum, ssum = [], 0, 0
        for p in item["parts"]:
            v = metrics.get(p["metric"])
            s = part_score(v, p)
            parts.append({"metric": p["metric"], "label": rubric["metrics"][p["metric"]]["label"],
                          "value": v, "value_text": part_value_text(rubric, p["metric"], v, p), "score": s,
                          "weight": p["weight"], "target": target_text(rubric, p["metric"], p),
                          "source": rubric["metrics"][p["metric"]]["source"]})
            if s is not None:
                wsum += p["weight"]
                ssum += p["weight"] * s
        # 비중의 절반 이상을 못 쟀으면 점수를 내지 않는다 (남은 지표만으로 만점이 나오는 것 방지). 비율로 본다(상황이 비중 합을 바꿔도 같게)
        full = sum(p["weight"] for p in item["parts"]) or 1.0
        share = wsum / full
        rule = round(ssum / wsum, 10) if wsum > 0 and share >= 0.5 - 1e-9 else None
        evidence = [f"{x['label']} {x['value_text']} ({x['target']}) → {x['score']:.1f}점"
                    for x in parts if x["score"] is not None]
        missing = [x["label"] for x in parts if x["score"] is None]
        items[iid] = {"label": item["label"], "desc": item["desc"], "rule_score": rule,
                      "score": rule, "llm_adjust": 0, "parts": parts, "evidence": evidence,
                      "missing": missing, "coverage": round(share, 2),
                      "in_total": item.get("in_total", True), "status": item.get("status")}
        items[iid]["focus"] = pick_focus(items[iid])
    return items


def pick_focus(item):
    """항목에서 가장 고칠 지표(focus) 하나를 고른다. 화면은 "이 항목은 이것부터"로 바로 쓴다 (팀 요청 4절 9번, 구현기록 35·86).

    입력: item score_items가 만든 항목 하나(rule_score, parts) / 출력: {metric, label, value_text, target, score} 또는 None
    고르는 법: 점수가 있는 지표 중 점수가 가장 낮은 것.
    안 고름(None):
      - 항목 점수가 없을 때(잰 지표 비중이 0.5 미만이라 측정 불가): 남은 지표 하나로 "가장 고칠 지표"를 말하면 틀린 안내가 된다.
        예) 감지 결과 없이 올린 파일 → 시선·안정감에 "긴 멈춤 5.0점"이 집중 지표로 나왔다(11/19 배포 시험, 진행기록 362)
      - 가장 낮은 지표도 만점(5점)일 때: 고칠 것이 없다
    왜 여기서: 예전에는 LLM 코칭(llm.coach)이 프롬프트를 만들며 골라서, LLM을 안 쓰거나 다시 채점(rescore)하면 칸이 사라졌다.
              11/19 팀 요청(임승민)으로 엔진 화면·팀 앱이 같은 규칙을 쓰게 엔진이 거르고, 점수를 낼 때 같이 고른다
    """
    if item.get("rule_score") is None:
        return None
    scored = [p for p in item.get("parts", []) if p.get("score") is not None]
    if not scored:
        return None
    w = min(scored, key=lambda p: p["score"])
    if w["score"] >= 5:
        return None
    return {"metric": w["metric"], "label": w["label"], "value_text": w["value_text"],
            "target": w["target"], "score": w["score"]}


def total_items(items, rubric):
    """기준표 순서로 종합점수 대상 중 측정된 항목을 반환한다."""
    return [key for key, definition in rubric["items"].items()
            if definition.get("in_total", True) and items.get(key, {}).get("score") is not None]


def total(items, rubric):
    """항목 원점수 평균. 전체 측정이 필요한 기준표에서는 결측 시 보류한다."""
    return report_total(items, rubric)["total"]


def total_100(total):
    """총점(1~5)을 100점으로 바꾼다: (총점 − 1) ÷ 4 × 100, 정수로 반올림. 총점이 없으면 None (결정기록 29, 구현기록 100).

    왜: 사용자 화면에서 점수 차이가 더 잘 보이게 100점으로 보여 줄 수 있게(고도화 1번). 엔진 안의 점수·기준표·회차 비교는
        1~5 그대로 두고 이 칸만 더한다. 화면에 1~5와 100 중 무엇을 크게 보일지는 프론트가 고른다.
    방법: 리포트에 적힌 총점으로 계산해 두 칸이 늘 서로 맞게 한다(예: 4.1 → 77.5 → 78, 5.0 → 100, 1.0 → 0).
          1점 = 0점인 이유: 1~5 척도의 바닥을 0으로 둬야 "만점의 몇 %"로 읽힌다(점수 × 20이면 최저가 20점이 됨).
    한계: 1~5 사이를 직선으로 늘린 것일 뿐 측정의 정확도가 달라지지는 않는다. 근거 있는 공식 환산표는 없음(PSCR·NCA도 없음)
    """
    if total is None:
        return None
    return int(round((total - 1) / 4 * 100 + 1e-9))


def add_score_100(items):
    """항목마다 score_100 = total_100(score)를 붙인다. 점수가 없으면(측정 불가) None (구현기록 100).

    왜: 팀 Figma(수정안 v4 리포트 탭 1·3)가 총점뿐 아니라 항목 카드·회차 비교 줄도 100점으로 그린다.
        환산 공식을 엔진 한 곳에 두어 총점·항목이 늘 같은 규칙으로 맞게(프론트가 따로 계산하지 않게).
    언제: 최종 점수가 정해진 다음, 리포트를 묶을 때(pipeline.analyze·rescore).
    """
    for it in items.values():
        it["score_100"] = total_100(it.get("score"))
    return items


def total_basis(items, rubric):
    """측정된 대상 항목 수와 기준표의 전체 대상 항목 수."""
    of = sum(1 for it in rubric["items"].values() if it.get("in_total", True))
    return {"used": len(total_items(items, rubric)), "of": of}


def report_total(items, rubric, hold=None):
    """새 분석과 다시 채점에서 같은 기준으로 산식과 보류 사유를 기록한다."""
    measured = total_items(items, rubric)
    basis = total_basis(items, rubric)
    if hold and hold.get("reason") == "incomplete_items":
        hold = None  # 다시 채점할 때 측정 가능 항목이 달라질 수 있다.
    # 종합에 필요한 최소 항목 수(12/4 은주 결정): 다섯 항목 중 3개 이상 쟀으면 잰 항목끼리 평균, 2개 이하면 보류.
    # 왜: 1.4는 하나라도 못 재면(얼굴이 안 잡힘·구성 판정 실패) 종합점수가 비어 운영에서 자주 안 나왔다.
    #     2개 평균은 결정 43 전 문제(영상만 올리면 발화 속도·전달력 둘로 5.0이 쉽게 나옴)라 3개부터. 몇 개로 냈는지는 total_basis로 화면에 보임
    min_items = rubric.get("total_min_items")
    need = basis["of"] if min_items is None and rubric.get("total_requires_all") else (min_items or 0)
    if not hold and basis["used"] < need:
        missing = [item["label"] for key, item in rubric["items"].items()
                   if item.get("in_total", True) and key not in measured]
        hold = {"reason": "incomplete_items", "message": f"{', '.join(missing)} 항목의 측정 근거가 부족해요"}
    value = None
    if measured and not hold:
        value = round(sum(items[key]["score"] for key in measured) / len(measured), 10)
    return {"total": value, "total_100": total_100(value), "total_items": measured,
            "total_basis": basis, "score_hold": hold}


def _overlap(a0, a1, b0, b1):
    """두 구간 [a0, a1]과 [b0, b1]이 겹치는 길이(초). 안 겹치면 0."""
    return max(0, min(a1, b1) - max(a0, b0))


# 구간 지적 종류(code)마다 고치는 방법 한 줄. 프런트·백엔드는 문장 대신 code를 본다 (팀 요청 report_json_요청사항_1107, 구현기록 35)
SEGMENT_TIPS = {
    "FAST_SPEECH": "문장 끝마다 반 박자 쉬어 보세요",
    "SLOW_SPEECH": "이 부분은 미리 소리 내어 읽어 보고 문장을 짧게 끊어 말해 보세요",
    "QUIET_VOICE": "문장 끝까지 같은 크기로, 뒷줄 청중에게 말하듯 해 보세요",
    "TRAILING_DROP": "문장 마지막 두 글자까지 힘을 빼지 말고 말해 보세요",
    "FILLER": "'음·어'가 나올 것 같으면 소리 대신 잠깐 멈춰 보세요",
    "MID_PAUSE": "이 부분 내용을 한 번 더 연습해서 문장 중간에 끊기지 않게 해 보세요",
    "LONG_SILENCE": "다음 문장의 첫마디를 미리 정해 두고, 숨 한 번 쉰 뒤 바로 이어 가 보세요",
    "GAZE_AWAY": "말하는 동안에는 청중 쪽을 보고, 대본은 슬라이드마다 첫 문장만 확인해 보세요",
    "FACE_TOUCH": "영상에서 손의 위치를 확인해 보세요",
    "BODY_SWAY": "상체를 한자리에 두고, 움직임은 손짓으로 옮겨 보세요",
    "FACE_NOT_VISIBLE": "얼굴과 어깨가 화면 안에 들어오게 카메라를 맞춰 보세요",
    "GOOD_GESTURE": "손 움직임이 말의 어느 부분(숫자·핵심 낱말)과 겹쳤는지 영상으로 확인해 보세요",
    "SLIDE_STARE": "슬라이드는 가리키며 2~3초만 보고, 설명은 청중을 보며 이어 가 보세요",
    "SLIDE_REF": "핵심 숫자·그림을 말할 때 이렇게 가리키고 청중으로 돌아오는 방식을 이어 가 보세요",
}
SEGMENT_ITEM = {"FAST_SPEECH": ("speech_rate", "improve"), "SLOW_SPEECH": ("speech_rate", "improve"),
                "QUIET_VOICE": ("delivery", "improve"), "TRAILING_DROP": ("delivery", "improve"),
                "FILLER": ("delivery", "improve"), "MID_PAUSE": ("confidence", "improve"),
                "LONG_SILENCE": ("confidence", "improve"),
                "GAZE_AWAY": ("confidence", "improve"), "FACE_TOUCH": ("confidence", "hold"),
                "BODY_SWAY": ("confidence", "improve"),
                "FACE_NOT_VISIBLE": ("confidence", "hold"), "GOOD_GESTURE": ("tone_manner", "good"),
                "SLIDE_STARE": ("confidence", "improve"), "SLIDE_REF": ("tone_manner", "good")}
GOOD_PER_CODE = 2  # 같은 칭찬은 리포트당 최대 2개 (영상 9에서 17개 중 7개가 같은 칭찬이라 고칠 점이 묻혔음)
# 쉼 맥락 후보(구현기록 181, 12/1 리뷰: 관측과 해석 구분): 이유를 확정하지 않고 '후보'로만 붙인다. 후보가 붙은 쉼은 고칠 점이 아니라 확인(hold)
_PAUSE_NOTE = {"restart": " · 앞의 말을 처음부터 다시 한 것일 수 있어요(되말하기 후보)",
               "transition": " · 다음 부분으로 넘어가기 직전이에요(전환 후보)"}
_DIR_TEXT = {"down": "아래쪽을 {s}초 봤어요 (대본을 봤을 수 있어요)", "up": "위쪽을 {s}초 봤어요", "side": "옆쪽을 {s}초 봤어요"}
FACE_TOUCH_TEXT = "손이 얼굴 근처에 머물렀어요. 실제 접촉 여부는 판단하기 어려워요."


def review_saved_face_touches(findings):
    """이전 회차 재채점에도 W-J5의 접촉 판단 보류를 적용하고, 원래 시각·관측값은 보존한다."""
    return [dict(f, type=SEGMENT_ITEM["FACE_TOUCH"][1], text=FACE_TOUCH_TEXT, tip=SEGMENT_TIPS["FACE_TOUCH"])
            if f.get("code") == "FACE_TOUCH" else f for f in findings]


def _segment_text(f):
    """code·value·baseline으로 보일 문장을 만든다. 합친 뒤에도 같은 함수로 다시 만든다."""
    c, v, b = f["code"], f["value"], f["baseline"]
    note = f", 평소 {b:.0f}" if b else ""
    if c == "FAST_SPEECH":
        return f"이 구간 말 속도 약 {v:.0f}음절/분{note.replace(', 평소', ' · 이번 발표 평균')}"
    if c == "SLOW_SPEECH":
        return f"이 구간 말 속도 약 {v:.0f}음절/분{note.replace(', 평소', ' · 이번 발표 평균')}"
    if c == "QUIET_VOICE":
        return f"목소리가 작아졌어요 (평소보다 {v:.0f}dB 작음)"
    if c == "TRAILING_DROP":
        return f"말끝이 작아져요 ({v:.0f}dB 감소)"
    if c == "FILLER":  # 소리로 찾은 것은 따로 밝힌다 (받아 적기에 없는 "음·어", 구현기록 41)
        bits = list(f["_words"]) + ([f"소리로 찾은 음·어 {f['_sound']}"] if f.get("_sound") else [])
        return f"군말이 {v}번 나왔어요 ({', '.join(bits)})"
    if c == "MID_PAUSE":
        return f"문장 중간에 {v:.1f}초 쉼이 있었어요" + _PAUSE_NOTE.get(f.get("_ctx"), "")
    if c == "LONG_SILENCE":
        return f"두 발화 사이에 {v:.1f}초 쉼이 있었어요" + _PAUSE_NOTE.get(f.get("_ctx"), "")
    if c == "GAZE_AWAY":
        return _DIR_TEXT.get(f.get("direction"), "시선이 청중에게서 벗어나 있어요 ({s}초)").format(s=f"{v:.0f}")
    if c == "FACE_TOUCH":
        return FACE_TOUCH_TEXT
    if c == "BODY_SWAY":
        sw = f.get("_swings")
        if sw is None:
            return f"몸이 좌우로 흔들려요 ({v:.0f}초)"
        if sw <= 1:
            return f"몸 위치가 한쪽으로 옮겨졌다 돌아왔어요 ({v:.0f}초)"
        return f"몸이 좌우로 {sw}번 왕복했어요 ({v:.0f}초)"
    if c == "FACE_NOT_VISIBLE":
        return f"얼굴이 화면에 안 보여요 ({v:.0f}초): 이 구간 시선·표정은 판단 보류"
    if c == "SLIDE_STARE":
        spoke = f.get("_spoke")
        if spoke is None:
            return f"슬라이드 쪽으로 몸을 돌린 채 {v:.1f}초 동안 말했어요"
        return f"슬라이드 쪽으로 몸을 돌린 {v:.1f}초 중 {spoke:.1f}초 동안 말했어요"
    if c == "SLIDE_REF":
        return f"슬라이드를 가리키고 바로 청중으로 돌아왔어요 (가리키기 {v:.0f}번)"
    return f"이 구간에서 손 움직임이 {v}회 감지됐어요"


def _derive(m):
    """묶은 뒤 사건에서 왕복 수, 발화 시간, 쉼 맥락과 판단 보류 여부를 정한다."""
    c, ev = m["code"], m["events"]
    if c == "BODY_SWAY" and ev and all("swings" in e for e in ev):
        uniq = {(e["start"], e["end"]): e["swings"] for e in ev}
        m["_swings"] = sum(uniq.values())
        if m["_swings"] <= 1:
            m["_type"] = "hold"
    if c == "SLIDE_STARE" and ev and all("speech_sec" in e for e in ev):
        m["_spoke"] = round(sum({(e["start"], e["end"]): e["speech_sec"] for e in ev}.values()), 1)
    if c in ("MID_PAUSE", "LONG_SILENCE"):
        top = max(ev, key=lambda e: e["end"] - e["start"]) if ev else {}
        m["_ctx"] = top.get("context")
        if m["_ctx"] in _PAUSE_NOTE:
            m["_type"] = "hold"


def _slide_long(motion_ev, a, b):
    """이 창에서 슬라이드 쪽을 '오래 본'(kind long) 시간(초). 시선 이탈이 대부분 이것이면 GAZE_AWAY 대신 SLIDE_STARE로 (구현기록 180)."""
    return sum(_overlap(a, b, x["start"], x["end"]) for x in ((motion_ev.get("slide") or {}).get("looks") or []) if x["kind"] == "long")


def _span(x):
    """사건 하나의 정확한 시각 {start, end}(초, 소수 둘째 자리). findings[].events에 쓴다 (구현기록 46)."""
    return {"start": round(float(x["start"]), 2), "end": round(float(x["end"]), 2)}  # numpy 숫자도 일반 숫자로


def find_segments(audio_ev, motion_ev, duration, rubric):
    """10초 창마다 기준을 벗어난 것을 찾고, 이웃한 같은 문제는 하나로 묶는다.

    입력: audio_ev = analyze_audio의 사건, motion_ev = analyze_motion의 사건, duration = 길이(초), rubric = 기준표
    출력: [{item(어느 항목), type(improve 고칠 점 / good 잘한 점 / hold 판단 보류), start, end(초), text,
            code(종류, SEGMENT_TIPS의 키), value(그 구간에서 잰 값, 없으면 null), baseline(비교 기준, 없으면 null),
            slide(null — pipeline.attach_slides가 채움), tip(고치는 방법 한 줄), (시선이면) direction}] 시간순
    규칙(창 하나에서, 한 구간에 문제가 둘이면 지적도 둘):
    문구는 관측 먼저(구현기록 181, 12/1 리뷰: 관측과 해석 구분): 속도는 "이 구간 말 속도 약 N음절/분 · 이번 발표 평균 M"(빠르다·느리다를 단정 안 함),
      쉼은 "N초 쉼이 있었어요" + 맥락 후보(되말하기·전환이면 확인 hold), 손이 얼굴에 가까운 관측은 접촉 여부 보류(W-J5, 단일 채점 3/7),
      흔들림은 왕복 수(1번 이하면 "옮겨졌다 돌아옴", hold), 손짓 칭찬은 "손 움직임이 N회 감지됐어요"(대상·효과는 근거 생기면)
      - FAST_SPEECH 말이 빨라요: 창 속도 > 본인 평소(10초 창 중앙값) × fast_rel 1.25, 단 450(fast_abs_max)은 늘 넘으면 지적
        [실영상] 기준표 v0.5, ×1.15/1.20/1.25/1.30 비교 후 고름(결정기록 11: 잡음 3/3, 오탐 14).
        창이 6개(1분) 미만이면 예전 절대값 fast_spm 380. value = 속도, baseline = 평소 속도
      - SLOW_SPEECH 말이 느려요: 창 속도 < slow_spm 200 — 근거 기록 없음. value = 속도, baseline = 평소 속도
      - FACE_NOT_VISIBLE 판단 보류: 창의 50% 이상 얼굴이 안 보임 → 시선을 탓하지 않음 (구현기록 27). value = 안 보인 초
      - GAZE_AWAY 시선: 창의 gaze_away_ratio 0.5 이상 시선 벗어남 — 근거 기록 없음. value = 벗어난 초, direction = down/up/side
      - MID_PAUSE: 문장 중간 긴 멈춤. value = 가장 긴 멈춤(초)
      - LONG_SILENCE: 문장 사이 긴 침묵(long_silence_sec 3.5초 이상, 구현기록 69). value = 가장 긴 침묵(초)
      - FILLER: 군말 2개 이상 — 2개는 근거 기록 없음. value = 개수
        (예전에는 둘을 "머뭇거림" 하나로 섞어 냈다. 고치는 방법이 달라 나눔, 구현기록 35)
      - TRAILING_DROP 말끝이 작아져요: 말끝 감소 > 8dB(기준표 trailing_drop_db의 x1과 같은 값) — [근거 없음]. value = 감소 dB
      - QUIET_VOICE 목소리가 작아졌어요: 작은 문장이 그 창에서 시작(기준 3.5dB는 audio.quiet_sentences). value = 평소보다 작은 dB
      - FACE_TOUCH 손이 얼굴 근처에 머문 구간이 이 창에서 시작. value = 관측 횟수
      - BODY_SWAY 몸이 흔들려요: 몸 흔들린 구간이 창의 50% 이상, 판단 보류 창은 제외(구현기록 66). value = 흔들린 초
      - GOOD_GESTURE 잘한 점(손짓): 고칠 점·판단 보류가 없고 손짓 2회 이상, 속도 270~360 — 근거 기록 없음. value = 손짓 수
    events(정확한 시각, 형식 1.0에 추가한 칸 — 구현기록 46): 그 지적의 근거가 된 사건 하나하나의 시각.
      순간 사건은 {t}, 구간 사건은 {start, end}. FILLER는 word("음·어(소리)"면 소리로 찾은 것), TRAILING_DROP·QUIET_VOICE는
      value(dB), GAZE_AWAY는 dir. 사건이 창 밖으로 걸쳐 있으면 잘라 내지 않고 원래 시각 그대로.
      말 속도(FAST/SLOW_SPEECH)는 10초 평균이라 순간 시각이 없어 []
    묶기: 같은 code가 바로 이어지면 하나로. 초·횟수는 더하고, 속도는 빠르면 가장 빠른 값·느리면 가장 느린 값, 멈춤·dB는 가장 큰 값
    칭찬: 같은 code의 잘한 점은 리포트당 GOOD_PER_CODE(2)개까지, 손짓이 많은 것부터
    관련 기록: 구현기록 27, 28, 35 / 결정기록 11
    """
    seg = rubric["segments"]
    win = seg["window_sec"]
    found = []
    rate = {round(w["start"]): w for w in audio_ev.get("rate_windows", [])}
    # "말이 빨라요"는 본인 평소 속도(10초 창 중앙값) 대비로 본다. 절대값 380은 평소 빠른 사람에게
    # 정상 구간에도 계속 떴다(실영상 A에서 6~7번). 창이 적으면(1분 미만) 예전 절대 기준 (구현기록 28)
    spms = [w["spm"] for w in rate.values()]
    if len(spms) >= 6 and seg.get("fast_rel"):
        base = float(np.median(spms))
        fast_thr = min(base * seg["fast_rel"], seg.get("fast_abs_max", 1e9))
    else:
        base, fast_thr = None, seg["fast_spm"]
    baseline = round(base) if base else None

    def add(code, a, b, value, baseline=None, events=None, **kw):
        found.append({"code": code, "start": a, "end": b, "value": value, "baseline": baseline,
                      "events": events or [], **kw})

    # ── 10초 창을 차례로 보며 규칙에 걸리는 것을 모은다
    t = 0.0
    while t < duration:
        a, b = t, min(t + win, duration)
        rw = rate.get(round(a))
        if rw and rw["spm"] > fast_thr:
            add("FAST_SPEECH", a, b, round(rw["spm"]), baseline)
        elif rw and rw["spm"] < seg["slow_spm"]:
            add("SLOW_SPEECH", a, b, round(rw["spm"]), baseline)
        runs = [(x, _overlap(a, b, x["start"], x["end"])) for x in motion_ev.get("gaze_away", [])]
        away = sum(o for _, o in runs)
        lost = sum(_overlap(a, b, x["start"], x["end"]) for x in motion_ev.get("unobserved", []))
        if lost / (b - a) >= 0.5:
            add("FACE_NOT_VISIBLE", a, b, round(lost, 1),
                events=[_span(x) for x in motion_ev.get("unobserved", []) if _overlap(a, b, x["start"], x["end"]) > 0])
        elif away / (b - a) >= seg["gaze_away_ratio"] and _slide_long(motion_ev, a, b) < 0.5 * away:
            main = max(runs, key=lambda r: r[1])[0]  # 이 창에서 가장 오래 벗어난 구간의 방향
            add("GAZE_AWAY", a, b, round(away, 1), direction=main.get("dir"), _dir_sec=away,
                events=[{**_span(x), "dir": x.get("dir")} for x, o in runs if o > 0])
        # 쉼 맥락(구현기록 180, analysis/pause_context): 끝난 뒤·처음부터 다시·전환 쉼은 '끊김'으로 지적하지 않는다.
        # 기준표 segments.pause_skip_contexts가 없으면(옛 기준표) 예전처럼 모두 지적
        skip_ctx = set(seg.get("pause_skip_contexts") or [])
        hes = [h for h in audio_ev.get("hesitations", []) if a <= h["start"] < b and h.get("context") not in skip_ctx]
        fil = [f for f in audio_ev.get("fillers", []) if a <= f["t"] < b]
        if hes:
            top = max(hes, key=lambda h: h["end"] - h["start"])
            add("MID_PAUSE", a, b, round(top["end"] - top["start"], 1), events=[{**_span(h), "context": h.get("context")} for h in hes],
                _ctx=top.get("context"))
        # LONG_SILENCE(구현기록 69): 문장 사이 긴 침묵(audio events.long_silences)이 이 창에서 시작. value = 가장 긴 침묵(초)
        ls = [x for x in audio_ev.get("long_silences", []) if a <= x["start"] < b and x.get("context") not in skip_ctx]
        if ls:
            top = max(ls, key=lambda x: x["end"] - x["start"])
            add("LONG_SILENCE", a, b, round(top["end"] - top["start"], 1), events=[{**_span(x), "context": x.get("context")} for x in ls],
                _ctx=top.get("context"))
        if len(fil) >= 2:
            add("FILLER", a, b, len(fil), _words=sorted({f["word"].strip(",. ") for f in fil if f.get("source") != "sound"}),
                _sound=sum(1 for f in fil if f.get("source") == "sound"),
                events=[{"t": round(float(f["t"]), 2), "word": f["word"].strip(",. ") if f.get("source") != "sound" else "음·어(소리)"}
                        for f in fil])
        drops = [d for d in audio_ev.get("trailing", []) if a <= d["t"] < b and d["drop"] > 8]
        if drops:
            add("TRAILING_DROP", a, b, round(max(d["drop"] for d in drops), 1),
                events=[{"t": round(float(d["t"]), 2), "value": round(float(d["drop"]), 1)} for d in drops])
        qs = [x for x in audio_ev.get("quiet", []) if a <= x["start"] < b]
        if qs:
            add("QUIET_VOICE", a, b, round(max(x["below"] for x in qs), 1),
                events=[{**_span(x), "value": round(float(x["below"]), 1)} for x in qs])
        # BODY_SWAY(구현기록 66): 몸이 흔들린 구간(motion events.sways)이 창의 절반 이상. 얼굴이 안 보여 판단 보류한 창은 뺀다
        #   (몸을 기울여 화면 밖으로 나간 것은 "보류"로 이미 알림). value = 흔들린 초
        sw_runs = [(x, _overlap(a, b, x["start"], x["end"])) for x in motion_ev.get("sways", [])]
        swayed = sum(o for _, o in sw_runs)
        if swayed / (b - a) >= 0.5 and not any(f["start"] == a and f["code"] == "FACE_NOT_VISIBLE" for f in found):
            add("BODY_SWAY", a, b, round(swayed, 1),
                events=[{**_span(x), "value": x["value"], **({"swings": x["swings"]} if "swings" in x else {})} for x, o in sw_runs if o > 0])
        # SLIDE_STARE·SLIDE_REF(구현기록 180): 몸이 슬라이드 쪽으로 돈 구간(motion events.slide.looks).
        #   오래 봄(slide_ref_max_sec 초과)이 이 창에서 시작하면 고칠 점 — 시선 이탈(GAZE_AWAY) 대신 이유가 분명한 문구로.
        #   가리키기가 있고 그 창의 슬라이드 보기가 모두 '참조'(짧게 보고 돌아옴)면 잘한 점(아래 칭찬 조건과 같이)
        sl = motion_ev.get("slide") or {}
        # 그동안 말한 비율(pipeline이 단어 시각으로 붙임)이 slide_stare_speech 미만이면 '말하며 본 것'이 아니라 지적 안 함
        longs = [x for x in sl.get("looks", []) if x["kind"] == "long" and a <= x["start"] < b
                 and x.get("speech_ratio", 1.0) >= seg.get("slide_stare_speech", 0.5)]
        if longs:
            add("SLIDE_STARE", a, b, round(sum(x["end"] - x["start"] for x in longs), 1),
                events=[{**_span(x), **({"speech_sec": x["speech_sec"]} if "speech_sec" in x else {})} for x in longs])
        touch = [x for x in motion_ev.get("face_touches", []) if a <= x["start"] < b]
        if touch:
            add("FACE_TOUCH", a, b, len(touch), events=[{**_span(x), **({"kind": x["kind"]} if "kind" in x else {})} for x in touch])
        g = [x for x in motion_ev.get("gestures", []) if a <= x["t"] < b]
        # 고칠 점이나 판단 보류(얼굴 안 보임)가 있는 창에는 칭찬을 붙이지 않는다 (구현기록 34 의심 2번, 35에서 고침)
        has_issue = any(f["start"] == a and SEGMENT_ITEM[f["code"]][1] in ("improve", "hold") for f in found)
        if not has_issue and len(g) >= 2 and (not rw or 270 <= rw["spm"] <= 360):
            add("GOOD_GESTURE", a, b, len(g), events=[{"t": round(float(x["t"]), 2)} for x in g])
        # SLIDE_REF 순서 확인(구현기록 183): "가리키고 돌아왔다"는 ① 가리키기가 몸을 돌린 동안(또는 돌기 직전 ref_lead_sec 안)에
        #   시작하고 ② 그 몸 돌림이 '참조'(짧게)이며 ③ 가리키기가 끝난 뒤 slide_ref_max_sec 안에 몸이 정면으로 돌아온 짝만.
        #   예전(180)은 같은 창에 가리키기와 짧은 보기가 있기만 하면 순서와 상관없이 칭찬했다.
        #   몸 돌림은 turns(얼굴 방향을 안 봄) — 얼굴은 청중에 둔 채 몸만 돌려 가리켜도 칭찬한다
        pairs = []
        for p in (x for x in sl.get("points", []) if a <= x["start"] < b):
            lk = next((l for l in sl.get("turns", sl.get("looks", [])) if l["kind"] == "ref"
                       and l["start"] - seg.get("ref_lead_sec", 1.0) <= p["start"] <= l["end"]
                       and l["end"] <= p["end"] + seg.get("slide_ref_back_sec", 3.0)), None)
            if lk:
                pairs.append({"start": round(float(min(p["start"], lk["start"])), 2), "end": round(float(lk["end"]), 2),
                              "point": [round(float(p["start"]), 2), round(float(p["end"]), 2)],
                              "turn": [round(float(lk["start"]), 2), round(float(lk["end"]), 2)]})
        if not has_issue and pairs:
            add("SLIDE_REF", a, b, len(pairs), events=pairs)
        t += win

    # ── 이웃한 같은 code를 하나로 묶는다
    merged = []
    for f in found:
        last = next((m for m in reversed(merged) if m["code"] == f["code"]), None)
        if last and abs(last["end"] - f["start"]) < 0.01:
            last["end"] = f["end"]
            # 정확한 시각은 이어 붙인다. 두 창에 걸친 같은 구간(시선·얼굴 안 보임)은 한 번만
            last["events"] += [e for e in f["events"] if e not in last["events"]]
            c = f["code"]
            if c in ("FAST_SPEECH", "QUIET_VOICE", "TRAILING_DROP", "MID_PAUSE", "LONG_SILENCE"):
                last["value"] = max(last["value"], f["value"])
            elif c == "SLOW_SPEECH":
                last["value"] = min(last["value"], f["value"])
            else:  # 초·횟수는 더한다 (예전에는 첫 10초 창의 값만 남았다, 구현기록 27)
                last["value"] = round(last["value"] + f["value"], 1)
            if c == "FILLER":
                last["_words"] = sorted(set(last["_words"]) | set(f["_words"]))
                last["_sound"] += f["_sound"]
            if c == "GAZE_AWAY" and f["_dir_sec"] > last["_dir_sec"]:  # 더 오래 본 쪽의 방향을 남긴다
                last["direction"], last["_dir_sec"] = f["direction"], f["_dir_sec"]
        else:
            merged.append(f)
    # ── 같은 칭찬은 GOOD_PER_CODE개까지 (손짓이 많은 것부터 남김)
    # 칭찬 종류(GOOD_GESTURE·SLIDE_REF)마다 따로 센다(구현기록 180 — 예전엔 칭찬이 GOOD_GESTURE 하나뿐이라 결과 같음)
    drop = set()
    for code in {m["code"] for m in merged if SEGMENT_ITEM[m["code"]][1] == "good"}:
        goods = sorted((m for m in merged if m["code"] == code), key=lambda m: -m["value"])
        drop |= {id(m) for m in goods[GOOD_PER_CODE:]}
    out = []
    for m in merged:
        if id(m) in drop:
            continue
        _derive(m)
        item, typ = SEGMENT_ITEM[m["code"]]
        typ = m.get("_type", typ)
        row = {"item": item, "type": typ, "start": m["start"], "end": m["end"], "text": _segment_text(m),
               "code": m["code"], "value": m["value"], "baseline": m["baseline"], "slide": None,
               "tip": SEGMENT_TIPS[m["code"]], "events": m["events"]}
        if m["code"] == "GAZE_AWAY":
            row["direction"] = m.get("direction")
        out.append(row)
    out.sort(key=lambda m: m["start"])
    return out


# 구간 지적의 quote(그 구간에 말하던 문장) 길이 상한(글자). 질의응답이 "그 순간의 핵심 한 가지"를 묻는 데 한두 문장이면 충분하고,
# 10초 창(말 속도 지적)이 문장 서너 개에 걸쳐도 질문 재료가 길어지지 않게 [설계값: 200자 ≈ 발표 문장 2~3개]
QUOTE_MAX = 200
# 구간과 겹치는 문장이 없을 때(문장 사이 멈춤·긴 침묵) 앞뒤에서 찾을 거리(초) [설계값: 긴 침묵 기준 3.5초보다 조금 넉넉히]
QUOTE_NEAR_SEC = 5.0


def attach_quotes(findings, sents):
    """구간 지적마다 quote = 그 구간에 말하던 문장을 붙인다. 못 찾으면 null (12/3 시훈 님 #300 요청).

    왜: 질의응답(qa-lab POST /api/talk/delivery)이 "느려진 그 순간에 말한 내용"으로 평가위원 질문을 만든다.
        quote가 없으면 질문을 만들지 못해, 백엔드가 words[]로 다시 잘라 붙이는 대신 시각과 전사를 가진 엔진이 한 번 붙인다.
    어떻게: ① 구간 [start, end]와 시간이 겹치는 문장을 시간순으로 잇는다(말 속도 10초 창·군말·말끝 작아짐).
            ② 겹치는 문장이 없으면(문장 사이 멈춤·긴 침묵) 멈추기 직전 문장, 없으면 바로 뒤 문장 — QUOTE_NEAR_SEC 안에서만.
            ③ QUOTE_MAX 글자를 넘으면 낱말 경계에서 자르고 "…".
    입력: findings 구간 지적 목록(직접 바뀜), sents 전사 문장 [{start, end, text}] (발표 전 점검 대화를 뺀 뒤의 문장)
    점수에는 쓰지 않는다(형식 1.8에 칸만 추가)
    """
    rows = sorted((x for x in (sents or []) if (x.get("text") or "").strip()), key=lambda x: x["start"])
    for f in findings:
        a = f.get("start")
        if a is None:
            f["quote"] = None
            continue
        b = f.get("end") if f.get("end") is not None else a
        hit = [x for x in rows if x["start"] < b and x["end"] > a]
        if not hit:
            before = [x for x in rows if x["end"] <= a and a - x["end"] <= QUOTE_NEAR_SEC]
            after = [x for x in rows if x["start"] >= b and x["start"] - b <= QUOTE_NEAR_SEC]
            hit = before[-1:] or after[:1]
        text = " ".join(x["text"].strip() for x in hit)
        if len(text) > QUOTE_MAX:
            cut = text[:QUOTE_MAX]
            text = (cut.rsplit(" ", 1)[0] if " " in cut else cut) + "…"
        f["quote"] = text or None
    return findings


def attach_slides(findings, slides):
    """구간 지적마다 그 구간이 시작한 슬라이드 번호를 붙인다. 슬라이드 정보가 없으면 null 그대로.

    입력: findings 구간 지적 목록(직접 바뀜), slides pipeline.slide_info 결과(None 가능, 말하지 않은 슬라이드는 start None)
    """
    spans = sorted((s for s in (slides or []) if s.get("start") is not None), key=lambda s: s["start"])
    for f in findings:
        span = next((s for s in spans if s["start"] <= f["start"] < s["end"]), None)
        if span is None and spans and f["start"] < spans[0]["start"]:
            span = spans[0]
        # 영상 순번은 제품 리포트의 실제 "N장" 라벨로 쓰지 않는다.
        f["slide"] = None
        if span:
            f["slide"] = span.get("page") if span.get("source") == "video" else span["n"]
    return findings
