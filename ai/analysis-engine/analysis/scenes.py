"""발표 구간의 관찰과 후보 점수. 기존 리포트·기본 점수는 읽기만 한다."""
from bisect import bisect_left
from collections import defaultdict
from functools import lru_cache
import json
import math
from pathlib import Path
import re

import numpy as np

from . import audio, crosscheck, llm, messages, motion, phonetic, scoring, script


def mean(values):
    return float(np.mean(values)) if len(values) else None


def capture(frames, samples, speech_db, contrast=None):
    """카메라 관측률·포화율과 발화/비발화 구간의 음량 차이로 측정 가능 여부를 기록한다."""
    pose = mean([bool(f.get("pose") and f.get("ls") and f.get("rs")) for f in frames])
    faces = mean([bool(f.get("face")) for f in frames])
    tops = [min(f[k][1] for k in ("nose", "ls", "rs") if f.get(k))
            for f in frames if any(f.get(k) for k in ("nose", "ls", "rs"))]
    edge = mean([y < 0.03 for y in tops])
    others = mean([f["people"] > 1 for f in frames if f.get("people") is not None])
    clipped = None if samples is None or not len(samples) else float(np.mean(np.abs(samples) >= 0.999))
    level = float(np.median(speech_db)) if len(speech_db) else None
    # [설계값] 화면 관찰 70%, 위 경계 프레임 10%, 발화 대비 배경 10 dB, 포화 표본 1%.
    checks = [("upper_body", pose, lambda x: x >= .7, "양쪽 어깨가 화면에 보이는지 확인해 보세요."),
              ("face", faces, lambda x: x >= .7, "얼굴이 화면에 보이는지 확인해 보세요."),
              ("head_edge", edge, lambda x: x <= .1, "화면 위쪽 여백을 확인해 보세요."),
              ("other_people", others, lambda x: x == 0, "화면에 다른 사람이 보이는지 확인해 보세요."),
              ("mic_dbfs", level, None, ""),
              ("speech_background_db", contrast, lambda x: x >= 10, "말소리와 배경 소음의 차이를 확인해 보세요."),
              ("clipping", clipped, lambda x: x < .01, "마이크 입력이 너무 큰지 확인해 보세요.")]
    items = []
    for kind, value, test, hint in checks:
        if test is None:
            items.append(dict(kind=kind, ok=None, value=value, message="발화 음량 참고값", informational=True))
            continue
        ok = None if value is None else bool(test(value))
        message = "측정 자료 없음" if ok is None else ("측정 범위 안" if ok else hint)
        items.append(dict(kind=kind, ok=ok, value=value, message=message))
    badge = "확인 필요" if any(i["ok"] is False for i in items) else (
        "일부 측정 불가" if any(i["ok"] is None and not i.get("informational") for i in items) else "양호")
    return dict(items=items, badge=badge)


def clarity(report):
    """의심으로 판정된 정확한 단어 위치만 제외해 평균 인식 확신도의 변화를 비교한다."""
    words = report.get("words") or []
    suspects = [(x, x["said"]) for x in (report.get("crosscheck") or {}).get("mismatches", []) if x.get("said")]
    for term in (report.get("terms") or {}).get("terms", []):
        suspects.extend((v, v["name"]) for v in term.get("variants", []) if v.get("name"))
    excluded = set()
    sentences = {s["start"]: s for s in report.get("transcript", [])}
    for entry, fragment in suspects:
        s = sentences.get(entry.get("t"))
        if not s or entry.get("status") not in (crosscheck.ST_CHECK, crosscheck.ST_CORRECTED, crosscheck.ST_UNSURE):
            continue
        group = crosscheck._sentence_words(s, words)
        text = " ".join(w["word"].strip() for w in group)
        pos = text.find(fragment)
        if pos < 0 or text.find(fragment, pos + 1) >= 0:
            continue  # 반복되어 어느 단어인지 구분할 수 없으면 보류한다.
        cursor = 0
        for word in group:
            end = cursor + len(word["word"].strip())
            if cursor < pos + len(fragment) and end > pos:
                excluded.add(id(word))
            cursor = end + 1
    valid = [w for w in words if w.get("prob") is not None and not audio.is_filler(w["word"])]
    kept = [w for w in valid if id(w) not in excluded]
    return dict(before=mean([w["prob"] for w in valid]), after=mean([w["prob"] for w in kept]),
                excluded=len(valid) - len(kept), count=len(valid))


def points_clock(slide_times, points):
    # 배점 입력은 장 번호 기준이다. JSON 객체 키는 문자열로 돌아오므로 통일한다.
    if not isinstance(points, dict):
        return []
    points = {int(k): v for k, v in points.items() if str(k).isdecimal() and
              isinstance(v, (float, int)) and math.isfinite(v) and v >= 0}
    elapsed = defaultdict(float)
    for s in slide_times or []:
        if s.get("n") is not None and s.get("dur") is not None:
            elapsed[s["n"]] += s["dur"]
    duration, total = sum(elapsed.values()), sum(points.values())
    if not duration or not total:
        return []
    return [dict(item=n, time_ratio=elapsed[n] / duration, points_ratio=p / total) for n, p in points.items()]


@lru_cache(maxsize=1)
def candidate_config():
    path = Path(__file__).resolve().parents[1] / "rubric_v1_candidate.json"
    return json.loads(path.read_text(encoding="utf-8"))


def candidate(report, rubric, a, b, pose_ok, mic_ok, previous):
    """관측 가능한 항목별 후보 점수를 남기고 두 항목이 모두 있어야 총점을 계산한다."""
    config = candidate_config()
    curves = {p["metric"]: p for item in rubric["items"].values() for p in item["parts"]}
    observed = {}
    if b > a and report.get("words"):
        events = report.get("events", {})
        for key, source, t in (("filler_per_min", "fillers", "t"), ("hesitation_per_min", "hesitations", "start")):
            if source in events:
                observed[key] = sum(a <= e[t] < b for e in events[source]) * 60 / (b - a)
        if mic_ok:
            observed["quiet_ratio"] = (report.get("metrics_raw") or {}).get("quiet_ratio")
            drops = [e["drop"] for e in events.get("trailing", []) if a <= e["t"] <= b]
            history = [e["drop"] for e in (previous or {}).get("events", {}).get("trailing", [])]
            if len(history or drops) >= 3 and drops:
                # [설계값] 세 문장 이상일 때 본인의 평소 말끝 하강폭(중앙값)을 기준으로 초과량을 센다.
                typical = float(np.median(history or drops))
                observed["trailing_drop_db"] = mean([max(0., d - typical) for d in drops])
        if pose_ok:
            tags = [r for r in (report.get("script") or {}).get("results", []) if r["status"] in script.DECIDED
                    and a <= (r.get("match") or {}).get("start", -1) < b]
            # [설계값] 1~2번의 태그로 한 회차의 톤앤매너 전체를 판단하지 않는다.
            if len(tags) >= 3:
                observed["script_gesture_rate"] = mean([r["status"] in ("on_time", "held") for r in tags])
    selected = {}
    for key, weights in config["weights"].items():
        parts = [dict(curves[name], weight=w) for name, w in weights.items()]
        selected[key] = dict(rubric["items"][key], parts=parts, in_total=(key == "delivery"))
    alt = dict(rubric, items=selected, total_requires_all=False, total_min_items=None)
    items = scoring.score_items(observed, alt)
    # 비교 실험의 기존 후보 기준표는 5점 척도에서 소수 한 자리로 반올림한다.
    for item in items.values():
        item["score"] = item["rule_score"] = scoring.round1(item["rule_score"])
    if not mic_ok:
        # 음량을 신뢰할 수 없으면 군말·멈춤은 보여 주되, 두 신호만으로 전달력을 단정하지 않는다.
        items["delivery"].update(score=None, rule_score=None, focus=None, status="마이크 품질 확인 필요")
    total = scoring.round1(scoring.total(items, alt)) if all(i["score"] is not None for i in items.values()) else None
    return dict(version=config["version"], items=scoring.add_score_100(items), total=total,
                total_100=scoring.total_100(total), total_items=scoring.total_items(items, alt),
                total_basis=scoring.total_basis(items, alt), evaluated_at=report.get("created"),
                evaluation_scope="full_analysis", evaluation_label="전체 분석 시점의 후보 점수")


def band(series, a, b):
    # 시각별 배열은 1초 버킷이다. 발표가 걸친 버킷만 사용한다.
    return [x for x in series[max(0, math.floor(a)):max(0, math.ceil(b))] if x is not None]


def st_range(hz):
    if len(hz) < 2:
        return None
    return float(np.ptp(np.percentile(12 * np.log2(hz), [10, 90])))


def weight(check, weights):
    value = weights.get(check.get("id")) or check.get("points")
    return value if isinstance(value, (float, int)) and value > 0 else 1


# 화면을 가리키는 말. [설계값] 낱말 목록 — 시험 대본·녹화 6편 전사에서 본 표현부터
DEICTIC = re.compile(r"(이|저|위|아래|왼쪽|오른쪽|여기|이쪽)\s*(그래프|표|그림|숫자|화면|장표|슬라이드|부분|수치)|보시면|보시는 것처럼|보시는 바와 같이|여기서")
DEICTIC_PAD = 1.0  # [설계값] 손짓이 낱말보다 먼저 시작하는 경향이 있어 문장 앞뒤 1초까지 본다(원문 확인 전이라 근거로 쓰지 않음)
CUE_TEXT = {"loud": "주변보다 음량이 컸어요", "pause_after": "문장 뒤에 짧게 쉬었어요", "pitch": "높낮이 폭이 넓어졌어요", "gesture": "손 움직임이 있었어요"}


def observed_text(text, cue, delta, pause, pitch_delta):
    """핵심 문장·숫자 문장에서 관측된 것만 한 줄로. 해석(적절했다)은 붙이지 않는다."""
    seen = [CUE_TEXT[k] for k, v in cue.items() if v]
    head = f"‘{text[:20]}{'…' if len(text) > 20 else ''}’라고 말할 때"
    if seen:
        return f"{head} " + ", ".join(seen)
    if all(v is None for v in cue.values()):
        return f"{head} 잴 수 있는 강조 단서가 없었어요"
    return f"{head} 강조 단서(음량·쉼·높낮이·손 움직임)가 관측되지 않았어요"


def speech_contrast(levels_db, words, start, end):
    """독립적인 단어 시각으로 구간을 정해 마이크 게인의 영향을 줄인다. 배경은 말 양끝 0.1초를 더 제외한다."""
    region = levels_db[round(start * 100):round(end * 100)]
    speech = np.zeros(len(region), dtype=bool)
    background = np.ones(len(region), dtype=bool)
    for w in words:
        lo = max(0, round(w["start"] * 100) - round(start * 100))
        hi = max(0, round(w["end"] * 100) - round(start * 100))
        speech[lo:hi] = True
        background[max(0, lo-10):hi+10] = False
    # [설계값] 각 0.3초 이상 있어야 중앙값을 비교한다.
    if speech.sum() >= 30 and background.sum() >= 30:
        return float(np.median(region[speech]) - np.median(region[background]))
    return None


def speech_rate(words):
    seconds, _ = audio.speaking_time(words)
    count = sum(audio.syllables(token) for word in words for token in word["word"].split()
                if not audio.is_filler(token))
    return count, count / seconds if seconds > 0 else None


def baseline_windows(words, start, end):
    """발표 구간 시작에 맞춘 10초 창. 단어는 시작한 창에 한 번만 센다."""
    buckets = defaultdict(list)
    for word in words:
        if start <= word["start"] < end:
            index = math.floor((word["start"] - start) / 10)
            buckets[index].append(word)
    windows = []
    for index, group in buckets.items():
        lo = start + 10 * index
        _, rate = speech_rate(group)
        if rate is not None:
            windows.append((lo, min(lo + 10, end), rate))
    return windows


def message_labels(message_text, request, start, window):
    labels = []
    if message_text and crosscheck.numbers_in(message_text):
        labels.append("수치 전달")
    if request:
        labels.append("요청")
    if start < window["start"] + 30:
        labels.append("도입")
    if start >= window["end"] - 60:
        labels.append("마무리")
    return labels


def build(report, rubric, frames=(), wav=None, levels=None, previous=None, project=None, prosody=None):
    """기본 채점 뒤에만 실행한다. 발화 구간에서 신뢰할 수 있는 관찰과 비교용 점수를 모은다."""
    words = report.get("words") or []
    win = audio.speech_window(words, report["duration"])
    a, b = win["start"] or 0, win["end"] or 0
    frames = sorted((f for f in frames if a <= f["t"] < b), key=lambda f: f["t"])
    series = report.get("series") or {}
    db = band(series.get("db", []), a, b)
    if levels is not None:
        sl = slice(int(a * 100), int(b * 100))
        db = levels[0][sl][levels[1][sl]]
    samples = wav[int(a * audio.SR):int(b * audio.SR)] if wav is not None else None
    contrast = speech_contrast(levels[0], words, a, b) if levels is not None else None
    check = capture(frames, samples, db, contrast)
    flags = {i["kind"]: i["ok"] for i in check["items"]}
    pose_ok = flags["upper_body"] and flags["face"] and flags["head_edge"] is not False
    single_presenter = flags["other_people"] is not False
    mic_ok = flags["speech_background_db"] is True and flags["clipping"] is not False
    result = dict(eval_window=win, capture_check=check, clarity_comparison=clarity(report),
                  scores_v1_candidate=candidate(report, rubric, a, b, pose_ok and single_presenter, mic_ok, previous),
                  prosody=prosody or {"pitch_range_st": None},
                  baseline="이전 회차 있음" if previous else "기준선 수집")
    emph, cards = [], []
    checks = defaultdict(list)
    for c in (report.get("messages") or {}).get("checks", []):
        if c.get("pass") and c.get("t") is not None:
            checks[c["t"]].append(c)
    weights = {m["id"]: m.get("points") for m in (project or {}).get("messages", []) if "id" in m}
    word_starts = [w["start"] for w in words]
    windows = baseline_windows(words, a, b)
    request_pattern = None
    if "request" in (report.get("context") or []):
        request_checks = rubric.get("contexts", {}).get("request", {}).get("checks", [])
        request_pattern = next((c.get("quote_must") for c in request_checks if c["id"] == "R1"), None)
    times = [f["t"] for f in frames]
    deck = {s["n"]: s["text"] for s in messages.parse_slides_text((project or {}).get("slides_text"))}
    def card(kind, obs, action, basis, badge="중", priority=1):
        cards.append(dict(id=kind, message_id=mid, t0=start, t1=end, observation=obs, next_action=action,
                          basis=basis, evidence_level="관찰" if badge == "중" else "측정", confidence_badge=badge,
                          opening=bool(start < a + 30), priority=priority * importance))
    sentences = report.get("transcript") or []
    down_frames = motion.head_drops(frames, rubric["motion_rules"]) if pose_ok else set()
    for i, s in enumerate(sentences):
        start, end, text = s["start"], s["end"], s["text"]
        if not (a <= start < end <= b + .051):
            continue
        matched = checks.get(start, [])
        msg = max(matched, key=lambda c: weight(c, weights), default={})
        mid = msg.get("id")
        importance = weight(msg, weights)
        local = frames[bisect_left(times, start):bisect_left(times, end)]
        visible = pose_ok and bool(local) and all(f.get("face") and f.get("pose") and
                     (f.get("people") or 1) <= 1 for f in local)
        levels_db = series.get("db", [])
        before = band(levels_db, max(a, start - 5), math.floor(start))
        after = band(levels_db, math.ceil(end), min(b, end + 5))
        local_db = mean(band(levels_db, start, end))
        base = mean(before + after)
        delta = local_db - base if mic_ok and local_db is not None and base is not None else None
        pause = sentences[i + 1]["start"] - end if i + 1 < len(sentences) else None
        num = bool(crosscheck.numbers_in(text))
        pitch = series.get("pitch", [])
        local_pitch = st_range(band(pitch, start, end))
        base_pitch = st_range(band(pitch, max(a, start-5), math.floor(start)) + band(pitch, math.ceil(end), min(b, end+5)))
        pitch_delta = local_pitch - base_pitch if local_pitch is not None and base_pitch is not None else None
        # 한 문장의 손 움직임을 보고할 때는 그 문장의 손목 관측도 필요하다.
        gesture = None
        if visible and all(any(motion.wrist_visible(f, side, rubric["motion_rules"]["wrist_visibility"])
                               for side in ("lw", "rw")) for f in local):
            gesture = any(start <= e["t"] < end for e in report.get("events", {}).get("gestures", []))
        gaze = mean(band(series.get("gaze", []), start, end)) if visible else None
        if msg or num:
            # [설계값] 주변 5초보다 3 dB 크거나 0.5~1초 쉬거나 반음 폭이 2 이상 증가하면 강조 단서다.
            cue = {"loud": None if delta is None else delta >= 3, "pause_after": None if pause is None else bool(.5 <= pause <= 1),
                   "pitch": None if pitch_delta is None else pitch_delta >= 2, "gesture": gesture}
            cues = [v for v in cue.values() if v is not None]
            near_fillers = [e for e in report.get("events", {}).get("fillers", [])
                            if start - 2 <= e["t"] <= start]
            if near_fillers:
                card("filler_before_message", "핵심 문장 직전에 군말이 들렸어요.", "군말을 쉬는 시간으로 바꾸고 문장을 시작해 보세요.",
                     {"count": len(near_fillers), "times": [e["t"] for e in near_fillers]}, priority=2)
            left = bisect_left(word_starts, start)
            right = bisect_left(word_starts, end)
            pause_before = max(0., start - words[left - 1]["end"]) if left else None
            count, rate = speech_rate(words[left:right])
            others = [r for lo, hi, r in windows if hi <= start or end <= lo]
            typical = float(np.median(others)) if others else None
            ratio = rate / typical if count >= 20 and rate is not None and typical else None
            request = request_pattern and re.search(request_pattern, text)
            for anchor in matched or [{}]:
                emph.append(dict(message_id=anchor.get("id"), t0=start, t1=end, loud_db_delta=delta, pause_after=pause,
                                 pitch_delta=pitch_delta, gesture=gesture, front_ratio=gaze, fillers_before=len(near_fillers), aligned=any(cues) if cues else None,
                                 # 단서별 관측(관측과 해석 구분): aligned는 단서 하나만 참이어도 참이라 "내용에 맞게 강조했다"로 읽으면 과하다.
                                 # 무엇이 관측됐는지를 단서마다 남기고(True/False/None=잴 수 없음), 문장은 관측만 쓴다
                                 message_text=anchor.get("text"), cues_expected=len(cue),
                                 cues_measurable=len(cues), cues_observed=sum(cues), rate_ratio=ratio,
                                 pause_before=pause_before, labels=message_labels(anchor.get("text"), request, start, win),
                                 selected_plan=None, plan_observation=None,
                                 cues=cue, cue_count=f"{sum(cues)}/{len(cues)}" if cues else None,
                                 observed=observed_text(text, cue, delta, pause, pitch_delta)))
            if delta is not None and delta <= -3:
                card("quiet_message", "핵심 내용에서 주변보다 음량이 작았어요.", "이 문장을 한 단계 크게 말해 보세요.",
                     {"loud_db_delta": delta}, "상", 3)
            if num and re.search(r"(것 같|거 같|듯합)", text):
                card("hedged_number", "수치를 말한 문장에서 추정 표현이 들렸어요.", "수치의 근거와 확정 여부를 함께 말해 보세요.", {"text": text})
        # [설계값] 고개 숙임은 기존 엔진 판정만 쓰고, 아래를 향한 프레임이 절반 이상일 때만 표시한다.
        if visible:
            down = sum(id(f) in down_frames for f in local) / len(local)
            if down >= .5 and delta is not None and delta < 0 and re.search("확실|반드시|약속드립니다", text):
                card("promise", "확신 표현을 말할 때 고개가 내려가고 음량이 줄었어요.", "그 문장을 카메라 쪽을 보고 다시 말해 보세요.",
                     {"down_ratio": down, "loud_db_delta": delta})
            if down >= .5 and len(text.split()) >= 4:
                for slide in report.get("slides") or []:
                    if slide.get("start") is None or not slide["start"] <= start < slide["end"]:
                        continue
                    slide_text = deck.get(slide["n"], "")
                    spoken = phonetic.comparison_key(text)
                    if llm.norm(text) in llm.norm(slide_text) or (spoken and spoken in phonetic.comparison_key(slide_text)):
                        card("reading", "슬라이드 문구와 발화가 겹칠 때 아래를 봤어요.", "그 문장을 화면에서 눈을 떼고 말해 보세요.",
                             {"slide": slide["n"], "down_ratio": down})
                    break
    # 화면을 가리키는 말("이 그래프를 보시면", "여기")을 한 문장마다 그때 슬라이드를 가리켰는지·슬라이드 쪽을 봤는지(motion events.slide).
    # 발표자가 스스로 화면을 가리키는 말을 했으니 가리키기를 기대할 근거가 있다. 대본에 동작 지시가 없는 다른 문장에는 기대를 두지 않는다
    slide_ev = (report.get("events") or {}).get("slide")
    deictic = []
    if slide_ev is not None and pose_ok:
        for s_ in sentences:
            start, end, text = s_["start"], s_["end"], s_["text"]
            if not (a <= start < end <= b + .051) or not DEICTIC.search(text):
                continue
            near = lambda xs: any(x["start"] < end + DEICTIC_PAD and x["end"] > start - DEICTIC_PAD for x in xs)  # noqa: E731
            pointed, looked = near(slide_ev.get("points", [])), near(slide_ev.get("looks", []))
            deictic.append(dict(t0=start, t1=end, text=text, phrase=DEICTIC.search(text).group(0), pointed=pointed, looked=looked))
            if not pointed and not looked:
                mid, importance = None, 1
                card("deictic_no_point", f"‘{DEICTIC.search(text).group(0)}’라고 화면을 가리키는 말을 할 때 가리키기·슬라이드 쪽 보기가 관측되지 않았어요.",
                     "그 말을 할 때 손으로 화면을 짚고 2~3초 안에 청중으로 돌아와 보세요.", {"text": text}, priority=1)
    for finding in report.get("findings", []):
        start, end = max(a, finding["start"]), min(b, finding["end"])
        mid, importance = None, 1
        actions = {"MID_PAUSE": "문장 안에서 멈출 위치를 정하고 다시 말해 보세요.", "FILLER": "군말 대신 잠시 쉬어 보세요."}
        code = finding.get("code")
        if start < end and code in actions:
            card(code, finding.get("text") or "발화 구간을 확인해 보세요.", actions[code], {"code": code}, priority=1)
    chosen = []
    for c in sorted(cards, key=lambda v: (-v["priority"], v["t0"])):
        c.pop("priority")
        if len(chosen) < 3 and not any(x["t0"] < c["t1"] and x["t1"] > c["t0"] for x in chosen):
            chosen.append(c)
    resolved = []
    for old in (previous or {}).get("scene_cards", []):
        mid = old.get("message_id")
        now = next((e for e in emph if mid is not None and e["message_id"] == mid), None)
        if now is None:
            continue
        after = None
        if old["id"] == "quiet_message" and now["loud_db_delta"] is not None:
            fixed = now["loud_db_delta"] > -3
            after = {"loud_db_delta": now["loud_db_delta"]}
        elif old["id"] == "filler_before_message" and "fillers" in report.get("events", {}):
            fixed = now["fillers_before"] == 0
            after = {"count": now["fillers_before"]}
        if after is not None:
            resolved.append(dict(id=old["id"], message_id=mid, resolved=fixed,
                                 before=old["basis"], after=after))
    return dict(**result, emphasis=emph, deictic=deictic, scene_cards=chosen, resolved_cards=resolved,
                points_clock=points_clock(report.get("slides"), (project or {}).get("slide_points") or {}))
