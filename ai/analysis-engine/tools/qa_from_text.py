"""영상 없이 전사 글 + 문서로 질문 재료(report.qa_materials)만 뽑는다 (구현기록 182).

왜: 꼭지 질문 담당(qa-lab)이 연결 시험을 하는데, 팀 시험 자료(#샘플데이터, 디지털새싹)는 RFP·발표 pptx뿐이고 영상이 없다.
    엔진 analyze는 영상(media)이 있어야 돌아서, 전사 글만으로 qa_materials를 만드는 길이 없었다. 시험용 전사(일부러 틀린 버전들)를
    넣어 재료가 틀린 곳을 잡는지 보려면 영상 없이 같은 계산을 돌릴 도구가 필요했다.
방법: pipeline.analyze의 문서 대조 단계만 같은 함수로 다시 부른다 — 숫자 대조(crosscheck.check_numbers), 규정 점검(rules.check_all),
    배점 커버리지(coverage.build, 낱말 겹침), (--llm이면) 메시지 판정(llm.judge_messages), 슬라이드 시간표(pipeline.slide_info, 스크립트로 추정),
    마지막에 QM.build. 목소리·시선·몸짓·점수는 만들지 않는다(영상이 없어서).
전사 시각: .srt면 그대로. .txt(한 줄 = 한 문장)면 음절 수 ÷ CPS(초당 음절)로 시각을 지어 붙인다 → said_at은 추정값(출력 info.timing_estimated=True).
LLM: 기본은 쓰지 않는다(메시지 행 없음). --llm이면 메시지 판정만 LLM(LLM_PROVIDER, 실제 자료면 ollama만 — 외부 전송 금지 규칙).
사용: .venv/bin/python tools/qa_from_text.py --rfp rfp.txt --proposal 제안서.md --slides 발표.pptx --script 스크립트.txt \
        --transcript 전사.txt --messages 메시지.txt [--llm] --out qa.json
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from analysis import audio as A, coverage, crosscheck, llm, pipeline, rules  # noqa: E402
from analysis import messages as M  # noqa: E402
from analysis import qa_materials as QM  # noqa: E402

# 초당 음절 [설계값]: 한국어 발표 말 빠르기 보통 범위(초당 약 5~7음절)의 가운데. 엔진 말 빠르기 지표의 "알맞음" 구간과 같은 눈금
CPS = 6.0
# 줄 사이 쉼(초) [설계값]: A.sentences(gap=0.7)는 0.7초 넘게 쉬어야 문장을 나눈다. 0.7보다 짧으면 줄끼리 한 문장으로 붙으므로
# 한 줄 = 한 문장이 되게 0.8초
GAP_LINE = 0.8


def read_text(path):
    """txt·md는 그대로, pptx·pdf는 엔진 슬라이드 읽기(M.load_slides)로 "[슬라이드 N]" 글자. 없으면 빈 글."""
    if not path:
        return "", ""
    p = Path(path)
    if p.suffix.lower() in (".pptx", ".pdf"):
        sl = M.load_slides(str(p))
        return "\n\n".join(f"[슬라이드 {x['n']}]\n{x['text']}" for x in sl), "\n".join(M.slide_titles(sl))
    return p.read_text(encoding="utf-8"), ""


def txt_to_srt(text):
    """한 줄 = 한 문장 글 → SRT. 줄마다 길이 = 음절 수 / CPS, 줄 사이 GAP_LINE초."""
    out, t, n = [], 0.0, 0
    for line in (l.strip() for l in text.splitlines()):
        if not line or line.startswith("[슬라이드"):
            continue
        d = max(sum(A.syllables(w) for w in line.split()) / CPS, 0.5)
        n += 1
        out.append(f"{n}\n{A._stamp(t)} --> {A._stamp(t + d)}\n{line}\n")
        t += d + GAP_LINE
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for k in ("rfp", "proposal", "slides", "script", "transcript", "messages"):
        ap.add_argument(f"--{k}")
    ap.add_argument("--title", default="시험 발표")
    ap.add_argument("--llm", action="store_true", help="메시지 판정에 LLM 사용(실제 자료면 LLM_PROVIDER=ollama)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    t0 = time.time()

    raw = Path(a.transcript).read_text(encoding="utf-8")
    est = not a.transcript.lower().endswith(".srt")
    words = A.srt_to_words(txt_to_srt(raw) if est else raw)
    # pipeline.analyze와 같은 문장 묶기(391행)
    sents = [{"start": s[0]["start"], "end": s[-1]["end"], "text": " ".join(w["word"] for w in s)} for s in A.sentences(words)]
    dur = words[-1]["end"]

    slides_text, titles = read_text(a.slides)
    msgs = [{"id": f"M{i + 1}", "text": l.strip(), "source": "직접 입력", "why": ""}
            for i, l in enumerate(read_text(a.messages)[0].splitlines()) if l.strip()]
    project = {"id": "text-only", "title": a.title, "bid_type": "모름", "domain": None, "messages": msgs,
               "rfp_text": read_text(a.rfp)[0], "proposal_text": read_text(a.proposal)[0],
               "slides_text": slides_text, "slide_titles": titles, "script_text": read_text(a.script)[0]}
    warn = []

    # 숫자 대조: 우리 문서 = 제안서, 없으면 슬라이드+스크립트 (pipeline 420행과 같은 규칙)
    ours = project["proposal_text"] or "\n".join(x for x in (project["slides_text"], project["script_text"]) if x)
    cross = None
    if ours or project["rfp_text"]:
        cross = crosscheck.check_numbers(sents, ours, project["rfp_text"], words=words)
        if cross is not None and not project["proposal_text"]:
            cross["ours"] = "발표 자료·스크립트"
    messages = None
    if a.llm and msgs:
        messages = llm.judge_messages(sents, msgs, a.title, warn=warn)
    report = {"transcript": sents, "words": words, "crosscheck": cross, "messages": messages, "terms": None,
              "questions": []}
    report["slides"] = pipeline.slide_info({}, dur, messages, [], project, words)
    report["rule_checks"] = rules.check_all(project, sents, dur, terms=None)
    try:  # 배점 커버리지는 낱말 겹침으로만(LLM 없이) — 행마다 LLM을 부르면 40번까지라 느리다
        report["coverage"] = coverage.build(project, sents, words, messages, report["slides"], dur, use_llm=False, warn=warn)
    except Exception as e:
        warn.append(f"배점 커버리지 실패: {e}")
        report["coverage"] = None
    out = QM.build(project, report, msgs_in=msgs)
    info = {"timing_estimated": est, "cps": CPS if est else None, "duration_sec": round(dur, 1),
            "llm_messages": bool(messages), "llm_provider": llm.PROVIDER if messages else None,
            "inputs": {k: getattr(a, k) and Path(getattr(a, k)).name for k in
                       ("rfp", "proposal", "slides", "script", "transcript", "messages")},
            "seconds": round(time.time() - t0, 2), "warnings": warn}
    Path(a.out).write_text(json.dumps({"info": info, "qa_materials_info": out.get("qa_materials_info"),
                                       "qa_materials": out.get("qa_materials"), "transcript": sents},
                                      ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"rows": len(out.get("qa_materials") or []), **info,
                      "by_type": (out.get("qa_materials_info") or {}).get("by_type")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
