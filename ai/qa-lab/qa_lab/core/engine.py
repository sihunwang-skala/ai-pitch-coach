"""QAEngine: Phase A (presentation ingest, candidate queue) + Phase B (adaptive Q&A). Transport-agnostic."""
from __future__ import annotations
import re, time
from ..contracts import Action, Assessment, Question, Requirement
from .answer_analyzer import AnswerAnalyzer
from .coverage import Coverage
from .interjection import make_policy, Decision
from .llm import LLM
from .planner import decide_action, gen_prompt, GEN_SYS, is_repeat, is_repeat_request
from .interjection import numeric_conflict, numbers, _unit, _num, _kw
from .question_queue import QuestionQueue

SEG_SYS = """RFP 평가 보조기. 발표 구간을 보고 JSON만: {"covered":[{"req":"id","score":0~1,"quote":"발표 인용"}],"questions":[{"text":"평가위원이 할 꼬리질문(한국어 1문장)","req":"id","priority":0~1,"evidence":"근거"}]}
발표가 요구사항을 충분히 설명했으면 covered에 넣고 질문은 만들지 않는다. 수치 근거가 없거나 RFP와 다르거나 빠진 부분만 질문한다. 질문은 최대 2개."""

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

    async def plan_and_stream(self, answer: str, a: Assessment, forced_action: Action | None = None):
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
            q = self.queue.pop()
            if q:
                self._asked(q); self.answers.append(answer); self._record(answer, a, act, q.text)
                for w in re.findall(r"\S+\s*", q.text): yield act, w      # precomputed question: no LLM call
                return
            if act == Action.SWITCH: yield Action.END, ""; return
        ev = self.cur.evidence if self.cur else ""
        if a.contradictions and self.cur and self.cur.req_id:
            ev = ev or self.cov.reqs[self.cur.req_id].text
        if seed is None and act in (Action.DEEPEN, Action.VERIFY, Action.CLARIFY) and len(self.asked_texts) >= 2:
            nxt = self.queue.peek()                                        # a not-yet-asked prepared question as an angle hint -> keeps follow-ups from circling one topic
            if nxt and not is_repeat(nxt.text, self.asked_texts): seed = nxt.text
        prompt = gen_prompt(act, self.cur.text if self.cur else "", answer, a, ev, self.asked_texts, seed)
        buf = ""
        for attempt in range(2):                      # attempt 2 only if the first one starts like an already-asked question (small models loop)
            buf = ""; held: list[str] = []; ok = False; abort = False
            pr = prompt if attempt == 0 else prompt + "※ 방금 만든 질문은 이미 한 질문과 시작이 같았다. 완전히 다른 첫 단어와 문장 틀로, 위 '관점'에 맞춰 다시 질문하라.\n"
            agen = self.fast.stream(GEN_SYS, pr, 100)
            async for tok in agen:
                buf += tok
                if not ok:
                    held.append(tok)
                    if len(buf.strip()) >= 14:
                        if attempt == 0 and self._same_start(buf): abort = True; break
                        ok = True
                        for t in held: yield act, t
                        held = []
                else: yield act, tok
            if abort:
                await agen.aclose(); continue
            for t in held: yield act, t
            break
        self.last_repeat = is_repeat(buf, self.asked_texts)   # flagged for metrics; we don't block streaming on it
        self.answers.append(answer); self.followups += 1 if act != Action.SWITCH else 0
        nq = Question(buf.strip(), act, self.cur.req_id if self.cur else None, 1.0, "answer", ev, status="asked")
        self.queue.items.append(nq); self.asked_texts.append(nq.text); self.cur = nq; self.spoken_full = nq.text; self.heard_chars = len(nq.text)
        self._record(answer, a, act, nq.text)

    def _same_start(self, buf: str) -> bool:
        h = buf.strip()[:12]
        return any(a.strip()[:12] == h for a in self.asked_texts[-6:])

    def _record(self, answer, a, act, qtext):
        self.turns.append({"answer": answer, "assessment": a.__dict__, "action": act.value, "next_question": qtext, "t": round(time.monotonic() - self.t0, 2)})

    def report(self):
        return {"coverage": self.cov.report(), "turns": self.turns, "queue": self.queue.snapshot(), "queue_log": self.queue.log}
