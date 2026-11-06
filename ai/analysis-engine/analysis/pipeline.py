"""음성 + 모션 + 전사문을 같은 시간축으로 합쳐 리포트 하나를 만든다.

v0.5에서 더한 것 (docs/검토_1104_반영사항.md)
- 발표 건(project): 꼭 전달할 메시지, 제한 시간, RFP·제안서, 공식 용어, 평가위원 구성을 리허설에 함께 넘긴다
- 메시지 전달 확인(N2, M1), 다시 하기 구간(M5), 시간·슬라이드(E3, E5), 숫자·용어 점검(N4, E4),
  지난 회차 전문가 의견 반영(R1), 다음 리허설 목표(E2), 질문 재료 바꾸기(M2)

사용(예시 데이터): .venv/bin/python -m analysis.pipeline samples/sample_first "회의록 자동화 제안"
"""
import copy
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from . import audio as A
from . import crosscheck, goals, llm, motion, qa, restarts, scoring
from . import script as S

ROOT = Path(__file__).resolve().parent.parent
RUBRIC_PATH = ROOT / "rubric.json"


def load_rubric():
    return json.loads(RUBRIC_PATH.read_text())


def face_summary(frames):
    """얼굴 계수 6개의 평균. 얼굴이 안 보인 프레임은 0이 아니라 빈 값으로 뺀다 (Cue와 같은 방식)."""
    fc = [f["fc"] for f in frames if f.get("face") and f.get("fc")]
    if not fc:
        return None
    return {"observed_ratio": round(sum(bool(f.get("face")) for f in frames) / len(frames), 2),
            "mean": {k: round(sum(x[k] for x in fc) / len(fc), 3) for k in fc[0]}}


def project_messages(project):
    return [m for m in (project or {}).get("messages", []) if m.get("text", "").strip()]


def rubric_for(context, project):
    """상황 체크를 더하고, 꼭 전달할 메시지가 있으면 S1(LLM이 핵심을 짐작)을 뺀다 (검토 M1)."""
    rubric = scoring.apply_context(load_rubric(), context)
    if project_messages(project) and "structure" in rubric["items"]:
        rubric = copy.deepcopy(rubric)
        st = rubric["items"]["structure"]
        st["checks"] = [c for c in st["checks"] if c["id"] != "S1"]
        st["note_messages"] = "꼭 전달할 메시지가 있어 S1(핵심 메시지를 말로 밝힘)은 메시지별 전달 확인으로 대신함"
    return rubric


def time_info(project, duration, messages):
    limit = (project or {}).get("time_limit_min")
    if not limit:
        return None
    limit_sec = float(limit) * 60
    at = [{"id": c["id"], "t": c["t"]} for c in (messages or {}).get("checks", []) if c["pass"] and c["t"] is not None]
    return {"limit_sec": limit_sec, "used_ratio": round(duration / limit_sec, 2),
            "over_sec": round(max(0.0, duration - limit_sec), 1), "left_sec": round(max(0.0, limit_sec - duration), 1),
            "messages_at": at}


def slide_info(timeline, duration, messages, findings, project, words=None):
    marks = sorted(timeline.get("slides") or [], key=lambda s: s["t"])
    est = None
    if not marks and words:
        # 업로드 영상: 넘긴 시각 기록이 없으니 스크립트 [슬라이드 N]으로 추정한다
        est = S.slide_marks(timeline.get("script") or (project or {}).get("script_text", ""), words)
        if est:
            marks = [{"n": e["n"], "t": e["t"]} for e in est if e["t"] is not None]
    if not marks:
        return None
    titles = [t.strip() for t in ((project or {}).get("slide_titles") or "").splitlines() if t.strip()]
    if marks[0]["t"] > 0.5:
        if marks[0].get("n", 1) == 1:
            marks = [{**marks[0], "t": 0.0}] + marks[1:]  # 1번 슬라이드는 처음부터 (인사말이 대본과 다를 수 있음)
        else:
            marks = [{"n": 1, "t": 0.0}] + marks
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1]["t"] if i + 1 < len(marks) else duration
        n = m.get("n", i + 1)
        out.append({"n": n, "title": titles[n - 1] if 0 < n <= len(titles) else "", "start": round(m["t"], 1),
                    "end": round(end, 1), "dur": round(end - m["t"], 1),
                    "messages": [c["id"] for c in (messages or {}).get("checks", [])
                                 if c["pass"] and c["t"] is not None and m["t"] <= c["t"] < end],
                    "improve": sum(1 for f in findings if f["type"] == "improve" and m["t"] <= f["start"] < end)})
    if est:
        info = {e["n"]: e for e in est}
        for o in out:
            o["lines"], o["spoken"], o["estimated"] = info[o["n"]]["lines"], info[o["n"]]["spoken"], True
        # 대사를 하나도 말하지 않은 슬라이드 = 빠뜨린 슬라이드 의심
        for e in est:
            if e["skipped"]:
                out.append({"n": e["n"], "title": titles[e["n"] - 1] if 0 < e["n"] <= len(titles) else "", "start": None,
                            "end": None, "dur": 0, "messages": [], "improve": 0, "lines": e["lines"], "spoken": 0,
                            "estimated": True, "skipped": True})
        out.sort(key=lambda o: o["n"])
    return out


def expert_notes(prev):
    """지난 회차 전문가(팀원) 채점: AI와 1점 이상 다른 항목(kind=item)과 시점 메모(kind=note) (검토 R1)."""
    if not prev or not prev.get("ratings"):
        return []
    rep, out = prev["report"], []
    for r in prev["ratings"]:
        for k, h in r.get("scores", {}).items():
            it = rep["items"].get(k)
            if not it or it.get("score") is None:
                continue
            if abs(it["score"] - h) >= 1:
                why = r.get("reasons", {}).get(k, "")
                out.append({"kind": "item", "item": k, "text": f"{it['label']}: 전문가 {h}점, AI {it['score']}점" + (f" — {why}" if why else "")})
        for n in r.get("notes", []):
            label = rep["items"].get(n.get("item"), {}).get("label", n.get("item"))
            out.append({"kind": "note", "item": n.get("item"), "t": float(n.get("t", 0)),
                        "text": f"{n.get('t', 0):.0f}초 {label} {'잘함' if n.get('tag') == 'good' else '고칠 점'}: {n.get('text', '')}"})
    return out[:10]


def item_followup(note, prev_report, items):
    """항목 점수 의견은 LLM이 아니라 측정값 비교로 본다. 전문가는 'AI 점수가 후하다'고 했으니 AI 점수는 근거가 될 수 없다.
    같은 음성을 다시 넣었더니 LLM이 'AI 점수가 만점이라 나아짐'이라고 답한 일이 있었다 (구현기록 20)."""
    before = {p["metric"]: p for p in prev_report["items"].get(note["item"], {}).get("parts", [])}
    changed = []
    for p in items.get(note["item"], {}).get("parts", []):
        b = before.get(p["metric"])
        if not b or b["value"] is None or p["value"] is None:
            continue
        base = max(abs(b["value"]), 1e-6)
        if abs(p["value"] - b["value"]) / base > 0.05:
            changed.append(f"{p['label']} {b['value_text']} → {p['value_text']}")
    if changed:
        return {"note": note["text"], "status": "바뀜", "reason": "측정값이 바뀜: " + ", ".join(changed) + ". 나아졌는지는 다시 채점해서 확인하세요"}
    return {"note": note["text"], "status": "그대로", "reason": "이 항목의 측정값이 지난번과 거의 같음 (5% 이내)"}


def note_followup(note, prev_report, sents):
    """시점 메모 의견: 지난 회차의 그 시점 앞뒤 문장을 이번 회차의 같은 대사와 맞대 본다 (LLM 안 씀).
    LLM은 지난 회차에 그 시점에서 무슨 말을 했는지 몰라서, 같은 음성을 넣어도 '나아짐'이라고 답했다 (구현기록 20)."""
    from .script import _similarity
    before = [x for x in prev_report.get("transcript", []) if note["t"] - 8 <= x["start"] <= note["t"] + 8]
    if not before:
        return {"note": note["text"], "status": "확인 불가", "reason": "지난 회차에서 그 시점의 문장을 찾지 못함"}
    pairs = []
    for b in before:
        best = max(sents, key=lambda x: _similarity(b["text"], x["text"]), default=None)
        if best:
            pairs.append((b, best, _similarity(b["text"], best["text"])))
    sim = sum(p[2] for p in pairs) / len(pairs)
    if sim >= 0.9:
        return {"note": note["text"], "status": "그대로", "t": pairs[0][1]["start"],
                "reason": f"그 부분을 지난번과 거의 같게 말함 (문장 유사도 {sim:.0%}, 이번 {pairs[0][1]['start']:.0f}초)"}
    b, x, _ = pairs[0]
    return {"note": note["text"], "status": "바뀜", "t": x["start"],
            "reason": f"지난번 \"{b['text'][:40]}\" → 이번({x['start']:.0f}초) \"{x['text'][:40]}\". 나아졌는지는 다시 채점해서 확인하세요"}


def coach_materials(strategy, messages, cross):
    m = [f"위험한 곳: {r['text']} ({r.get('why', '')})" for r in (strategy or {}).get("risks", [])][:5]
    m += [f"이번 발표에서 빠뜨린 메시지 {c['id']}: {c['text']}" for c in (messages or {}).get("checks", []) if not c["pass"]]
    m += [f"발표에서 '{x['said']}'라고 말했지만 RFP에는 \"{x['doc']}\"" for x in (cross or {}).get("mismatches", [])
          if x["source"] == "RFP"][:3]
    return m


def apply_restarts(metrics_raw, events, findings_raw, rs, duration, exclude):
    if exclude and rs:
        return restarts.exclude(metrics_raw, events, findings_raw, rs, duration)
    return dict(metrics_raw), list(findings_raw), {"fillers": 0, "hesitations": 0, "seconds": 0}


def analyze(media: Path, timeline: dict, title: str, live_alerts=None, use_llm=True, log=print, words=None,
            project=None, prev=None, reuse_words=False):
    """words를 주면(사람이 고친 SRT) 전사를 건너뛴다. timeline["context"]는 발표자가 고른 상황 목록.
    project: 발표 건 (server가 timeline["project_id"]로 읽어 넘김). prev: {"report": 지난 회차, "ratings": [채점]}."""
    context = [c for c in scoring.CONTEXTS if c in (timeline.get("context") or [])]
    rubric = rubric_for(context, project)
    if not (timeline.get("script") or "").strip() and (project or {}).get("script_text"):
        timeline = {**timeline, "script": project["script_text"]}  # 발표 건의 스크립트를 쓴다 (결정기록 13)
    timing = {}
    t0 = time.time()
    log("음성 읽는 중")
    wav = A.load_audio(media)
    # words: 사람이 고친 SRT(srt=True), 또는 이전 분석의 전사를 그대로 다시 쓰기(reuse_words, 발표 건만 바꿔 재채점)
    srt = words is not None and not reuse_words
    if words is None:
        log(f"전사 중 (Whisper {A.STT_MODEL})")
        words = A.transcribe(wav)
    timing["stt"] = round(time.time() - t0, 1)

    log("음성 특징 계산 중")
    am, aser, aev, dur = A.analyze_audio(wav, words, rubric)
    log("모션 지표 계산 중")
    mm, mser, mev, warnings = motion.analyze_motion(timeline.get("frames", []), rubric, dur)
    frames = timeline.get("frames", [])
    log("대본 태그 판정 중")
    script, gesture_events, sm = S.analyze_script(timeline.get("script", ""), words, frames, dur)
    metrics_raw = {**am, **mm, **sm}
    if srt:
        warnings.append("전사문: 사람이 고친 SRT 자막을 사용 (단어 시각은 자막 줄을 나눈 근사값, 발음 명료도는 측정 안 함)")
    if timeline.get("script") and frames and not any("g" in f for f in frames):
        warnings.append("이 영상은 제스처 종류 감지 이전 버전으로 녹화되어 대본 태그를 판정할 수 없음")
    if timeline.get("fast_file"):
        warnings.append("영상 파일 빠른 분석: 재생하지 않고 0.1초 간격으로 장면을 감지함 (실시간 알림 없음)")
    speech_sec = A.speaking_time(words)[0] if words else 0
    if speech_sec < 0.3 * dur:
        warnings.append(f"말소리가 {speech_sec:.0f}초뿐이라 음성 지표 신뢰도가 낮음 (마이크 확인)")

    sents = [{"start": s[0]["start"], "end": s[-1]["end"], "text": " ".join(w["word"] for w in s)}
             for s in A.sentences(words)]
    rs = restarts.detect(sents)
    exclude = timeline.get("exclude_restarts", True)

    msgs_in = project_messages(project)
    messages = None
    if use_llm and msgs_in:
        log(f"꼭 전달할 메시지 확인 중 ({llm.LLM_MODEL}, {llm.VOTES}회 다수결)")
        try:
            messages = llm.judge_messages(sents, msgs_in, title, warn=warnings)
        except Exception as e:
            warnings.append(f"메시지 전달 확인 실패: {e}")
    structure = judge_structure(sents, rubric, dur, title, warnings, log) if use_llm else None
    if structure:
        metrics_raw["structure_rate"] = structure["rate"]

    findings_raw = scoring.find_segments(aev, mev, dur, rubric)
    metrics, findings, removed = apply_restarts(metrics_raw, aev, findings_raw, rs, dur, exclude)
    items = scoring.score_items(metrics, rubric)
    attach_structure(items, structure)

    cross = None
    # 우리 문서 = 제안서, 없으면 발표 자료 + 스크립트 (말한 숫자가 우리 문서와 다르면 실수)
    ours = (project or {}).get("proposal_text") or "\n".join(
        x for x in ((project or {}).get("slides_text", ""), (project or {}).get("script_text", "")) if x)
    if project and (ours or project.get("rfp_text")):
        cross = crosscheck.check_numbers(sents, ours, project.get("rfp_text", ""))
        if cross is not None and not project.get("proposal_text"):
            cross["ours"] = "발표 자료·스크립트"
    terms = None
    term_list = list(dict.fromkeys(((project or {}).get("strategy") or {}).get("terms", [])
                                   + [t for t in ((project or {}).get("terms") or "").split(",") if t.strip()]))
    if use_llm and term_list:
        log("용어 점검 중")
        try:
            terms = crosscheck.check_terms(sents, term_list, warn=warnings)
        except Exception as e:
            warnings.append(f"용어 점검 실패: {e}")

    experts = expert_notes(prev)
    coach = {"summary": "", "questions": [], "number_check": [], "expert_followup": [], "model": None}
    if use_llm:
        log(f"LLM 코칭 작성 중 ({llm.LLM_MODEL})")
        t1 = time.time()
        # 전문가 의견은 코칭 문장의 참고로만 넘긴다. "나아졌나" 판정은 코드가 한다 (item_followup, note_followup)
        extra = {"materials": coach_materials((project or {}).get("strategy"), messages, cross),
                 "expert_items": [e["text"] for e in experts]}
        if project:
            extra["personas"] = [p["name"] for p in qa.panel(project.get("bid_type", "모름"), project.get("domain"))[0]]
        try:
            coach = llm.coach(items, findings, sents, title, extra=extra, warn=warnings)
        except Exception as e:  # LLM이 꺼져 있어도 규칙 점수 리포트는 나온다
            warnings.append(f"LLM 단계 실패, 규칙 점수만 표시: {e}")
        timing["llm"] = round(time.time() - t1, 1)

    report = {
        "title": title, "created": datetime.now().isoformat(timespec="seconds"),
        "duration": round(dur, 1), "rubric_version": rubric["version"], "context": context,
        "project_id": (project or {}).get("id"),
        "models": {"stt": "사람이 고친 SRT 자막" if srt else f"faster-whisper {A.STT_MODEL}",
                   "vision": timeline.get("vision", "MediaPipe Face/Pose Landmarker"),
                   "llm": coach["model"] or (llm.LLM_MODEL if (messages or structure) else None),
                   "llm_provider": llm.PROVIDER, "llm_votes": llm.VOTES},
        "total": scoring.total(items, rubric),
        "items": items, "metrics": metric_view(metrics, rubric), "metrics_raw": metrics_raw,
        "findings": findings, "findings_raw": findings_raw,
        "summary": coach["summary"], "questions": coach["questions"],
        "number_check": coach["number_check"],
        "expert_followup": [item_followup(e, prev["report"], items) if e["kind"] == "item"
                            else note_followup(e, prev["report"], sents) for e in experts],
        "expert_notes": [e["text"] for e in experts], "warnings": warnings,
        "series": {**aser, **mser}, "events": {**aev, **mev, "gesture_types": gesture_events},
        "script": script, "face": face_summary(frames),
        "transcript": sents, "words": words,
        "restarts": {"list": rs, "excluded": bool(exclude), "removed": removed},
        "messages": messages, "crosscheck": cross, "terms": terms,
        "time": time_info(project, dur, messages),
        "slides": slide_info(timeline, dur, messages, findings, project, words),
        "live_alerts": live_alerts or timeline.get("alerts", []),
        "timing": {**timing, "total": round(time.time() - t0, 1)},
    }
    report["goals"] = goals.make(report)
    report["goal_results"] = goals.evaluate((prev or {}).get("report", {}).get("goals"), report) if prev else []
    report["prev_id"] = (prev or {}).get("report", {}).get("id")
    return report


def metric_view(metrics, rubric):
    return {k: {"value": v, "label": rubric["metrics"][k]["label"], "text": scoring.fmt(rubric, k, v)}
            for k, v in metrics.items()}


def judge_structure(sents, rubric, dur, title, warnings, log=print, cached=None):
    """구성·메시지 체크. 실패하면 None이고 그 항목은 측정 불가로 남는다.
    cached: 이미 판단한 LLM 체크 {id: 결과}. 상황을 바꿔 다시 채점할 때 새로 생긴 체크만 LLM에 묻는다."""
    item = rubric["items"].get("structure")
    if not item:
        return None
    if len(sents) < 3:
        warnings.append("구성·메시지: 문장이 3개 미만이라 판단하지 않음")
        return None
    cached = cached or {}
    checks = item["checks"]
    rule = {c["id"]: llm._marker_check(c, sents) for c in checks if c.get("method") == "rule"}
    ask = [c for c in checks if c.get("method") != "rule" and c["id"] not in cached]
    got = {}
    if ask:
        log(f"구성·메시지 확인 중 ({llm.LLM_MODEL}, {llm.VOTES}회 다수결)")
        try:
            got = {c["id"]: c for c in llm.judge_structure(sents, ask, dur, title, warn=warnings)["checks"]}
        except Exception as e:
            warnings.append(f"구성·메시지 확인 실패, 측정 불가로 둠: {e}")
            return None
    res = [rule.get(c["id"]) or got.get(c["id"]) or cached[c["id"]] for c in checks]
    return {"checks": res, "rate": sum(x["pass"] for x in res) / len(res)}


def attach_structure(items, structure):
    """체크 결과를 항목 근거에 붙인다 (리포트·LLM 코칭이 함께 본다)."""
    it = items.get("structure")
    if not it or not structure:
        return
    it["checks"] = structure["checks"]
    for c in structure["checks"]:
        mark = "통과" if c["pass"] else ("인정 안 함: " + c["rejected"] if c["rejected"] else "미통과")
        it["evidence"].append(f"{c['id']} {c['label']}: {mark}" + (f" — \"{c['quote']}\"" if c["pass"] else ""))


def rescore(report: dict, timeline: dict, log=print, project=None):
    """대본·상황·다시 하기 구간 처리만 바꿔 다시 채점한다. 전사·코칭 LLM은 다시 하지 않고 LLM 조정값은 그대로 둔다.
    구성 체크는 새로 생긴 LLM 체크만 묻는다 (없으면 몇 초, 있으면 20초 안팎)."""
    context = [c for c in scoring.CONTEXTS if c in (timeline.get("context") or [])]
    rubric = rubric_for(context, project)
    script, events, sm = S.analyze_script(timeline.get("script", ""), report["words"], timeline.get("frames", []), report["duration"])
    raw = dict(report.get("metrics_raw") or {k: v["value"] for k, v in report["metrics"].items()})
    raw.update(sm)
    warnings = [w for w in report.get("warnings", []) if not w.startswith("구성·메시지")]
    old_checks = {c["id"]: c for c in report["items"].get("structure", {}).get("checks", []) if c.get("method") == "llm"}
    structure = None
    if old_checks or report["models"].get("llm"):  # 처음에 LLM 없이 분석한 리포트는 그대로 측정 불가
        structure = judge_structure(report["transcript"], rubric, report["duration"], report["title"], warnings, log, old_checks)
    raw.pop("structure_rate", None)
    if structure:
        raw["structure_rate"] = structure["rate"]
    rs = (report.get("restarts") or {}).get("list", restarts.detect(report["transcript"]))
    exclude = timeline.get("exclude_restarts", True)
    findings_raw = report.get("findings_raw", report["findings"])
    metrics, findings, removed = apply_restarts(raw, report["events"], findings_raw, rs, report["duration"], exclude)
    items = scoring.score_items(metrics, rubric)
    attach_structure(items, structure)
    same_context = context == report.get("context", [])
    for k, it in items.items():
        old = report["items"].get(k, {})
        for f in ("llm_adjust", "adjust_reason", "comment", "tip", "comment_unverified", "tip_unverified"):
            if f in old and not (k == "structure" and f in ("comment", "tip") and not same_context):
                it[f] = old[f]  # 구성 코멘트는 상황이 바뀌면 판정과 어긋나므로 버린다
        if it["rule_score"] is not None:
            it["score"] = max(1.0, min(5.0, round(it["rule_score"] + it.get("llm_adjust", 0), 1)))
    report.update(items=items, script=script, total=scoring.total(items, rubric), context=context,
                  rubric_version=rubric["version"], warnings=warnings, metrics_raw=raw,
                  metrics=metric_view(metrics, rubric), findings=findings, findings_raw=findings_raw,
                  restarts={"list": rs, "excluded": bool(exclude), "removed": removed})
    report["events"]["gesture_types"] = events
    report["goals"] = goals.make(report)
    return report


if __name__ == "__main__":
    d = ROOT / sys.argv[1]
    title = sys.argv[2] if len(sys.argv) > 2 else d.name
    tl = json.loads((d / "timeline.json").read_text())
    rep = analyze(d / "audio.wav", tl, title, use_llm="--no-llm" not in sys.argv)
    (d / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(f"총점 {rep['total']}  " + "  ".join(f"{v['label']} {v['score']}" for v in rep["items"].values()))
    for k, v in rep["metrics"].items():
        print(f"  {v['label']}: {v['text']}")
    for f in rep["findings"]:
        print(f"  {f['start']:5.0f}~{f['end']:3.0f}s {f['type']:7s} {f['text']}")
    print("경고:", rep["warnings"], "숫자 확인:", rep["number_check"], "시간:", rep["timing"])
