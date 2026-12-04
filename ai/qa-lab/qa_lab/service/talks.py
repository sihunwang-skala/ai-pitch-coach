"""One entry per presentation (talk_id): its documents, its ranked questions, and what has already been received.
Every operation returns (HTTP status, body). Resending the same request is harmless; a request that contradicts an earlier one is refused.
Active talks live in one process. Recent grading results can survive a restart in the report archive."""
from __future__ import annotations
import asyncio, hashlib, json, os, re, secrets, time, weakref
import sqlite3
from contextlib import closing
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from ..core.prepared_answers import find_answer
from ..core import qa_report as REPORT
from ..core.ledger import Ledger, RETIRE_AFTER, MAX_ITEMS, qkey
from ..core.live_questions import LiveQuestions, CloudAsk, pick_view, parse_materials, from_materials_text, READY_N
from .report_archive import KEEP_REPORTS, ReportArchive, log as archive_log

TALK_ID = re.compile(r"[A-Za-z0-9_\-]{1,64}")
LIMITS = {"rfp_text": 200_000, "proposal_text": 200_000, "chunk": 20_000, "final": 300_000, "rows": 500}
DEFAULT_LLM = "openai:gpt-6-luna"
TICKET_S = 120
MAX_TICKETS = 5            # unused tickets per talk
GRADE_WAIT_S = 3.0           # a new practice waits this long for the last one's judgement, then starts anyway
LLMS = ("openai:gpt-6-luna", "openai:gpt-6.1-terra", "openai:gpt-6.2-sol", "openai:gpt-5.4-mini")

def _hash(*parts) -> str: return hashlib.sha256("\x00".join(str(p) for p in parts).encode()).hexdigest()
def _no(status: int, code: str, error: str, **more) -> tuple[int, dict]: return status, {"ok": False, "code": code, "error": error, **more}

MAX_PENDING_INGEST = 32
MAX_PENDING_PER_TALK = 6
MAX_PENDING_PER_ACCOUNT = 8
MAX_TALKS_PER_ACCOUNT = 8
MAX_VOICES_PER_ACCOUNT = 2


class DailyVoiceUsage:
    """Durably charge PCM bytes before admitting them to voice processing."""
    KST = timezone(timedelta(hours=9))

    def __init__(self, seconds):
        if seconds < 0:
            raise ValueError("QA_DAILY_AUDIO_SECONDS must be non-negative")
        self.limit = seconds * 16_000 * 2
        self.path = os.environ.get("QA_VOICE_USAGE_DB", "qa-voice-usage.sqlite3")

    def admit(self, owner, size):
        return self._charge(owner, size, self.limit)

    def admit_start(self, owner):
        # Prefix is disjoint from authenticated numeric IDs and the legacy owner.
        return self._charge("voice-start:" + owner, 1, 60)

    def _charge(self, owner, size, limit):
        if size > limit:
            return False
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            day = datetime.now(self.KST).date().isoformat()
            db.execute("""CREATE TABLE IF NOT EXISTS daily_usage (
                day TEXT, owner TEXT, used INTEGER NOT NULL, PRIMARY KEY (day, owner))""")
            db.execute("DELETE FROM daily_usage WHERE day < ?", (day,))
            charged = db.execute("""
                INSERT INTO daily_usage (day, owner, used) VALUES (?, ?, ?)
                ON CONFLICT(day, owner) DO UPDATE SET used = used + excluded.used
                WHERE used + excluded.used <= ?
            """, (day, owner, size, limit))
            return charged.rowcount == 1


class AccountBudget:
    def __init__(self):
        self.ingest_tasks = set()
        self.stt_slots = asyncio.Semaphore(3)
        self.model_slots = asyncio.Semaphore(4)


class Talk:
    def __init__(self, talk_id: str, lq, docs_hash: str, passage: str, archive: ReportArchive | None = None):
        self.archive = archive
        self.id = talk_id; self.lq = lq; self.docs_hash = docs_hash; self.passage = passage
        self.llm = DEFAULT_LLM; self.helper = "same"; self.voice = None; self.answers: list = []
        self.voice_input_lock = asyncio.Lock()
        self.ledger = Ledger(None); self.practices = 0; self.practiced_at: dict[int, str] = {}; self.reports: dict[int, dict] = {}; self.grading: asyncio.Task | None = None
        self.mine: dict[str, dict] = {}        # the person's added questions: asked wording -> {status, answer found in their materials}
        self.next_seq = 0; self.chunk_hashes: list[str] = []; self.spans: dict = {}; self.by_start: dict = {}; self.missing = 0; self.end_hash: str | None = None; self.end_task = None
        self.ingest_tasks: set = set()
        self.tasks: set = set(); self.used = time.monotonic(); self.deleted = False

    def run(self, coro):
        if self.deleted: coro.close(); return None                      # a deleted talk starts nothing new (no grading, no model call)
        async def guarded():
            try: await coro
            except asyncio.CancelledError: raise
            except Exception as ex: self.lq.errors.append(f"처리: {type(ex).__name__}")
        t = asyncio.create_task(guarded()); self.tasks.add(t); t.add_done_callback(self.tasks.discard); t.add_done_callback(lambda done: coro.close() if done.cancelled() else None); return t

    # ---------- the report of one practice, and what comes back next time ----------
    def reserve_report(self) -> tuple[int, asyncio.Task | None]:
        """Publish the practice to report readers before waiting for its final speech-to-text."""
        self.practices += 1; p = self.practices
        self.ledger.d["practice"] = max(self.ledger.practice, p)
        self.practiced_at[p] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        marker = self.reports[p] = {"status": "grading"}
        stored = self.run(self._persist_report(p, marker)) if self.archive is not None else None
        for old in sorted(self.reports)[:-KEEP_REPORTS]:
            del self.reports[old]
            del self.practiced_at[old]
        return p, stored

    def review_snapshot(self):
        return {"coming_back": self.coming_back(), "review_state": self.ledger.d}

    async def _persist_report(self, practice: int, report: dict):
        if self.deleted or self.reports.get(practice) is not report:
            return
        review = deepcopy(self.review_snapshot()) if report["status"] == "ready" else None
        try:
            await self.archive.run(self.archive.save_report, self.id, practice, self.practiced_at[practice],
                                   report, self.owner, review)
        except (OSError, sqlite3.Error, ValueError) as error:
            archive_log.warning("Q&A report archive write failed (%s)", type(error).__name__)

    async def set_report(self, practice: int, report: dict):
        if self.deleted or practice not in self.practiced_at:
            return
        self.reports[practice] = report
        if self.archive is not None:
            await self._persist_report(practice, report)

    async def finish_practice(self, turns: list, typed: list = (), practice: int | None = None):
        if self.deleted: return
        self.answers += turns
        if not any(t.get("question") for t in turns):
            if practice is not None:
                await self.set_report(practice, {"status": "failed"})
            return
        p = practice if practice is not None else self.reserve_report()[0]
        mine = [q for q in typed if q not in {t.get("question") for t in turns}]
        before = self.grading
        self.grading = self.run(self._make_report(p, [{**t} for t in turns], mine, before))

    async def _make_report(self, p: int, turns: list, mine_not_asked: list, before):
        try:
            if before is not None: await asyncio.wait([before])                   # the record is updated in the order practised
            turns = [{**t, "source": "user"} if t.get("question") in self.mine else t for t in turns]
            items = REPORT.items_of(turns)
            from ..core.stt_fix import fix_all
            await fix_all(self.lq.gen, items, self.lq.proposal, f"{self.lq.rfp}\n{self.lq.proposal}\n{self.lq.talk}")          # the answers' wrongly heard words, repaired before grading (raw text kept)
            async def docs(q):                                            # the RFP passages for this very question (long RFP: the model orders BM25's candidates)
                return (await pick_view(self.lq.view, self.lq._checker(), q) if self.lq.rfp else "", self.lq.proposal, self.lq.talk, self.lq.rfp)
            await REPORT.grade_all(self.lq.gen, items, docs)
            built = REPORT.build(items)
            results = []; tracked = set(self.ledger.items)
            for i in items:
                g = i.get("grade")
                if not g or i.get("unfinished"): continue                         # not judged, or cut off by the clock: the record is left as it was
                key = next((k for k, x in self.ledger.items.items() if x["q"] == i["question"]), None)
                if i["kind"] == "question" or key in tracked:                     # follow-ups only when the person added them
                    results.append({"q": i["question"], "ref": "", "a": g["better_answer"], "ok": g["verdict"] == "맞음", "verdict": g["verdict"], "ev": i["evaluator"]})
            self.ledger.apply(p, results)
            asked = {i["question"] for i in items}
            for q in mine_not_asked:                                              # added by the person but there was no time: next practice
                if q not in asked and not any(x["q"] == q for x in self.ledger.items.values()): self.ledger.add(q, p)
                if q not in asked: built["unanswered"].append({"question": q, "kind": "question", "reason": "시간이 없어 묻지 못함"})
            await self.set_report(p, {"status": "ready", **built})
        except asyncio.CancelledError: raise
        except Exception as ex:
            self.lq.errors.append(f"리포트: {type(ex).__name__}")
            await self.set_report(p, {"status": "failed"})

    async def wait_grading(self, seconds: float = GRADE_WAIT_S):
        if self.grading is not None and not self.grading.done(): await asyncio.wait([self.grading], timeout=seconds)

    def coming_back(self) -> dict:
        """next: asked in the next practice. later: answered right once, may come back from that practice on. done: right twice."""
        p = self.practices; out = {"next": [], "later": [], "done": []}
        for x in self.ledger.items.values():
            if x.get("retired"): out["done"].append({"question": x["q"]}); continue
            reason = "내가 추가한 질문" if x.get("added") else "한 번 맞음" if x.get("streak") else "틀렸거나 부족했던 질문"
            row = {"question": x["q"], "reason": reason, "from_practice": max(x.get("due") or 0, p + 1), "correct": x.get("streak", 0), "need": RETIRE_AFTER}
            out["next" if row["from_practice"] <= p + 1 else "later"].append(row)
        return out

    def prepare_my_answers(self, questions: list[str]):
        """In the background, side by side; nothing in the practice waits for it. A failed one is tried again next time."""
        for q in questions:
            if self.mine.get(q, {}).get("status") in ("preparing", "ready"): continue
            self.mine[q] = {"status": "preparing"}; self.run(self._my_answer(q))

    async def _my_answer(self, q: str):
        got = None
        try: got = await find_answer(self.lq.gen, q, await pick_view(self.lq.view, self.lq._checker(), q) if self.lq.rfp else "", self.lq.proposal, self.lq.talk, self.lq.rfp)
        except Exception as ex: self.lq.errors.append(f"내 질문 답: {type(ex).__name__}")
        finally: self.mine[q] = {"status": "ready", **got} if got else {"status": "failed"}

    def status(self, **more) -> dict:
        s = self.lq.status()
        s["errors"] = [": ".join(e.split(": ")[:2]) for e in s["errors"]]      # stage and error kind only: provider messages stay in the server
        ended = self.end_hash is not None
        ready = ended and (self.lq.done or len(self.lq.askable()) >= READY_N)          # the screen may now tell the person to start
        return {"ok": True, "talk_id": self.id, "next_seq": self.next_seq, "ended": ended, "ready": ready, "missing_pieces": self.missing, "proposal_missing": self.lq.proposal_missing, **s, **more}

    def close(self):
        for t in [*self.tasks, *getattr(self.lq, "background_tasks", ())]:
            if t is not None: t.cancel()

class TalkStore:
    def __init__(self, caller=None, max_talks: int = 40, idle_s: float = 6 * 3600):
        self.talks: dict[str, Talk] = {}; self.tickets: dict = {}; self.max_talks = max_talks; self.idle_s = idle_s
        self.pending_ingest: set = set()
        self.voice_usage = DailyVoiceUsage(int(os.environ.get("QA_DAILY_AUDIO_SECONDS", "7200")))
        report_db = os.environ.get("QA_REPORT_ARCHIVE_DB")
        self.archive = ReportArchive(report_db) if report_db else None
        self._lifecycle = asyncio.Lock()
        self.accounts = weakref.WeakValueDictionary()
        self.model_slots = asyncio.Semaphore(16)
        self.caller = caller            # tests pass their own; the default calls OpenAI

    def _caller(self, spec: str, account: AccountBudget):
        provider = self.caller(spec) if self.caller else CloudAsk(spec.split(":", 1)[1])
        async def ask(system, user):
            async with account.model_slots, self.model_slots:
                return await provider(system, user)
        return ask

    def _expire(self):
        now = time.monotonic()
        for k, t in list(self.talks.items()):
            if now - t.used > self.idle_s:
                self._close_talk(k)

    def _find(self, body: dict):
        tid = str(body.get("talk_id") or "")
        if not TALK_ID.fullmatch(tid): return None, _no(422, "bad_talk_id", "talk_id는 영문·숫자·-·_ 64자 이내예요")
        t = self.talks.get(tid)
        if t is None: return None, _no(409, "unknown_talk", "시작되지 않은 발표예요. /api/talk/start를 먼저 보내 주세요")
        t.used = time.monotonic(); return t, None

    async def start(self, body: dict) -> tuple[int, dict]:
        async with self._lifecycle:
            return await self._start(body)

    async def _start(self, body: dict) -> tuple[int, dict]:
        tid = str(body.get("talk_id") or "")
        if not TALK_ID.fullmatch(tid): return _no(422, "bad_talk_id", "talk_id는 영문·숫자·-·_ 64자 이내예요")
        rfp, proposal = body.get("rfp_text") or "", body.get("proposal_text") or ""
        if not isinstance(rfp, str) or not isinstance(proposal, str): return _no(422, "bad_text", "rfp_text와 proposal_text는 글이어야 해요")          # both may be empty: without a proposal the talk itself stands in for it
        if len(rfp) > LIMITS["rfp_text"] or len(proposal) > LIMITS["proposal_text"]: return _no(413, "too_long", "문서가 너무 길어요")
        llm = str(body.get("llm") or DEFAULT_LLM); helper = str(body.get("helper") or "same")
        if llm not in LLMS or helper not in ("same", *LLMS): return _no(422, "bad_model", f"llm은 {', '.join(LLMS)} 중 하나, helper는 same 또는 같은 목록이에요")
        messages = body.get("messages") or []
        if not isinstance(messages, list) or len(messages) > 20: return _no(422, "bad_messages", "messages는 글 20개 이내의 목록이에요")
        core = "\n".join(str(m)[:500] for m in messages)
        owner = body.get("account_id", "legacy")
        if not isinstance(owner, str) or not (owner == "legacy" or re.fullmatch(r"[0-9]{1,19}", owner)):
            return _no(422, "bad_account", "계정 식별자가 올바르지 않아요")
        docs = _hash(rfp, proposal, llm, helper, core)
        self._expire()
        old = self.talks.get(tid)
        if old is not None:
            if old.owner != owner: return _no(409, "talk_exists", "다른 계정의 발표예요")
            old.used = time.monotonic()
            return (200, old.status(duplicate=True)) if old.docs_hash == docs else _no(409, "talk_exists", "같은 talk_id가 다른 자료로 이미 시작됐어요")
        if sum(t.owner == owner for t in self.talks.values()) >= MAX_TALKS_PER_ACCOUNT:
            return _no(429, "account_limit", "이 계정의 질의응답 발표 한도에 도달했어요")
        if len(self.talks) >= self.max_talks: return _no(429, "too_many_talks", "동시에 처리할 수 있는 발표 수를 넘었어요")
        if self.caller is None and not os.environ.get("OPENAI_API_KEY"): return _no(503, "no_model_key", "서버에 OpenAI 키가 없어요")
        archived_dates, archived_review = {}, {}
        if self.archive is not None:
            try:
                archived_owner, archived_review = await self.archive.run(self.archive.load_review, tid)
                if archived_owner is not None and archived_owner != owner:
                    return _no(409, "talk_exists", "다른 계정의 발표예요")
                archived_dates = await self.archive.run(self.archive.practice_dates, tid)
            except (OSError, sqlite3.Error, ValueError) as error:
                return self._archive_unavailable(error)
        passage = (f"[RFP: rfp]\n{rfp}\n\n" if rfp.strip() else "") + (f"[제안서: proposal]\n{proposal}" if proposal.strip() else "")
        got = from_materials_text(passage)
        crit = got[3] if got else []
        check = llm if helper == "same" else helper
        account = self.accounts.get(owner)
        if account is None:
            account = self.accounts[owner] = AccountBudget()
        lq = LiveQuestions(rfp.strip(), proposal.strip(), self._caller(llm, account), self._caller(check, account), crit=crit, core_text=core,
                           log=lambda m, k=tid: print(f"[talk {k}] {m}", flush=True))
        lq.panel = os.environ.get("QA_PANEL", "1") != "0"              # six evaluator agents; QA_PANEL=0 turns them off
        lq.external = lq.panel and os.environ.get("QA_EXTERNAL", "1") != "0"      # papers for the external advisor's questions (prepared ahead); QA_EXTERNAL=0 turns it off
        talk = self.talks[tid] = Talk(tid, lq, docs, passage, self.archive)
        talk.llm = llm; talk.helper = helper
        talk.owner = owner; talk.account = account
        talk.ledger = Ledger(None, body.get("review_state"))
        cached = Ledger(None, archived_review.get("review_state"))
        if body.get("review_state") is None or cached.practice > talk.ledger.practice:
            talk.ledger = cached
        talk.practices = max(talk.ledger.practice, max(archived_dates, default=0))
        talk.run(lq.prepare())
        return 200, talk.status(duplicate=False)

    def can_open_voice(self, talk):
        others = sum(t is not talk and t.owner == talk.owner and t.voice is not None for t in self.talks.values())
        return others < MAX_VOICES_PER_ACCOUNT

    def _can_ingest(self, talk):
        return (len(talk.ingest_tasks) < MAX_PENDING_PER_TALK
                and len(talk.account.ingest_tasks) < MAX_PENDING_PER_ACCOUNT
                and len(self.pending_ingest) < MAX_PENDING_INGEST)

    def _ingest(self, talk, coro):
        task = talk.run(coro)
        for pending in (talk.ingest_tasks, talk.account.ingest_tasks, self.pending_ingest):
            pending.add(task)
            task.add_done_callback(pending.discard)

    def chunk(self, body: dict) -> tuple[int, dict]:
        t, err = self._find(body)
        if err: return err
        seq, text = body.get("seq"), body.get("text")
        if not isinstance(text, str) or len(text) > LIMITS["chunk"]: return _no(422, "bad_text", f"text는 {LIMITS['chunk']}자 이내의 글이에요")
        h = _hash(text)
        if seq is None: return self._chunk_by_span(t, body, text, h)
        if type(seq) is not int or seq < 0: return _no(422, "bad_seq", "seq는 0부터 시작하는 정수예요")
        if seq < t.next_seq:
            return (200, t.status(duplicate=True)) if t.chunk_hashes[seq] == h else _no(409, "seq_conflict", "이미 받은 seq인데 내용이 달라요", expected_seq=t.next_seq)
        if t.end_hash is not None: return _no(409, "ended", "이미 종료된 발표예요")
        if seq > t.next_seq: return _no(409, "out_of_order", "앞 조각이 아직 오지 않았어요", expected_seq=t.next_seq)
        if text.strip() and not self._can_ingest(t): return _no(429, "backlog_full", "질문 생성 대기 중이에요. 잠시 뒤 다시 시도해 주세요")
        t.next_seq += 1; t.chunk_hashes.append(h)
        if text.strip(): self._ingest(t, t.lq.feed(text.strip()))
        return 200, t.status(duplicate=False)

    def _chunk_by_span(self, t: Talk, body: dict, text: str, h: str) -> tuple[int, dict]:
        """No seq: `start` and `end` (seconds of the recording) name the piece. The same piece again is ignored. A piece that comes
        late is still taken: the final transcript puts everything in order."""
        start, end = body.get("start"), body.get("end")
        if not all(type(v) in (int, float) and 0 <= v <= 14_400 for v in (start, end)) or end < start: return _no(422, "bad_chunk", "seq 또는 start·end(초)가 필요해요")
        span = (round(float(start), 2), round(float(end), 2))
        if span in t.spans:
            return (200, t.status(duplicate=True)) if t.spans[span] == h else _no(409, "chunk_conflict", "같은 구간이 다른 내용으로 왔어요")
        if t.end_hash is not None: return _no(409, "ended", "이미 종료된 발표예요")
        new = text.strip()
        before = t.by_start.get(span[0])                     # the relay resends a piece it could not confirm as the SAME start with a later end, with more text
        if before and span[1] > before[0] and new.startswith(before[1]): new = new[len(before[1]):].strip()      # only what was not heard yet
        if new and not self._can_ingest(t): return _no(429, "backlog_full", "질문 생성 대기 중이에요. 잠시 뒤 다시 시도해 주세요")
        t.spans[span] = h
        if not before or span[1] > before[0]: t.by_start[span[0]] = (span[1], text.strip())
        if new: self._ingest(t, t.lq.feed(new))
        return 200, t.status(duplicate=False)

    def end(self, body: dict) -> tuple[int, dict]:
        t, err = self._find(body)
        if err: return err
        text = body.get("text") or body.get("transcript") or ""
        counts = [body.get(k, 0) for k in ("failed_chunks", "skipped_chunks")]
        if not all(type(v) is int and v >= 0 for v in counts): return _no(422, "bad_counts", "failed_chunks·skipped_chunks는 0 이상의 정수예요")
        if not isinstance(text, str) or len(text) > LIMITS["final"]: return _no(422, "bad_text", "text는 최종 전체 전사예요")
        h = _hash(text)
        if t.end_hash is not None:
            if t.end_hash != h: return _no(409, "ended", "다른 최종 전사로 이미 종료됐어요")
            if not (t.end_task and t.end_task.done() and not t.lq.done): return 200, t.status(duplicate=True)      # running or finished: nothing to redo
        if not text.strip() and not t.lq.said: return _no(422, "no_talk", "받은 조각이 없으면 최종 전사(text 또는 transcript)가 필요해요")
        t.missing = sum(counts); t.lq.pool.talk_has_gaps = t.missing > 0
        at_once = not (t.next_seq or t.spans or t.lq.said) and bool(text.strip()) and t.end_hash is None      # no pieces came: an upload or a script
        t.end_hash = h
        if at_once: t.run(t.lq.quick(text.strip()))                      # something to ask in about 2 s, while the whole talk is checked
        t.end_task = t.run(t.lq.finish(text.strip() or None))
        return 200, t.status(duplicate=False)

    def materials(self, body: dict) -> tuple[int, dict]:
        t, err = self._find(body)
        if err: return err
        raw = body.get("qa_materials")
        if not isinstance(raw, list) or len(raw) > LIMITS["rows"]: return _no(422, "bad_materials", "qa_materials는 엔진이 준 목록 그대로예요")
        rows = parse_materials(raw)
        if rows and not self._can_ingest(t): return _no(429, "backlog_full", "질문 생성 대기 중이에요. 잠시 뒤 다시 시도해 주세요")
        if rows: self._ingest(t, t.lq.add_materials(raw))             # rows already read (same key) are only completed with what was said
        return 200, t.status(received=len(rows), ignored=len(raw) - len(rows))

    def delivery(self, body: dict) -> tuple[int, dict]:
        """The presentation evaluation's findings (the engine's report.findings[], each speech finding with the sentence being said as `quote`)."""
        t, err = self._find(body)
        if err: return err
        raw = body.get("findings")
        if not isinstance(raw, list) or len(raw) > LIMITS["rows"]: return _no(422, "bad_findings", "findings는 엔진 리포트의 구간 지적 목록 그대로예요")
        from ..core.delivery import parse_delivery, fill_quotes
        raw = fill_quotes(raw, t.by_start)                      # a live recording: the sentence at that second comes from the pieces we already received
        items, ignored = parse_delivery(raw)
        if items and not self._can_ingest(t): return _no(429, "backlog_full", "질문 생성 대기 중이에요. 잠시 뒤 다시 시도해 주세요")
        if items: self._ingest(t, t.lq.add_delivery(raw))
        return 200, t.status(received=len(items), ignored=ignored)

    def questions(self, talk_id: str) -> tuple[int, dict]:
        t, err = self._find({"talk_id": talk_id})
        if err: return err
        fields = ("rank", "kind", "criterion", "points", "proposal_quote", "talk_quote", "rfp_quote", "material_key", "evaluator", "made_by", "lens", "delivery")
        return 200, t.status(questions=[{"id": q["id"], "question": q["question"], **{k: q.get(k) for k in fields}} for q in t.lq.askable()])

    # ---------- tickets for the browser's voice connection: it never sees the server token ----------
    def ticket(self, talk_id: str) -> tuple[int, dict]:
        t, err = self._find({"talk_id": talk_id})
        if err: return err
        now = time.monotonic()
        self.tickets = {k: v for k, v in self.tickets.items() if v[1] >= now}
        if sum(v[0] == talk_id for v in self.tickets.values()) >= MAX_TICKETS: return _no(429, "too_many_tickets", "아직 쓰지 않은 접속권이 너무 많아요. 잠시 뒤 다시 받아 주세요")
        value = secrets.token_urlsafe(32); self.tickets[value] = (talk_id, now + TICKET_S)
        return 200, {"ok": True, "talk_id": talk_id, "ticket": value, "expires_in": TICKET_S}

    def redeem(self, value: str):
        """-> the talk, once. None for a wrong, used or old ticket."""
        got = self.tickets.pop(str(value or ""), None)
        if not got or got[1] < time.monotonic(): return None
        t = self.talks.get(got[0])
        if t: t.used = time.monotonic()
        return t

    def answered(self, talk_id: str) -> tuple[int, dict]:
        t, err = self._find({"talk_id": talk_id})
        if err: return err
        live = t.voice.report() if t.voice else []; turns = t.answers + live
        turns = [{**x, "mine": True} if x.get("question") in t.mine else x for x in turns]
        asked = {x.get("question") for x in turns} | set(t.voice.e.asked_texts if t.voice else ())
        mine = [{"question": q, "asked": q in asked, **info} for q, info in t.mine.items()]          # also the ones there was no time to ask
        return 200, {"ok": True, "talk_id": talk_id, "turns": turns, "my_questions": mine}

    async def report(self, talk_id: str, practice: int = 0) -> tuple[int, dict]:
        async with self._lifecycle:
            return await self._report(talk_id, practice)

    async def _report(self, talk_id: str, practice: int) -> tuple[int, dict]:
        t, err = self._find({"talk_id": talk_id})
        if t is None and (self.archive is None or err[0] != 409):
            return err
        dates = dict(t.practiced_at) if t is not None else {}
        try:
            if self.archive is not None:
                archived_dates = await self.archive.run(self.archive.practice_dates, talk_id)
                dates = archived_dates | (t.practiced_at if t is not None else {})
            practices = sorted(dates)[-KEEP_REPORTS:]
            p = practice or (practices[-1] if practices else 0)
            r = t.reports.get(p) if t is not None else None
            if r is None and self.archive is not None and p in practices:
                r = await self.archive.run(self.archive.load_report, talk_id, p)
                # A live report may have finished while storage was being read.
                if t is not None:
                    r = t.reports.get(p, r)
            more = {}
            if r is not None and r["status"] == "ready":
                if t is not None:
                    more = t.review_snapshot()
                elif self.archive is not None:
                    _, more = await self.archive.run(self.archive.load_review, talk_id)
        except (OSError, sqlite3.Error, ValueError) as error:
            # A temporary disk failure must not block a report still in memory.
            unavailable = self._archive_unavailable(error)
            if t is None:
                return unavailable
            dates = t.practiced_at
            practices = sorted(dates)
            p = practice or (practices[-1] if practices else 0)
            r = t.reports.get(p)
            if r is None:
                return unavailable
            more = t.review_snapshot() if r["status"] == "ready" else {}
        if r is None:
            return err if not dates and t is None else _no(404, "no_report", "끝난 연습의 리포트가 없어요")
        return 200, {"ok": True, "talk_id": talk_id, "practice": p, "practices": practices,
                     "practiced_at": dates[p], "practice_dates": {str(k): dates[k] for k in practices}, **r, **more}

    @staticmethod
    def _archive_unavailable(error):
        archive_log.warning("Q&A report archive unavailable (%s)", type(error).__name__)
        return _no(503, "report_archive_unavailable", "질의응답 리포트 저장소에 연결할 수 없어요")

    async def next_round(self, talk_id: str, body: dict) -> tuple[int, dict]:
        """{"add": [question...], "remove": [question...]} : the + button of the report, and taking it back."""
        t, err = self._find({"talk_id": talk_id})
        if err: return err
        add, remove = body.get("add") or [], body.get("remove") or []
        if not all(isinstance(x, list) and len(x) <= 20 and all(isinstance(q, str) and 0 < len(q.strip()) <= 500 for q in x) for x in (add, remove)):
            return _no(422, "bad_questions", "add·remove는 500자 이내 질문 20개까지의 목록이에요")
        removed = {qkey(" ".join(q.split())) for q in remove}
        added = {qkey(" ".join(q.split())) for q in add}
        if len((set(t.ledger.items) - removed) | added) > MAX_ITEMS:
            return _no(429, "review_limit", "저장한 질문 일부를 지운 뒤 추가해 주세요")
        for q in remove: t.ledger.drop(" ".join(q.split()))
        asked_by = {x.get("question"): x.get("evaluator") for x in t.answers}
        for q in add:
            q = " ".join(q.split()); item = t.ledger.add(q, t.practices)
            if asked_by.get(q): item["ev"] = asked_by[q]
        snapshot = deepcopy(t.review_snapshot())
        if self.archive is not None:
            try:
                await self.archive.run(self.archive.update_review, talk_id, t.owner, snapshot)
            except (OSError, sqlite3.Error, ValueError) as error:
                return self._archive_unavailable(error)
        return 200, {"ok": True, "talk_id": talk_id, **snapshot}

    async def delete(self, talk_id: str) -> tuple[int, dict]:
        async with self._lifecycle:
            removed_live = self._close_talk(talk_id)
            try:
                removed_archived = await self.archive.run(self.archive.delete, talk_id) if self.archive is not None else False
            except (OSError, sqlite3.Error) as error:
                return self._archive_unavailable(error)
            if not removed_live and not removed_archived:
                return _no(409, "unknown_talk", "없는 발표예요")
            return 200, {"ok": True, "talk_id": talk_id}

    def _close_talk(self, talk_id: str) -> bool:
        t = self.talks.pop(talk_id, None)
        if t is None:
            return False
        t.deleted = True; t.close()
        self.tickets = {k: v for k, v in self.tickets.items() if v[0] != talk_id}          # its unused tickets stop working
        if t.voice is not None: asyncio.ensure_future(t.voice.close())              # a practice still running is stopped with it
        return True
