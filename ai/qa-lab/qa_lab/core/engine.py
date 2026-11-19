"""QAEngine: Phase A (presentation ingest, candidate queue) + Phase B (adaptive Q&A). Transport-agnostic."""
from __future__ import annotations
import asyncio, re, time
from ..contracts import Action, Assessment, Question, Requirement
from .answer_analyzer import AnswerAnalyzer
from .coverage import Coverage
from .interjection import make_policy, Decision
from .llm import LLM
from .planner import decide_action, gen_prompt, interject_prompt, GEN_SYS, is_repeat, is_repeat_request
from .interjection import numeric_conflict, numbers, _unit, _num, _kw
from .question_queue import QuestionQueue

SEG_SYS = """RFP 평가 보조기. 발표 구간을 보고 JSON만: {"covered":[{"req":"id","score":0~1,"quote":"발표 인용"}],"questions":[{"text":"평가위원이 할 꼬리질문(한국어 1문장)","req":"id","priority":0~1,"evidence":"근거"}]}
발표가 요구사항을 충분히 설명했으면 covered에 넣고 질문은 만들지 않는다. 수치 근거가 없거나 RFP와 다르거나 빠진 부분만 질문한다. 질문은 최대 2개."""

KW_NO = re.compile(r"(잘 ?모르|모르겠|모릅니다|모르는|기억이 ?(안|잘)|패스|다음 ?질문|넘어가|죄송)")
JUDGE_SYS = """당신은 면접 채점관이다. [참고 지문]을 정답 기준으로 [질문]에 대한 [답변]을 판정한다.
JSON만: {"verdict":"맞음|부분 맞음|틀림","why":"한국어 한 문장(틀리거나 빠진 부분이 있으면 맞는 내용이 무엇인지)"}
규칙: 지문과 같은 뜻이면 맞음, 일부만 맞거나 빠진 게 있으면 부분 맞음, 지문과 다르거나 엉뚱하면 틀림. 한국어로만 쓴다."""

class QAEngine:
    def __init__(self, fast: LLM, reqs: list[Requirement], deep: LLM | None = None, strategy="hybrid", interjection="hybrid", rfp_title="제안요청서"):
        self.fast = fast; self.deep = deep or fast; self.reqs = reqs; self.strategy = strategy
        self.queue = QuestionQueue(); self.cov = Coverage(reqs); self.analyzer = AnswerAnalyzer(fast, reqs)
        self.policy = make_policy(interjection, fast, reqs); self.interjection_name = interjection
        self.transcript: list[dict] = []; self.turns: list[dict] = []; self.answers: list[str] = []
        self.cur: Question | None = None; self.followups = 0; self.asked_texts: list[str] = []
        self.heard_chars = 0; self.spoken_full = ""; self.t0 = time.monotonic(); self.rfp_title = rfp_title

    # ---------- Phase A ----------
    async def ingest_segment(self, text: str, ts: float | None = None) -> dict:
        ts = ts if ts is not None else time.monotonic() - self.t0
        self.transcript.append({"ts": ts, "text": text})
        reqs = "\n".join(f"{r.id}: {r.text}" for r in self.reqs)
        gaps = ", ".join(self.cov.gaps())
        d = await self.deep.json(SEG_SYS, f"[요구사항]\n{reqs}\n[아직 미충족]\n{gaps}\n[발표 구간]\n{text}", 400)
        added, resolved = [], []
        for c in d.get("covered", []) or []:
            rid = str(c.get("req", "")); 
            try: sc = float(c.get("score", 0))
            except Exception: sc = 0
            self.cov.update(rid, sc, str(c.get("quote", ""))[:120], ts)
            if sc >= 0.7 and self.queue.resolve_req(rid): resolved.append(rid)
        if self.strategy != "direct":
            for q in d.get("questions", []) or []:
                t = str(q.get("text", "")).strip()
                if len(t) < 6: continue
                try: pr = float(q.get("priority", 0.5))
                except Exception: pr = 0.5
                rid = q.get("req") if q.get("req") in self.cov.reqs else None
                if rid and self.cov.score[rid] >= 0.7: continue
                got = self.queue.add(Question(t, Action.DEEPEN, rid, pr, "presentation", str(q.get("evidence", ""))))
                if got: added.append(got.id)
        return {"added": added, "resolved": resolved, "pending": len(self.queue.pending())}

    # ---------- Phase B ----------
    # ---------- background question preparation (runs while the person is answering) ----------
    def setup_prefetch(self, chunks: list[str]):
        self._chunks = list(chunks); self.prefetch_task = None
    def start_prefetch(self):
        t = getattr(self, "prefetch_task", None)
        if (t and not t.done()) or not getattr(self, "keep_going", False): return
        self.prefetch_task = asyncio.create_task(self._prefetch())
    def stop_prefetch(self):
        for name in ("prefetch_task", "answer_task"):
            t = getattr(self, name, None)
            if t and not t.done(): t.cancel()
    # model answer for the question that was just asked: written in the background while the person answers, shown when we move on.
    def start_answer(self, q):
        if q is None or not getattr(self, "keep_going", False): return
        t = getattr(self, "answer_task", None)
        if t and not t.done(): t.cancel()
        self.answer_task = asyncio.create_task(self._write_answer(q))
    async def _write_answer(self, q):
        try:
            ref = self.refs_for(q.text, 3)
            buf = ""
            async for tok in self.fast.stream("당신은 면접 정답 해설자다. [참고 지문]만 근거로 [질문]에 대한 모범 답안을 한국어 존댓말 두 문장, 120자 이내로 쓴다. 지문에 없는 내용은 쓰지 않는다. 답안 문장만 출력한다.", f"[참고 지문]\n{ref}\n[질문]\n{q.text}\n모범 답안:", 110): buf += tok
            ans = buf.strip()
            if len(ans) >= 10: self.__dict__.setdefault("model_answers", {})[q.id] = ans
        except asyncio.CancelledError: raise
        except Exception: pass
    def get_answer(self, q) -> dict:
        """Model answer if it is ready; otherwise the passage excerpt the question is based on (instant, never waits)."""
        if q is None: return {"text": "", "src": ""}
        be = getattr(q, "bank", None); a = (be or {}).get("a") or getattr(self, "model_answers", {}).get(q.id)
        if a: return {"text": a, "src": "AI 모범 답안"}
        return {"text": self.refs_for(q.text, 2)[:220], "src": "지문 발췌"}
    async def _prefetch(self):
        from .passage import PSYS
        try:
            while len(self.queue.pending()) < 4:
                self.sync_bank(); b = getattr(self, "_bank", None)
                if b and not b["done"]: break                       # the bank builder is still working on it
                chunks = getattr(self, "_chunks", [])
                if chunks:
                    c = chunks.pop(0)
                    try:
                        d = await self.fast.json(PSYS, f"[지문 일부]\n{c}", 400)
                    except asyncio.CancelledError: chunks.insert(0, c); raise
                    except Exception: continue
                    for q in (d.get("questions", []) if isinstance(d, dict) else d) or []:
                        t = str(q.get("text", q) if isinstance(q, dict) else q).strip()
                        if len(t) >= 6 and not is_repeat(t, self.asked_texts[-6:], th=0.5): self.queue.add(Question(t, Action.DEEPEN, None, 0.5, "prefetch", ""))
                else:
                    topic = self._next_topic()
                    if not topic: break
                    buf = ""
                    async for tok in self.fast.stream(getattr(self, "gen_sys", GEN_SYS), f"Action: SWITCH\n새 영역(이 문장의 내용만으로 질문한다): {topic}\n질문 문장 한 개만 출력한다.\n", 90):
                        buf += tok
                        if "?" in buf or "？" in buf: break
                    q = buf.strip().lstrip(" -•·\n")
                    if "?" in q: q = q[:q.index("?") + 1]
                    if 8 <= len(q) <= 120 and not is_repeat(q, self.asked_texts[-6:], th=0.5): self.queue.add(Question(q, Action.SWITCH, None, 0.4, "prefetch", ""))
        except asyncio.CancelledError: raise
        except Exception: pass

    # ---------- answer judgement + next-area policy (live experiment) ----------
    def refs_for(self, text: str, k: int = 2) -> str:
        kw = _kw(text); sc = sorted(self.reqs, key=lambda r: -len(kw & _kw(r.text)))
        return " ".join(r.text for r in sc[:k])
    def quick_verdict(self, answer: str, question: str | None = None) -> dict:
        """Zero-LLM verdict used to choose the next area (keeps the 2 s target); the LLM verdict is added later for the report."""
        q = question if question is not None else (self.cur.text if self.cur else ""); ref = self.refs_for(q)
        if KW_NO.search(answer) and len(answer.strip()) < 90: return {"verdict": "모름", "why": "모른다고 답했어요.", "ref": ref}
        ov = len(_kw(answer) & _kw(ref))
        return {"verdict": "맞음" if ov >= 4 else "부분 맞음" if ov >= 2 else "틀림", "why": "", "ref": ref}
    async def judge_answer(self, answer: str, question: str | None = None) -> dict:
        q = question if question is not None else (self.cur.text if self.cur else ""); ref = self.refs_for(q)
        if KW_NO.search(answer) and len(answer.strip()) < 90: v = {"verdict": "모름", "why": "모른다고 답했어요.", "ref": ref}
        else:
            verdict, why = "부분 맞음", ""
            try:
                d = await self.fast.json(JUDGE_SYS, f"[참고 지문]\n{ref}\n[질문]\n{q}\n[답변]\n{answer[:600]}", 90)
                if isinstance(d, dict):
                    x = str(d.get("verdict", "")).replace(" ", "")
                    verdict = "맞음" if x.startswith("맞") else "틀림" if x.startswith("틀") else "부분 맞음"; why = str(d.get("why", ""))[:160]
            except Exception: pass
            v = {"verdict": verdict, "why": why, "ref": ref}
        self.__dict__.setdefault("verdicts", []).append(v); return v
    def next_action(self, v: dict, a: Assessment) -> Action:
        """Never drill one area twice: wrong / don't-know -> new area; right or partial -> at most one deeper follow-up, then new area."""
        if a.contradictions and self.followups < 1: return Action.CHALLENGE
        if v["verdict"] in ("모름", "틀림"): return Action.SWITCH
        return Action.DEEPEN if self.followups < 1 else Action.SWITCH
    def sync_bank(self):
        """Move questions the background bank has finished since the last call into the live queue (each keeps a link to its model answer)."""
        b = getattr(self, "_bank", None)
        if not b: return
        i = getattr(self, "_bank_i", 0)
        for e in b["qs"][i:]:
            q = Question(e["q"], Action.DEEPEN if i == 0 else Action.SWITCH, None, 1.0 - 0.02 * i, "bank", ""); q.bank = e; self.queue.add(q); i += 1
        self._bank_i = i
    async def _topic_question(self, topic: str) -> str:
        buf = ""
        async for tok in self.fast.stream(getattr(self, "gen_sys", GEN_SYS), f"Action: SWITCH\n새 영역(이 문장의 내용만으로 질문한다): {topic}\n질문 문장 한 개만 출력한다.\n", 90):
            buf += tok
            if "?" in buf or "？" in buf: break
        q = buf.strip().lstrip(" -•·\n")
        return q[:q.index("?") + 1] if "?" in q else q
    async def next_question_now(self):
        """[질문 건너뛰기]: always returns a question quickly - prepared one, else one made on the spot (max 4 s), else a template."""
        q = self._pop_fresh()
        if q: return q
        topic = self._next_topic((self.cur.text if self.cur else ""))
        if not topic: return None
        try: txt = await asyncio.wait_for(self._topic_question(topic), 4)
        except Exception: txt = ""
        if not (8 <= len(txt) <= 120): txt = f"{topic[:50].rstrip()} — 이 내용을 본인의 말로 설명해 주시겠어요?"
        return Question(txt, Action.SWITCH, None, 0.4, "skip", "")
    def _pop_fresh(self):
        self.sync_bank()
        while True:
            q = self.queue.pop()
            if q is None: return None
            if not is_repeat(q.text, self.asked_texts): return q
    def _next_topic(self, hint: str = "") -> str | None:
        """Next not-yet-used passage sentence, preferring the one most related to what was just discussed (connected flow), else passage order."""
        used = self.__dict__.setdefault("used_topics", set()); pool = [r for r in self.reqs if r.id not in used]
        if hint and pool: kw = _kw(hint); pool = sorted(pool, key=lambda r: -len(kw & _kw(r.text)))
        if not pool: used.clear(); pool = list(self.reqs)
        if not pool: return None
        used.add(pool[0].id); return pool[0].text

    def first_question(self) -> Question | None:
        q = self.queue.pop()
        if q: self._asked(q)
        return q
    def _asked(self, q: Question):
        self.cur = q; self.asked_texts.append(q.text); self.followups = 0; self.spoken_full = q.text; self.heard_chars = len(q.text)
    def mark_played(self, chars: int):
        """Only the portion actually played counts as heard by the user (barge-in / interjection truncation)."""
        self.heard_chars = max(0, min(chars, len(self.spoken_full)))
    def heard_text(self): return self.spoken_full[:self.heard_chars]

    async def should_interject(self, partial: str, elapsed: float) -> Decision:
        return await self.policy.decide(partial, self.cur.text if self.cur else "", elapsed, self.answers)

    async def analyze_answer(self, answer: str) -> Assessment:
        a = await self.analyzer.analyze(self.cur.text if self.cur else "", answer, " / ".join(self.answers)[-500:])
        for rid in a.covered_reqs:
            if rid in self.cov.reqs: self.cov.update(rid, 0.8, answer[:100], time.monotonic() - self.t0); self.queue.resolve_req(rid, "answered in Q&A")
        return a

    def fast_assess(self, answer: str) -> Assessment:
        """Zero-LLM assessment for the fast track (Q2/Q4): rule contradictions + length/number/keyword sufficiency heuristics."""
        a = Assessment(); c = numeric_conflict(answer, self.reqs)
        if c: a.contradictions.append(c)
        for p in self.answers:
            for x in numbers(answer):
                for y in numbers(p):
                    if _unit(x) == _unit(y) and _num(x) != _num(y) and len(_kw(answer) & _kw(p)) >= 3: a.contradictions.append(f"이전 '{y}' vs '{x}'")
        w = len(answer.split()); kq = _kw(self.cur.text) if self.cur else set()
        a.sufficiency = min(1.0, 0.25 + (0.25 if numbers(answer) else 0) + (0.2 if w >= 15 else 0) + (0.2 if len(kq & _kw(answer)) >= 2 else 0) + (0.1 if w >= 30 else 0))
        a.off_topic = 0.8 if w >= 25 and len(kq & _kw(answer)) == 0 else 0.0
        a.summary = answer[:60]; return a

    async def plan_and_stream(self, answer: str, a: Assessment, forced_action: Action | None = None, verdict: dict | None = None, interject_kind: str | None = None):
        """Decide action, then yield (action, token) pairs. Question strategy changes which path is used."""
        elapsed = (time.monotonic() - self.t0) / 1800
        act = forced_action or decide_action(a, self.followups, self.queue.peek() is not None, elapsed_ratio=elapsed)
        if act == Action.END and getattr(self, "keep_going", False): act = Action.DEEPEN     # live experiment: only the user ends the session (never run out of questions)
        if act == Action.END and self.strategy == "direct" and elapsed < 1.0: act = Action.DEEPEN      # Q1: never consults the bank; always generates
        if act == Action.SWITCH and self.strategy == "direct": act = Action.DEEPEN
        if act == Action.END: yield act, ""; return
        if is_repeat_request(answer) and self.cur and forced_action is None:
            for w in re.findall(r"\S+\s*", self.cur.text): yield Action.REPEAT, w
            return
        seed = None
        if act == Action.SWITCH or (self.strategy == "precomputed" and act != Action.CHALLENGE):
            q = self._pop_fresh()
            if q:
                self._asked(q); self.answers.append(answer); self._record(answer, a, act, q.text)
                for w in re.findall(r"\S+\s*", q.text): yield act, w      # precomputed question: no LLM call
                return
            if act == Action.SWITCH:
                if getattr(self, "keep_going", False): seed = self._next_topic((self.cur.text if self.cur else "") + " " + answer[-200:])     # prepared questions used up: ask about the next not-yet-used passage sentence
                else: yield Action.END, ""; return
        ev = self.cur.evidence if self.cur else ""
        if a.contradictions and self.cur and self.cur.req_id:
            ev = ev or self.cov.reqs[self.cur.req_id].text
        if seed is None and act in (Action.DEEPEN, Action.VERIFY, Action.CLARIFY) and len(self.asked_texts) >= 2:
            nxt = self.queue.peek()                                        # a not-yet-asked prepared question as an angle hint -> keeps follow-ups from circling one topic
            if nxt and not is_repeat(nxt.text, self.asked_texts): seed = nxt.text
        prompt = gen_prompt(act, self.cur.text if self.cur else "", answer, a, ev, self.asked_texts, seed, (verdict or {}).get("verdict", ""), (verdict or {}).get("ref", "")[:300])
        if interject_kind: prompt = interject_prompt(interject_kind, answer, self.cur.text if self.cur else "", self.asked_texts)
        buf = ""
        for attempt in range(2):                      # attempt 2 only if the first one starts like an already-asked question (small models loop)
            buf = ""; held: list[str] = []; ok = False; abort = False
            pr = prompt if attempt == 0 else prompt + "※ 방금 만든 질문은 이미 한 질문과 시작이 같거나 답변 문장을 베꼈다. 답변 문장을 쓰지 말고, 완전히 다른 첫 단어로, 지문의 개념어만 써서 70자 안팎의 짧은 질문 한 문장을 다시 만들어라.\n"
            agen = self.fast.stream(getattr(self, "gen_sys", GEN_SYS), pr, 100)
            async for tok in agen:
                buf += tok
                if not ok:
                    held.append(tok)
                    if len(buf.strip()) >= 14:
                        if attempt == 0 and (self._same_start(buf) or (not interject_kind and self._echoes(buf, answer))): abort = True; break
                        ok = True
                        yield act, "".join(held).lstrip(" -•·\n\t0123456789.)")       # models sometimes start with a list bullet copied from the prompt
                        held = []
                        if "?" in buf or "？" in buf: break
                else: yield act, tok
                if ok and ("?" in tok or "？" in tok): break                      # one question only (small models tend to append a second one)
            if abort:
                await agen.aclose(); continue
            for t in held: yield act, t
            break
        self.last_repeat = is_repeat(buf, self.asked_texts)   # flagged for metrics; we don't block streaming on it
        self.answers.append(answer); self.followups = 0 if act == Action.SWITCH else self.followups + 1
        nq = Question(buf.strip(), act, self.cur.req_id if self.cur else None, 1.0, "answer", ev, status="asked")
        self.queue.items.append(nq); self.asked_texts.append(nq.text); self.cur = nq; self.spoken_full = nq.text; self.heard_chars = len(nq.text)
        self._record(answer, a, act, nq.text)

    @staticmethod
    def _echoes(buf: str, answer: str) -> bool:
        """The question starts by copying the (speech-recognised, often garbled) answer."""
        h = buf.strip()[:40]; a = re.sub(r"\s+", "", answer); h = re.sub(r"\s+", "", h)
        return any(h[i:i + 8] in a for i in range(0, max(len(h) - 7, 0)))
    async def make_interjection(self, kind: str, partial: str) -> str:
        """Interjection question, generated in full first so it can be checked: it must not repeat (or paraphrase) a question already asked.
        Returns "" when no acceptable question could be made -> the AI stays quiet instead of repeating itself."""
        base = interject_prompt(kind, partial, self.cur.text if self.cur else "", self.asked_texts)
        for attempt in range(2):
            pr = base if attempt == 0 else base + "※ 방금 만든 질문은 이미 한 질문과 같거나 비슷했다. 답변자가 방금 한 말 중 다른 부분을 짚어 완전히 새로운 질문을 만들어라.\n"
            buf = ""
            async for tok in self.fast.stream(getattr(self, "gen_sys", GEN_SYS), pr, 90):
                buf += tok
                if "?" in buf or "？" in buf: break
            q = buf.strip().lstrip(" -•·\n")
            if "?" in q: q = q[:q.index("?") + 1]
            if 8 <= len(q) <= 110 and not is_repeat(q, self.asked_texts[-4:], th=0.45): return q
        return ""
    def accept_interjection(self, q: str, partial: str, a: Assessment, act: Action):
        nq = Question(q, act, self.cur.req_id if self.cur else None, 1.0, "answer", "", status="asked")
        self.queue.items.append(nq); self.asked_texts.append(q); self.cur = nq; self.spoken_full = q; self.heard_chars = len(q)
        self._record(partial, a, act, q)

    def _same_start(self, buf: str) -> bool:
        h = buf.strip()[:12]
        return any(a.strip()[:12] == h for a in self.asked_texts[-6:])

    def _record(self, answer, a, act, qtext):
        self.turns.append({"answer": answer, "assessment": a.__dict__, "action": act.value, "next_question": qtext, "t": round(time.monotonic() - self.t0, 2)})

    def report(self):
        return {"coverage": self.cov.report(), "turns": self.turns, "queue": self.queue.snapshot(), "queue_log": self.queue.log}
