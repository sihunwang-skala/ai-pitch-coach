"""Mini suite: 7 tests, 3 samples each. Real recordings stay local (local models only); cloud is used for synthetic data only."""
from __future__ import annotations
import asyncio, json, pathlib, sys, time
import numpy as np, soundfile as sf
ROOT = pathlib.Path(__file__).resolve().parents[2]; D = ROOT / "data/real_qa"; R = ROOT / "results"
REAL = ["r1_a", "r6_a", "m1_a"]; SYN = ["s01_normal", "s08_contradict_rfp", "s11_ramble"]

def real(cid):
    a, _ = sf.read(D / f"{cid}.wav", dtype="float32"); m = json.loads((D / f"{cid}.json").read_text())
    q = json.loads((D / f"{cid.replace('_a','_q')}.json").read_text())
    return a, m.get("ref") or m["text"], q.get("ref") or q["text"], m["dur"]

def save(name, obj): (R / f"mini_{name}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=1)); print(f"[{name}] saved", flush=True)

def t1():
    from .replay import cer
    from ..providers.stt import FasterWhisperSTT
    out = {}
    for model in ("base", "small", "large-v3-turbo"):
        stt = FasterWhisperSTT(model); stt.warm(); rows = []
        for cid in REAL:
            a, ref, _, dur = real(cid); t0 = time.time(); hyp = stt.transcribe(a); el = time.time() - t0
            rows.append({"clip": cid, "cer": round(cer(ref, hyp), 3), "rtf": round(el / (len(a) / 16000), 3), "sec": round(el, 1)})
        out[stt.name] = {"mean_cer": round(sum(r["cer"] for r in rows) / 3, 3), "mean_rtf": round(sum(r["rtf"] for r in rows) / 3, 3), "rows": rows}
        print("T1", stt.name, "CER", out[stt.name]["mean_cer"], "rtf", out[stt.name]["mean_rtf"], flush=True)
    save("t1_stt", out)

def t2():
    from ..providers.vad import SileroVAD
    from ..providers.stt import FasterWhisperSTT
    import re
    stt = FasterWhisperSTT("small"); stt.warm(); out = {"vad_only": {}, "semantic_hybrid": {}}
    FINAL = re.compile(r"([.?!]|다|요|죠|까|네요|니다|거든요|세요|어요|아요)\s*$")
    for ms in (400, 600, 1000, 1500, 2000):
        counts = {}
        for cid in REAL:
            a, *_ = real(cid); a = np.concatenate([a, np.zeros(3 * 16000, np.float32)]); v = SileroVAD(silence_ms=ms, own_model=True); n = 0
            for i in range(0, len(a) - 512, 512): n += v.feed(a[i:i + 512]) == "end"
            counts[cid] = n
        out["vad_only"][ms] = {"endpoints": counts, "mean": round(sum(counts.values()) / 3, 1)}; print("T2 vad", ms, counts, flush=True)
    # semantic hybrid: end at 600 ms only if the text so far looks complete, else wait until 1500 ms
    for cid in REAL:
        a, *_ = real(cid); a = np.concatenate([a, np.zeros(3 * 16000, np.float32)]); ve = SileroVAD(silence_ms=600, own_model=True); vl = SileroVAD(silence_ms=1500, own_model=True)
        buf = []; commits = 0; pend = False
        for i in range(0, len(a) - 512, 512):
            f = a[i:i + 512]; buf.append(f); re_, rl = ve.feed(f), vl.feed(f)
            if re_ == "end": pend = True
            if rl == "end": commits += 1; buf = []; pend = False
            elif re_ == "end":
                txt = stt.transcribe(np.concatenate(buf)[-int(30 * 16000):])
                if FINAL.search(txt): commits += 1; buf = []; pend = False
        out["semantic_hybrid"][cid] = commits
    out["semantic_hybrid"]["mean"] = round(sum(v for k, v in out["semantic_hybrid"].items()) / 3, 1); print("T2 semantic", out["semantic_hybrid"], flush=True)
    save("t2_endpoint", out)

JSYS = """평가위원의 꼬리질문을 채점한다. JSON만: {"relevance":1-5,"grounded":1-5,"depth":1-5,"natural":1-5,"note":"한 줄"}.
relevance=직전 답변 내용과 이어지는가, grounded=답변/요구사항의 구체적 내용에 근거하는가, depth=더 깊이 파고드는가, natural=자연스러운 한국어 구어체 질문 한 개인가."""

async def t3():
    """Follow-up quality on REAL pairs, local LLM only (generator and judge)."""
    from ..core.engine import QAEngine
    from ..core.llm import make_llm
    from ..contracts import Question
    from ..data.rfp import REQS
    llm = make_llm("ollama:qwen2.5:7b"); await llm.warm(); rows = []
    for cid in REAL:
        _, ans, q, _ = real(cid); e = QAEngine(llm, REQS, strategy="hybrid", interjection="rule"); cq = Question(q[:400], status="asked"); e.queue.items.append(cq); e._asked(cq)
        a = await e.analyze_answer(ans[:1500]); fu = ""
        async for act, tok in e.plan_and_stream(ans[:1500], a): fu += tok
        fu = fu.strip(); human = None
        hq = D / f"{cid.replace('_a','_q2')}.json"
        if hq.exists(): human = json.loads(hq.read_text()).get("ref") or json.loads(hq.read_text())["text"]
        async def judge(text): return await llm.json(JSYS, f"[질문]\n{q[:400]}\n[답변]\n{ans[:1200]}\n[꼬리질문]\n{text}", 150)
        rows.append({"clip": cid, "ai_followup": fu, "ai_scores": await judge(fu), "human_followup": human, "human_scores": await judge(human) if human else None})
        print("T3", cid, rows[-1]["ai_scores"], flush=True)
    save("t3_followup_REAL_local", rows)   # contains real text -> git-ignored by name pattern below

async def t4():
    from .run_real import run
    for tag, opts in (("baseline_small", dict(llm="ollama:qwen2.5:7b", stt="small", strategy="two_track", interjection="rule")),
                      ("spec1500_small", dict(llm="ollama:qwen2.5:7b", stt="small", strategy="two_track", interjection="rule", confirm_ms=1500)),
                      ("spec1500_turbo", dict(llm="ollama:qwen2.5:7b", stt="large-v3-turbo", strategy="two_track", interjection="rule", confirm_ms=1500))):
        print("T4 running", tag, flush=True); await run(REAL, opts, str(R / f"real_qa_mini_t4_{tag}.json"))

REC: dict = {}
def meta(**kw): REC.update(kw)

# ---------------- T5 interjection policies (synthetic, labelled) ----------------
async def t5():
    from .run import amain
    rows = {}
    for pol in ("rule", "llm", "hybrid"):
        t0 = time.time(); doc = await amain("B", dict(llm="ollama:qwen2.5:7b", stt="small", strategy="two_track", interjection=pol), SYN, None, realtime=True)
        rows[pol] = {"wall_sec": round(time.time() - t0, 1), "per_scenario": [{"id": r["id"], "expected": r["expect"]["interject"], "interjected": r["interjected"],
                     "kind": (r["interjections"][0]["kind"] if r["interjections"] else None), "t_after_speech_start_s": (round(r["interjections"][0]["t_after_speech_start"], 1) if r["interjections"] else None),
                     "interjection_audio_after_start_s": r.get("interjection_audio_after_speech_start_s")} for r in doc["results"]], "summary": doc["summary"]["interjection"]}
        print("T5", pol, rows[pol]["summary"], flush=True)
    save("t5_interjection", rows)

# ---------------- T6 cases A / B / C on the same synthetic audio ----------------
async def t6():
    from .run import amain
    from .run_livekit import amain as amain_lk
    SC = ["s01_normal", "s05_terms", "s06_numbers"]; out = {}
    base = dict(llm="ollama:qwen2.5:7b", stt="small", strategy="two_track", interjection="off")
    t0 = time.time(); b = await amain("B", base, SC, None, realtime=True); out["B"] = {"wall_sec": round(time.time() - t0, 1), "e2e": b["summary"]["e2e"], "rows": [(r["id"], r.get("e2e_s"), r.get("action"), r.get("question")) for r in b["results"]]}
    t0 = time.time(); a = await amain_lk(base, SC, None); out["A"] = {"wall_sec": round(time.time() - t0, 1), "e2e": a["summary"]["e2e"], "rows": [(r["id"], r.get("e2e_s"), r.get("action"), r.get("question")) for r in a["results"]]}
    from ..cases import case_c
    t0 = time.time(); out["C"] = await case_c.bench(SC); out["C"]["wall_sec"] = round(time.time() - t0, 1)
    for k in out: print("T6", k, out[k].get("e2e") or out[k].get("status"), flush=True)
    save("t6_cases", out)

# ---------------- T7 LLM comparison (synthetic only; cloud allowed) ----------------
async def t7():
    from ..core.engine import QAEngine
    from ..core.llm import make_llm
    from ..contracts import Question
    from ..data.rfp import REQS
    from . import dataset
    scn = {s["id"]: s for s in dataset.load()}; rows = []
    for spec in ("ollama:llama3.2:3b", "ollama:qwen3.5:4b", "ollama:qwen2.5:7b", "openai:gpt-4o-mini"):
        llm = make_llm(spec)
        if hasattr(llm, "warm"): await llm.warm()
        for sid in SYN:
            s = scn[sid]; e = QAEngine(llm, REQS, strategy="two_track", interjection="rule"); cq = Question(s["q"], status="asked"); e.queue.items.append(cq); e._asked(cq)
            a = e.fast_assess(s["text"]); t0 = time.time(); first = None; q = ""
            async for act, tok in e.plan_and_stream(s["text"], a):
                if first is None: first = time.time() - t0
                q += tok
            rows.append({"llm": spec, "scenario": sid, "action": act.value, "first_token_s": round(first or 0, 2), "total_s": round(time.time() - t0, 2), "question": q.strip()})
        print("T7 generated", spec, flush=True)
    judge = make_llm("openai:gpt-4o-mini")
    for r in rows:
        s = scn[r["scenario"]]; r["scores"] = await judge.json(JSYS, f"[질문]\n{s['q']}\n[답변]\n{s['text']}\n[꼬리질문]\n{r['question']}", 150)
    agg = {}
    for r in rows:
        a = agg.setdefault(r["llm"], {"ft": [], "sc": []}); a["ft"].append(r["first_token_s"]); sc = r["scores"]; a["sc"].append(sum(sc.get(k, 0) for k in ("relevance", "grounded", "depth", "natural")) / 4)
    summary = {k: {"mean_first_token_s": round(sum(v["ft"]) / 3, 2), "mean_quality_1to5": round(sum(v["sc"]) / 3, 2)} for k, v in agg.items()}
    print("T7", summary, flush=True); save("t7_llm", {"summary": summary, "rows": rows})

def timed(name, fn, *args):
    """Wall-clock seconds for a whole test (model load + all 3 samples), appended to results/mini_timing.json."""
    t0 = time.time(); r = fn(*args)
    if asyncio.iscoroutine(r): asyncio.run(r)
    f = R / "mini_timing.json"; d = json.loads(f.read_text()) if f.exists() else {}
    d[name] = {"wall_sec": round(time.time() - t0, 1), "when": time.strftime("%H:%M:%S")}; f.write_text(json.dumps(d, indent=1)); print(f"[{name}] took {d[name]['wall_sec']} s", flush=True)

if __name__ == "__main__":
    which = sys.argv[1]
    table = {"t1": t1, "t2": t2, "t3": t3, "t4": t4, "t5": t5, "t6": t6, "t7": t7}
    timed(which, table[which])
