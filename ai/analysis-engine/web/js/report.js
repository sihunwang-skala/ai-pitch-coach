import { visitSentences } from "./slide-transcript.js";
import { timeChart, fmtT, fmtP } from "./charts.js";

// 구간 지적 밑에 붙이는 정확한 시각 (findings[].events, 구현기록 46). 순간은 0:22.1, 구간은 0:19.6–0:23.3
const evChips = (f) => (f.events || []).length ? `<div class="evs">${f.events.slice(0, 12).map((e) => {
  const t = e.t ?? e.start, label = e.t != null ? fmtP(e.t) : `${fmtP(e.start)}–${fmtP(e.end)}`;
  const extra = e.word ? ` ${esc(e.word)}` : e.value != null ? ` ${e.value}dB` : e.dir ? ` ${{ down: "아래", up: "위", side: "옆" }[e.dir] || ""}` : "";
  return `<span class="ev" data-t="${t}" title="이 순간부터 재생">${label}${extra}</span>`;
}).join("")}${f.events.length > 12 ? `<span class="muted small"> 외 ${f.events.length - 12}</span>` : ""}</div>` : "";
import { GESTURES, STATUS, FACE_COEFFICIENTS } from "./gestures.js";

const id = new URLSearchParams(location.search).get("id");
const app = document.getElementById("app");
const r = await (await fetch(`/api/reports/${id}`)).json();
const rubric = await (await fetch("/api/rubric")).json();
const all = (await (await fetch("/api/reports")).json()).filter((x) => x.status !== "FAILED");
document.title = `리포트 · ${r.title}`;
if (r.status === "FAILED") {  // 분석 실패 리포트: 이유만 보여 주고 멈춘다
  app.innerHTML = `<div class="card"><h2>분석 실패</h2><p>${String(r.error?.message ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c])}</p></div>`;
  throw new Error("분석 실패 리포트");
}

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const COLORS = { speech_rate: "var(--s1)", delivery: "var(--s2)", confidence: "var(--s3)", tone_manner: "var(--s4)", structure: "var(--s5)" };
const M = r.messages; // 꼭 전달할 메시지 (구성 체크 칸도 씀)
const ITEM_LABEL = Object.fromEntries(Object.entries(r.items).map(([k, v]) => [k, v.label]));

// 같은 제목의 바로 앞 회차
const same = all.filter((x) => !x.running && x.title === r.title).sort((a, b) => a.created.localeCompare(b.created));
const idx = same.findIndex((x) => x.id === id);
const prev = idx > 0 ? same[idx - 1] : null;

let compare = "";
if (prev) {
  const better = [], left = [];
  for (const [k, it] of Object.entries(r.items)) {
    if (it.score == null || prev.items[k] == null) continue; // 이전 기준표에 없던 항목 등
    const d = it.score - prev.items[k];
    if (d >= 0.3) better.push(`${it.label} ${prev.items[k]}→${it.score}`);
    if (it.score < 4) left.push(`${it.label} ${it.score}`);
  }
  compare = `<div class="card" style="margin-top:14px">
    <b>${idx + 1}회차</b> <span class="muted small">— 지난 회차(${prev.created.slice(5, 16).replace("T", " ")}) 대비</span>
    <div style="margin-top:6px">나아진 항목: ${better.length ? better.map((b) => `<span class="pill good">✓ ${esc(b)}</span>`).join(" ") : '<span class="muted">없음</span>'}</div>
    <div style="margin-top:4px">남은 항목 (4점 미만): ${left.length ? left.map((b) => `<span class="pill bad">! ${esc(b)}</span>`).join(" ") : '<span class="muted">없음</span>'}</div>
  </div>`;
}

const itemCards = Object.entries(r.items).map(([k, it]) => `
  <div class="card item" style="--c:${COLORS[k]}">
    <div style="display:flex;justify-content:space-between;align-items:baseline">
      <div><b>${esc(it.label)}</b>${it.in_total === false ? ' <span class="pill warn">시험 중 · 총점 제외</span>' : ""}<div class="muted small">${esc(it.desc)}</div></div>
      <div style="text-align:right"><div class="sc">${it.score ?? '<span style="font-size:16px">측정 부족</span>'}${it.score != null ? '<span class="muted" style="font-size:15px">/5</span>' : ""}</div>
        <div class="adj">규칙 ${it.rule_score ?? "–"}${it.llm_adjust ? ` · LLM ${it.llm_adjust > 0 ? "+" : ""}${it.llm_adjust}` : ""}</div></div>
    </div>
    ${it.llm_adjust ? `<div class="small" style="margin-top:4px"><span class="pill info">LLM 조정 이유</span> ${esc(it.adjust_reason)}</div>` : ""}
    ${it.comment ? `<p class="coach">${esc(it.comment)}${it.comment_unverified ? ' <span class="pill warn" title="측정값에 없는 숫자">숫자 확인 안 됨</span>' : ""}</p>` : ""}
    ${it.tip ? `<p class="coach"><b>다음 리허설:</b> ${esc(it.tip)}${it.tip_unverified ? ' <span class="pill warn">숫자 확인 안 됨</span>' : ""}</p>` : ""}
    <table><tr><th>근거 지표</th><th>값</th><th>기준</th><th>점수</th></tr>
      ${it.parts.map((p) => `<tr><td>${esc(p.label)} <span class="muted small">${esc(p.source)}·${Math.round(p.weight * 100)}%</span></td>
        <td class="num">${esc(p.value_text)}</td><td class="muted small">${esc(p.target)}</td>
        <td class="num">${p.score == null ? "–" : p.score.toFixed(1)}</td></tr>`).join("")}
    </table>
    ${it.checks ? `<table class="small" style="margin-top:6px"><tr><th>구성 체크</th><th>판정</th><th>근거 (전사문 인용)</th></tr>
      ${it.checks.map((c) => `<tr ${c.t != null ? `data-t="${c.t}" style="cursor:pointer"` : ""}><td>${esc(c.label)} <span class="muted">${c.method === "rule" ? "단어 표지" : "LLM"}</span></td>
        <td><span class="pill ${c.pass ? "good" : c.llm_pass ? "warn" : "bad"}">${c.pass ? "통과" : c.llm_pass ? "인정 안 함" : "미통과"}</span>${c.unstable ? ` <span class="pill warn">흔들림 ${c.votes.filter(Boolean).length}/${c.votes.length}</span>` : ""}</td>
        <td class="muted">${c.quote ? `“${esc(c.quote)}” ${fmtT(c.t ?? 0)} ` : ""}${esc(c.rejected || c.reason)}</td></tr>`).join("")}
      </table><div class="small muted" style="margin-top:4px">LLM 체크는 인용이 전사문에 있고 위치가 맞을 때만 통과로 셉니다. 여러 번 물어 다수결합니다. 단어 표지 체크는 코드가 셉니다. 점수 = 통과 비율.${M ? " 꼭 전달할 메시지가 있어 S1은 메시지별 전달 확인으로 대신했습니다." : ""}</div>` : ""}
    ${k === "structure" && it.score == null ? `<div class="small muted" style="margin-top:6px">LLM이 꺼져 있거나 문장이 너무 적어 판단하지 않았습니다.</div>` : ""}
    ${it.missing.length && k !== "structure" ? `<div class="small muted" style="margin-top:6px">측정 불가로 빠진 지표: ${esc(it.missing.join(", "))} (나머지 가중치로 계산)</div>` : ""}
  </div>`).join("");

// 대본 태그 판정 (출처: 팀원 Cue 데모의 대사별 결과)
const sc = r.script || { results: [], plans: 0, invalid: [] };
const scriptCard = `
  <h2>대본 태그 실행</h2>
  <div class="card">
    ${sc.results.length ? `<table class="small"><tr><th>대사</th><th>계획</th><th>판정</th><th>실제</th><th>근거</th></tr>
      ${sc.results.map((x) => {
        const [label, kind] = STATUS[x.status] || [x.status, "info"];
        const at = x.event ? x.event.start : x.match?.start;
        return `<tr ${at != null ? `data-t="${at}" style="cursor:pointer"` : ""}><td>${esc(x.text)}</td><td><span class="pill info">${esc(GESTURES[x.gesture])}</span></td>
          <td><span class="pill ${kind}">${label}</span></td>
          <td class="num">${x.match ? `말함 ${fmtT(x.match.start)}` : "–"}${x.event ? `<br>동작 ${fmtT(x.event.start)}` : ""}</td>
          <td class="muted">${esc(x.reason)}${x.coverage != null ? ` (보임 ${Math.round(x.coverage * 100)}%)` : ""}</td></tr>`;
      }).join("")}</table>
      <div class="small muted" style="margin-top:6px">허용 구간: 대사 시작 1초 전 ~ 대사 끝 0.7초 뒤. 팔·손이 80% 넘게 보인 구간에서만 '안 함'으로 판정합니다.</div>`
    : `<div class="muted small">${sc.plans ? "대본에 동작 태그가 없습니다." : "이 리허설에는 대본을 넣지 않았습니다."} 아래에 대본을 넣고 다시 판정할 수 있습니다 (전사·코칭은 다시 하지 않아 몇 초면 끝남).</div>`}
    ${sc.invalid?.length ? `<div class="small" style="margin-top:6px">⚠ 모르는 태그라 무시한 줄: ${sc.invalid.map(esc).join(" / ")}</div>` : ""}
    <details style="margin-top:10px"><summary class="small" style="cursor:pointer">대본 고쳐서 다시 판정</summary>
      <textarea id="scriptEdit" style="width:100%;min-height:120px;margin-top:6px;box-sizing:border-box;background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:8px"></textarea>
      <button id="rejudge" style="margin-top:6px">다시 판정</button> <span id="rejudgeMsg" class="small muted"></span>
    </details>
  </div>`;

const gev = r.events?.gesture_types || [];
const faceCard = r.face ? `<div class="card"><b>얼굴 계수 평균</b> <span class="muted small">(얼굴이 보인 프레임만 · 보인 비율 ${Math.round(r.face.observed_ratio * 100)}%)</span>
  <table class="small" style="margin-top:6px">${FACE_COEFFICIENTS.map(([k, label]) => `<tr><td>${label}</td><td class="num">${r.face.mean[k]?.toFixed(2) ?? "–"}</td></tr>`).join("")}</table>
  <div class="small muted" style="margin-top:4px">표정 계수는 감정이나 자신감 점수가 아닙니다. 참고용입니다.</div></div>` : "";

// 발표 상황 (고른 것만 기준에 더해짐, 리포트에서 바꿔 다시 채점 가능)
const CTX = Object.entries(rubric.contexts || {}).filter(([k]) => !k.startsWith("_"));
const ctxNow = r.context || [];
const contextCard = CTX.length ? `<div class="card" style="margin-top:14px">
  <b>발표 상황</b> <span class="muted small">${ctxNow.length ? "고른 상황의 기준을 더해 채점했습니다" : "고르지 않아 일반 기준으로 채점했습니다"}</span>
  <div style="display:flex;flex-wrap:wrap;align-items:center;margin-top:6px;gap:14px">${CTX.map(([k, c]) => `<label class="small"><input type="checkbox" class="ctxEdit" value="${k}" ${ctxNow.includes(k) ? "checked" : ""}> ${esc(c.label)}</label>`).join("")}
    <button id="reCtx" class="small">이 상황으로 다시 채점</button> <span id="reCtxMsg" class="small muted"></span></div>
  <div class="small muted" style="margin-top:4px">녹화·전사는 다시 하지 않습니다. 새 구성 체크가 생기면 그것만 LLM에 물어 20초 안팎 걸립니다.</div>
</div>` : "";

// ── v0.5 칸들 ──
const ratings = await (await fetch(`/api/reports/${id}/ratings`)).json();
const pillS = { "달성": "good", "나아짐": "info", "그대로": "bad", "확인 불가": "warn" };
// 내 말버릇(구현기록 74): 점수에 안 들어감. 시각 칩을 누르면 그 순간부터 재생(evChips와 같은 .ev 표시)
const H = r.habits;
const tChips = (ts) => (ts || []).map((t) => `<span class="ev" data-t="${t}" title="이 순간부터 재생">${fmtT(t)}</span>`).join("");
const habitRows = H ? [
  ...(H.openers || []).map((o) => `<div class="finding"><span>문장을 <b>"${esc(o.word)}"</b>로 시작 ${o.count}번 <span class="muted small">(문장의 ${Math.round(o.share * 100)}%${H.script_used ? `, 대본에는 ${o.script_count}번` : ""})</span><br>${tChips(o.times)}</span></div>`),
  ...(H.endings?.hedge?.flag ? [`<div class="finding"><span>말끝 <b>"~것 같습니다"</b> ${H.endings.hedge.count}번 <span class="muted small">— 자신 없어 보일 수 있어요${H.script_used ? `, 대본에는 ${H.endings.hedge.script_count}번` : ""}</span><br>${tChips(H.endings.hedge.times)}</span></div>`] : []),
  ...(H.phrases || []).map((p) => `<div class="finding"><span>자주 쓴 말 <b>"${esc(p.text.replace(/ /g, ""))}"</b> ${p.count}번 <span class="muted small">(분당 ${p.per_min}번${H.script_used ? `, 대본에는 ${p.script_count}번` : ""})</span><br>${tChips(p.times)}</span></div>`),
  ...((H.repeats || []).length ? [`<div class="finding"><span>같은 말 두 번 ${H.repeats.length}번 <span class="muted small">(${[...new Set(H.repeats.map((x) => x.word))].map(esc).join(", ")})</span><br>${tChips(H.repeats.map((x) => x.t))}</span></div>`] : []),
] : [];
const habitsCard = H ? `<div class="card" style="margin-top:20px"><b>내 말버릇</b> <span class="muted small">— 점수에는 안 들어갑니다. 버릇이 다 나쁜 건 아니에요. 고치고 싶은 것만 골라 보세요</span>
  ${habitRows.join("") || `<div class="muted small" style="margin-top:6px">눈에 띄는 말버릇이 없어요${H.script_used ? " (대본에 없는 말 기준)" : " (대본이 없어 알려진 말버릇 낱말만 봤어요)"}</div>`}
  <div class="muted small" style="margin-top:6px">말끝: "~니다" ${H.endings?.nida ?? 0} · "~요" ${H.endings?.yo ?? 0} · 그 밖 ${H.endings?.other ?? 0}${H.method === "words" ? " · 형태소 분석을 못 해 띄어쓰기 낱말로 셈" : ""}</div></div>` : "";

// 청중에게 어떻게 보일 수 있나(구현기록 78): 30초 구간 인상과 근거 행동. 속마음 추정이 아니고 점수에 안 들어감
const IM = r.impressions;
const imWins = (IM?.windows || []).filter((w) => w.impressions.some((i) => i.kind === "caution"));
const imCard = IM ? `<div class="card" style="margin-top:20px"><b>청중에게 어떻게 보일 수 있나</b> <span class="muted small">— 30초 구간마다 행동으로 본 인상. 속마음이 아니라 보는 사람이 받을 수 있는 느낌이고, 점수에는 안 들어갑니다</span>
  <div style="margin-top:6px">${(IM.summary || []).map((s) => `<span class="pill ${s.kind === "good" ? "good" : "warn"}">${esc(s.label)} ${s.count}구간</span>`).join(" ") || '<span class="muted small">두드러진 인상이 없어요</span>'}</div>
  ${imWins.map((w) => `<div class="finding" data-t="${w.start}"><span class="t">${fmtT(w.start)}–${fmtT(w.end)}</span><span>${w.impressions.filter((i) => i.kind === "caution").map((i) => `<b>${esc(i.label)}</b>${i.weak ? ' <span class="muted small">(근거 약함)</span>' : ""} <span class="muted small">— ${i.cues.map((c) => esc(c.text)).join(", ")}</span>`).join("<br>")}</span></div>`).join("")}
  <div class="muted small" style="margin-top:6px">근거 연구: ${[...new Set((IM.windows || []).flatMap((w) => w.impressions.map((i) => i.basis)))].map(esc).join(" · ") || "-"}</div></div>` : "";

const goalResults = (r.goal_results || []).length ? `<div class="card" style="margin-top:14px"><b>지난 회차 목표</b>
  <span class="muted small">— ${r.goal_results.filter((g) => g.status === "달성").length}/${r.goal_results.length} 달성</span>
  ${r.goal_results.map((g) => `<div style="margin-top:6px"><span class="pill ${pillS[g.status]}">${g.status}</span> ${esc(g.goal.text)} <span class="muted small">${esc(g.now)}</span></div>`).join("")}</div>` : "";
const nextGoals = (r.goals || []).length ? `<div class="card" style="margin-top:14px"><b>다음 리허설 목표</b> <span class="muted small">— 다음 회차 리포트 맨 위에서 달성 여부를 보여 줍니다</span>
  <ol style="margin:6px 0 0;padding-left:20px">${r.goals.map((g) => `<li>${esc(g.text)}</li>`).join("")}</ol></div>` : "";

const voteNote = (c) => (c.unstable ? ` <span class="pill warn" title="판정 ${c.votes.map((v) => (v ? "O" : "X")).join("")}">판단 흔들림 ${c.votes.filter(Boolean).length}/${c.votes.length}</span>` : "");
const messagesCard = M ? `<div class="card" style="margin-top:14px"><b>꼭 전달할 메시지</b> <span class="pill ${M.delivered === M.total ? "good" : "bad"}">${M.delivered}/${M.total} 전달</span>
  <span class="muted small">— LLM이 인용을 내고 코드가 전사문에서 확인한 것만 "전달함". ${r.models.llm_votes || 1}번 물어 다수결</span>
  <table class="small" style="margin-top:6px"><tr><th></th><th>메시지</th><th>판정</th><th>말한 곳</th></tr>
  ${M.checks.map((c) => `<tr ${c.t != null ? `data-t="${c.t}" style="cursor:pointer"` : ""}><td><b>${c.id}</b></td><td>${esc(c.text)}</td>
    <td><span class="pill ${c.pass ? "good" : "bad"}">${c.pass ? "전달함" : "빠뜨림"}</span>${voteNote(c)}</td>
    <td class="muted">${c.pass ? `${fmtT(c.t)} “${esc(c.quote)}”` : esc(c.rejected || c.reason)}</td></tr>`).join("")}</table></div>` : "";

const T = r.time;
const timeCard = T ? `<div class="card" style="margin-top:14px"><b>시간</b> <span class="pill ${T.over_sec > 0 ? "bad" : "good"}">${T.over_sec > 0 ? `${fmtT(T.over_sec)} 초과` : `${fmtT(T.left_sec)} 남김`}</span>
  <span class="muted small">제한 ${fmtT(T.limit_sec)} · 실제 ${fmtT(r.duration)}</span>
  <div style="position:relative;height:26px;margin-top:8px;border-radius:6px;background:var(--bg);border:1px solid var(--line)">
    <div style="position:absolute;left:0;top:0;bottom:0;width:${Math.min(100, (r.duration / T.limit_sec) * 100)}%;background:${T.over_sec > 0 ? "var(--bad-soft)" : "var(--good-soft)"};border-radius:6px"></div>
    ${T.messages_at.map((m) => `<span data-t="${m.t}" title="${m.id} ${fmtT(m.t)}" style="position:absolute;top:3px;left:${Math.min(98, (m.t / T.limit_sec) * 100)}%;font-size:12px;font-weight:700;cursor:pointer">${m.id}</span>`).join("")}
  </div><div class="small muted" style="margin-top:4px">막대 = 제한 시간. 위의 M1, M2… = 메시지를 처음 말한 시각</div></div>` : "";

const RS = r.restarts;
const restartCard = RS && RS.list.length ? `<div class="card" style="margin-top:14px"><b>"잠깐, 다시" 구간</b> <span class="muted small">— ${RS.list.length}곳 · 다시 시작한 곳을 전사문에서 찾았습니다</span>
  ${RS.list.map((x) => `<div class="finding" data-t="${x.start}"><span class="t">${fmtT(x.start)}–${fmtT(x.end)}</span><span class="small">${esc(x.reason)}</span></div>`).join("")}
  <label class="small" style="display:block;margin-top:8px"><input type="checkbox" id="exRs" ${RS.excluded ? "checked" : ""}> 이 구간의 머뭇거림·군말을 점수에서 빼기
  ${RS.excluded ? `<span class="muted">(뺀 것: 군말 ${RS.removed.fillers}개, 긴 멈춤 ${RS.removed.hesitations}개, ${RS.removed.seconds}초)</span>` : ""}</label>
  <span id="exMsg" class="small muted"></span></div>` : "";

const X = r.crosscheck;
const crossCard = X ? `<div class="card" style="margin-top:14px"><b>말한 숫자 vs 제안서·RFP</b>
  <span class="muted small">— 같은 항목으로 보이는 숫자 ${X.matched}곳 일치${X.mismatches.length ? `, <b>${X.mismatches.length}곳 다름</b>` : ""}. 규칙으로 짝지었으니 두 문장을 직접 확인하세요</span>
  ${X.mismatches.map((m) => `<div class="finding" data-t="${m.t}"><span class="t">${fmtT(m.t)}</span><span><span class="pill ${m.kind === "틀림" ? "bad" : "warn"}">${m.kind}</span>
    말함 <b>${esc(m.said)}</b> · ${m.source} <b>${esc(m.doc_frag)}</b><div class="small muted">발표: “${esc(m.sentence)}”<br>${m.source}: “${esc(m.doc)}”</div></span></div>`).join("") || '<div class="small muted" style="margin-top:6px">다른 숫자 없음</div>'}
  <div class="small muted" style="margin-top:6px">${X.ours ? "우리 문서(" + esc(X.ours) + ")" : "제안서"}와 다름 = 우리 문서와 말이 다름(실수). RFP와 다름 = 발주처 요구와 다름(질문이 나올 수 있으니 근거 준비).</div></div>` : "";

const TM = r.terms;
const termCard = TM ? `<div class="card" style="margin-top:14px"><b>공식 용어</b> <span class="muted small">— RFP 용어를 그대로 썼는지, 같은 대상을 다른 이름으로 불렀는지</span>
  ${TM.terms.map((t) => `<div style="margin-top:6px"><span class="pill info">${esc(t.term)}</span> ${t.used ? "그대로 씀" : t.status === "판정 불가 — 사람 확인" ? "판정 보류 · 사람 확인" : '<span class="pill warn">한 번도 안 씀</span>'}
    ${t.variants.map((v) => `<span class="finding" data-t="${v.t}" style="display:inline;border:0;padding:0 4px"> · <b>${esc(v.name)}</b> <span class="muted small">${fmtT(v.t)}</span></span>`).join("")}</div>`).join("")}</div>` : "";

// 검수 가능한 0.1초 단위로 표시한다. 탐색 링크는 원래 초 값을 사용한다.
const slideTime = (s) => `${fmtT(s)}.${Math.round(s * 10) % 10}`;
const SL = r.slides;
const slideEst = SL && SL.some((x) => x.estimated);
const slideSpeech = SL?.some((x) => x.word_count != null);
const slideSkip = SL ? SL.filter((x) => x.skipped) : [];
const totals = r.slide_totals || [];
const slideLabel = (x) => x.page == null ? `화면 ${x.slide_id}` : `${x.page}장`;
const firstVisits = new Map(totals.map((x) => [x.slide_id, x.visits[0]]));
function visitLabel(x) {
  if (firstVisits.has(x.slide_id)) {
    return `${slideLabel(x)} · ${x.visit === firstVisits.get(x.slide_id) ? "첫 발표" : "재방문"} (구간 ${x.visit})`;
  }
  if (!x.visit) return x.n;
  return x.page == null ? `구간 ${x.visit}` : `${x.page}장 · 구간 ${x.visit}`;
}
const sentenceStarts = new Set(r.transcript.map((s) => s.start));
function transcriptRow(slide, i) {
  const lines = visitSentences(slide, r.words, r.transcript, sentenceStarts);
  const content = lines.map((line) => {
    const time = slideTime(Math.round(line.start * 10) / 10);
    return `<button type="button" class="visit-sentence" data-sentence-start="${line.start}" ${r.media_deleted ? "disabled" : ""}>
      <span class="num">${time}</span> <span>${esc(line.text)}</span></button>`;
  }).join("");
  return `<tr id="visit-transcript-${i}" hidden><td colspan="${6 + (slideSpeech ? 4 : 0) + (slideEst ? 1 : 0)}">
    <b>이 구간에서 한 말</b>
    ${content || '<p class="muted">이 구간에 표시할 전사문이 없습니다.</p>'}
    ${content && r.media_deleted ? '<p class="muted">영상 보관 기간이 끝나 전사문만 볼 수 있습니다.</p>' : ""}
    <span class="muted" role="status"></span></td></tr>`;
}
const slideCard = SL ? `<div class="card" style="margin-top:14px"><b>슬라이드별 시간</b>
  ${SL.some((x) => x.source === "video") ? '<span class="muted small">영상 화면 전환 기준</span>' : ""}
  ${totals.length ? `<h3>고유 슬라이드 ${totals.length}장 · 발표 구간 ${SL.length}개</h3>
    ${totals.some((x) => x.page == null) ? '<p class="small muted">화면 번호는 영상에서 처음 등장한 순서입니다.</p>' : ""}
    <table class="small"><tr><th>슬라이드</th><th>발표 구간</th><th>총 발표시간</th><th>총 어절</th><th>총 음절</th><th>총 발화 시간</th><th>말빠르기 (음절/분)</th></tr>
    ${totals.map((x) => `<tr><td>${slideLabel(x)}</td><td>${x.visits.join(", ")}</td><td>${x.dur}초</td><td>${x.word_count}</td><td>${x.syllable_count}</td><td>${x.speech_sec}초</td><td>${x.spm ?? "–"}</td></tr>`).join("")}</table>
    <h3>발표 구간별 기록</h3>` : ""}
  ${slideEst ? '<span class="muted small">— 넘긴 시각 기록이 없어 스크립트의 [슬라이드 N] 대사를 처음 말한 시각으로 추정</span>' : ""}
  ${slideSkip.length ? `<div style="margin-top:6px"><span class="pill bad">말하지 않은 슬라이드 ${slideSkip.map((x) => x.n).join(", ")}</span> <span class="muted small">스크립트의 그 슬라이드 대사를 하나도 찾지 못함 (빠뜨렸거나 크게 바꿔 말함)</span></div>` : ""}
  <table class="small" style="margin-top:6px"><tr><th>#</th><th>제목</th><th>시작–끝</th><th>화면 표시 시간</th>${slideSpeech ? "<th>어절</th><th>음절</th><th>발화 시간</th><th>말빠르기 (음절/분)</th>" : ""}${slideEst ? "<th>대사</th>" : ""}<th>전달한 메시지</th><th>고칠 점</th></tr>
  ${SL.map((x, i) => x.skipped
    ? `<tr><td>${x.n}</td><td>${esc(x.title)}</td><td colspan="${slideSpeech ? 6 : 2}"><span class="pill bad">말하지 않음</span></td>${slideEst ? `<td class="num">0/${x.lines}</td>` : ""}<td>–</td><td></td></tr>`
    : `<tr class="visit-row"><td><button type="button" class="visit-toggle" aria-expanded="false" aria-controls="visit-transcript-${i}">${visitLabel(x)}</button></td><td>${esc(x.title)}</td><td class="num"><button type="button" data-t="${x.start}" title="구간 시작부터 재생">${slideTime(x.start)}–${slideTime(x.end)}</button></td><td class="num">${slideTime(x.dur)}</td>
    ${slideSpeech ? `<td>${x.word_count ?? "–"}</td><td>${x.syllable_count ?? "–"}</td><td>${x.speech_sec ?? "–"}초</td><td>${x.spm ?? "–"}</td>` : ""}
    ${slideEst ? `<td class="num">${x.spoken}/${x.lines}</td>` : ""}<td>${x.messages.join(", ") || "–"}</td><td class="num">${x.improve || ""}</td></tr>${transcriptRow(x, i)}`).join("")}</table></div>` : "";

// 전문가(팀원) 채점 vs AI (기능 4 뒷부분)
let expertCard = "";
if (ratings.length) {
  const rows = Object.entries(r.items).map(([k, it]) => {
    const hs = ratings.map((x) => x.scores[k]).filter((v) => v != null);
    if (!hs.length || it.score == null) return "";
    const h = hs.reduce((a, b) => a + b, 0) / hs.length, d = it.score - h;
    const why = ratings.map((x) => x.reasons?.[k]).filter(Boolean).join(" / ");
    return `<tr><td>${esc(it.label)}</td><td class="num">${it.score}</td><td class="num">${h.toFixed(1)} <span class="muted">(${hs.join(", ")})</span></td>
      <td>${Math.abs(d) >= 1 ? `<span class="pill bad">${d > 0 ? "AI가 후함" : "AI가 박함"} ${d > 0 ? "+" : ""}${d.toFixed(1)}</span>` : '<span class="pill good">1점 이내</span>'}</td><td class="muted">${esc(why)}</td></tr>`;
  }).join("");
  const notes = ratings.flatMap((x) => (x.notes || []).map((n) => ({ ...n, rater: x.rater })));
  expertCard = `<div class="card" style="margin-top:14px"><b>전문가(팀원) 채점 vs AI</b> <span class="muted small">— 채점 ${ratings.length}건. 1점 이상 다른 항목은 다음 회차 코칭에 반영됩니다</span>
    <table class="small" style="margin-top:6px"><tr><th>항목</th><th>AI</th><th>전문가 평균</th><th>차이</th><th>전문가 이유</th></tr>${rows}</table>
    ${notes.map((n) => `<div class="finding" data-t="${n.t}"><span class="t">${fmtT(n.t)}</span><span class="small"><span class="pill ${n.tag === "good" ? "good" : "bad"}">${n.tag === "good" ? "잘함" : "고칠 점"}</span> ${esc(n.text)} <span class="muted">— ${esc(n.rater)}</span></span></div>`).join("")}</div>`;
}
const followCard = (r.expert_followup || []).length ? `<div class="card" style="margin-top:14px"><b>지난 회차 전문가 의견 반영</b> <span class="muted small">— 지난 회차 채점에서 AI와 다르게 본 항목은 측정값을, 시점 메모는 그 부분의 문장을 지난번과 비교했습니다 (코드 판정). 나아졌는지는 다시 채점해서 확인하세요</span>
  ${r.expert_followup.map((f) => `<div style="margin-top:6px"><span class="pill ${pillS[f.status] || "warn"}">${esc(f.status)}</span> ${esc(f.note)}<div class="small muted">${esc(f.reason)}</div></div>`).join("")}</div>` : "";

const deleted = r.media_deleted ? `<div class="card" style="margin-top:14px">영상이 지워졌습니다 (${esc(r.media_deleted.at.replace("T", " ").slice(0, 16))}, ${esc(r.media_deleted.why)}). 점수·전사문·그래프는 남아 있습니다.</div>` : "";
const tools = `<div class="row small" style="margin-top:10px">
  ${r.prev_id ? `<a class="btn" href="compare.html?a=${r.prev_id}&b=${id}">지난 회차와 나란히 보기</a>` : ""}
  ${r.project_id ? `<a class="btn" href="qa.html?project=${r.project_id}">이 발표로 질의응답 연습</a><a class="btn" href="project.html?id=${r.project_id}">발표 건</a>` : ""}
  ${r.media_deleted ? "" : '<button id="delMedia">영상만 지우기</button>'}<button id="delAll">이 리허설 지우기</button></div>`;

const isVideo = !r.sample && !/\.(wav|mp3|m4a)$/i.test(r.media || "");
const fillers = new Set((r.words || []).filter((w) => /^(음|어|아|에|으|흠)[,.]?$/.test(w.word.trim())).map((w) => w.start));

app.innerHTML = `
  <div class="head">
    <div>
      <div class="muted small">${r.created.replace("T", " ").slice(0, 16)} · ${fmtT(r.duration)} · 기준표 v${esc(r.rubric_version)} ${r.sample ? '· <span class="pill warn">예시 데이터: 음성은 TTS, 모션은 합성</span>' : ""}</div>
      <h1>${esc(r.title)}</h1>
      <div class="muted small">감지: ${esc(r.models.vision)} · 전사: ${esc(r.models.stt)} · 코칭: ${esc(r.models.llm || "LLM 없음(규칙만)")}</div>
    </div>
    <div class="total"><div class="muted small">종합</div><div class="n">${r.total ?? "–"}</div><div class="muted small">${Object.values(r.items).filter((it) => it.in_total !== false).length}개 항목 평균 / 5</div></div>
  </div>
  ${r.warnings.length ? `<div class="card" style="margin-top:14px;border-color:var(--warn)">${r.warnings.map((w) => `<div class="small">⚠ ${esc(w)}</div>`).join("")}</div>` : ""}
  ${tools}
  ${deleted}
  ${goalResults}
  ${contextCard}
  ${compare}
  ${r.summary ? `<div class="card" style="margin-top:14px"><b>종합 평가</b><p style="margin:6px 0 0">${esc(r.summary)}</p></div>` : ""}
  ${messagesCard}
  ${timeCard}
  ${followCard}
  ${nextGoals}

  <h2>항목별 점수와 근거</h2>
  <div class="grid g2">${itemCards}</div>

  <h2>시간축</h2>
  <div class="player">
    <div class="sticky">
      ${r.media_deleted ? '<audio id="media"></audio><div class="card small muted">영상이 지워져 재생할 수 없습니다</div>' : isVideo ? `<video id="media" src="/api/media/${id}" controls playsinline></video>` : `<audio id="media" src="/api/media/${id}" controls></audio>`}
      <div class="small muted" style="margin-top:6px">그래프나 구간을 누르면 그 시점부터 재생됩니다. 빨간 띠 = 고칠 구간(10초 단위), 초록 띠 = 잘한 구간. 띠 아래 진한 표시와 구간 밑 시각 = 실제로 일어난 정확한 시각(누르면 그 순간부터).</div>
      <div class="card" style="margin-top:12px;max-height:420px;overflow:auto">
        <b>구간별 잘한 점 · 고칠 점</b>
        ${r.findings.map((f) => `<div class="finding" data-t="${f.start}">
          <span class="t">${fmtT(f.start)}–${fmtT(f.end)}</span>
          <span><span class="pill ${f.type === "good" ? "good" : f.type === "hold" ? "warn" : "bad"}">${f.type === "good" ? "✓ 잘한 점" : f.type === "hold" ? "? 판단 보류" : "! 고칠 점"}</span>
          <span class="muted small">${esc(ITEM_LABEL[f.item])}</span><br>${esc(f.text)}${evChips(f)}</span></div>`).join("") || '<div class="muted small">없음</div>'}
      </div>
    </div>
    <div id="charts"></div>
  </div>

  <div class="grid g2" style="margin-top:20px">
    <div class="card"><b>예상 질문</b> <span class="muted small">— 발표 전략의 위험한 곳, 빠뜨린 메시지, RFP와 다르게 말한 숫자를 재료로 만듭니다</span>
      ${(r.questions || []).map((q, i) => `<div style="margin-top:8px"><b>Q${i + 1}.</b> ${q.stance ? `<span class="pill stance-${esc(q.stance)}">${esc(q.stance)}</span> <span class="muted small">${esc(q.perspective)}</span> ` : ""}${esc(q.q)}
        <div class="muted small">답변 방향: ${esc(q.direction)}${q.basis ? ` · 근거: ${esc(q.basis)}` : ""}</div></div>`).join("") || '<div class="muted small">LLM 단계가 꺼져 있어 없음</div>'}
      ${r.project_id ? `<div style="margin-top:10px"><a href="qa.html?project=${r.project_id}">이 질문들처럼 실시간으로 답해 보기 →</a></div>` : ""}
    </div>
    <div class="card"><b>리허설 중 뜬 알림</b> <span class="muted small">(실시간 규칙 · rubric.json realtime)</span>
      ${(r.live_alerts || []).map((a) => `<div class="finding" data-t="${a.t}"><span class="t">${fmtT(a.t)}</span><span>${esc(a.message)} <span class="muted small">${esc(a.id)}=${a.value}</span></span></div>`).join("") || `<div class="muted small" style="margin-top:6px">없음${r.sample ? " (예시 데이터는 실시간 단계를 거치지 않음)" : (r.warnings || []).some((w) => w.startsWith("영상 파일 빠른 분석")) ? " (영상 파일 올리기는 실시간 알림 없이 분석함)" : ""}</div>`}
    </div>
  </div>

  ${imCard}
  ${habitsCard}
  ${restartCard}
  ${crossCard}
  ${termCard}
  ${slideCard}
  ${expertCard}
  ${scriptCard}
  ${faceCard ? `<div class="grid g2" style="margin-top:20px">${faceCard}<div></div></div>` : ""}

  <h2>전사문</h2>
  <div class="card">
    <div class="small" style="margin-bottom:8px">
      <a href="/api/reports/${id}/srt" download>SRT 자막 내려받기</a> ·
      <label style="cursor:pointer;text-decoration:underline">고친 SRT 올려서 다시 분석<input type="file" id="srtFile" accept=".srt,text/plain" hidden></label>
      <span class="muted">— 받아쓰기가 틀린 곳을 고쳐 올리면 그 자막으로 점수를 다시 냅니다</span> <span id="srtMsg" class="small"></span>
    </div>
    ${r.transcript.map((s) => `<div class="sent" data-t="${s.start}"><span class="t">${fmtT(s.start)}</span>${
      (r.words || []).filter((w) => w.start >= s.start && w.end <= s.end + 0.01).map((w) => fillers.has(w.start) ? `<mark class="filler">${esc(w.word)}</mark>` : esc(w.word)).join(" ") || esc(s.text)}</div>`).join("")}
    <div class="small muted" style="margin-top:8px">노란 표시 = 군말</div>
  </div>

  <h2>처리 정보</h2>
  <div class="card small">
    처리 시간: 전사 ${r.timing.stt}초${r.timing.llm != null ? ` · LLM ${r.timing.llm}초` : ""} · 전체 ${r.timing.total}초<br>
    LLM 문장 숫자 대조: ${r.number_check.length ? r.number_check.map(esc).join(" / ") : "모든 숫자가 측정값과 일치"}
  </div>
`;

const media = document.getElementById("media");
const seek = (t) => { media.currentTime = Math.max(0, t - 0.5); media.play(); };
// 구간 안의 정확한 시각(.ev)을 누르면 구간 시작이 아니라 그 순간으로 간다(바깥 구간으로 클릭이 번지지 않게)
app.querySelectorAll("[data-t]").forEach((n) => n.addEventListener("click", (e) => { e.stopPropagation(); seek(+n.dataset.t); }));

app.querySelectorAll(".visit-row").forEach((row) => {
  const toggle = row.querySelector(".visit-toggle");
  const details = document.getElementById(toggle.getAttribute("aria-controls"));
  row.addEventListener("click", () => {
    details.hidden = !details.hidden;
    toggle.setAttribute("aria-expanded", String(!details.hidden));
  });
});
app.querySelectorAll("[data-sentence-start]").forEach((button) => {
  button.addEventListener("click", async () => {
    const status = button.parentElement.querySelector('[role="status"]');
    status.textContent = "";
    try {
      media.currentTime = Number(button.dataset.sentenceStart);
      await media.play();
    } catch (error) {
      if (error.name !== "AbortError") status.textContent = "영상을 재생할 수 없습니다. 플레이어에서 원본을 확인해 주세요.";
    }
  });
});

const host = document.getElementById("charts");
const marksFor = (items) => r.findings.filter((f) => items.includes(f.item)).map((f) => ({ start: f.start, end: f.end, kind: f.type, events: f.events }));
const spmPart = rubric.items.speech_rate.parts.find((p) => p.metric === "spm");
const pct = (v) => `${Math.round(v * 100)}%`;
const lanes = [
  { key: "spm", label: "말 속도 (전사문 기준, ±3초)", unit: "음절/분", band: spmPart.ideal, marks: marksFor(["speech_rate"]), note: `초록 띠 = 기준 ${spmPart.ideal.join("~")}` },
  { key: "db", label: "목소리 크기", unit: "dBFS", marks: marksFor(["delivery"]), fmt: (v) => Math.round(v) },
  { key: "pitch", label: "목소리 높낮이", unit: "Hz", fmt: (v) => Math.round(v) },
  { key: "gaze", label: "청중 응시 비율 (1초 단위)", domain: [0, 1], fmt: pct, marks: marksFor(["confidence"]) },
  { key: "gesture", label: "손짓한 시간 비율 (1초 단위)", domain: [0, 1], fmt: pct, marks: marksFor(["tone_manner"]) },
  { key: "smile", label: "미소 정도", domain: [0, 1], fmt: (v) => v.toFixed(1) },
];
const charts = [];
for (const ln of lanes) {
  const y = r.series[ln.key];
  if (!y || !y.some((v) => v != null)) continue;
  const box = document.createElement("div");
  box.innerHTML = `<div class="lane-title"><span>${ln.label}</span><span class="muted">${ln.note || ln.unit || ""}</span></div>`;
  const c = document.createElement("div");
  box.appendChild(c);
  host.appendChild(box);
  charts.push(timeChart(c, { ...ln, y, duration: r.duration, onSeek: seek, height: 100 }));
}
// 제스처 종류별 구간 (손 들기·양손 펼치기·팔 뻗기·손바닥 펼침·검지 들기)
if (gev.length) {
  const types = [...new Set(gev.map((e) => e.type))];
  const box = document.createElement("div");
  box.innerHTML = `<div class="lane-title"><span>제스처 종류</span><span class="muted">${types.map((t) => `${GESTURES[t]} ${gev.filter((e) => e.type === t).length}회`).join(" · ")}</span></div>` +
    types.map((t) => `<div style="position:relative;height:18px;margin-left:${(44 / 760) * 100}%;margin-right:${(10 / 760) * 100}%;border-bottom:1px solid var(--line)">
      <span class="small muted" style="position:absolute;right:100%;padding-right:4px;white-space:nowrap;font-size:11px">${GESTURES[t]}</span>
      ${gev.filter((e) => e.type === t).map((e) => `<span data-t="${e.start}" title="${fmtT(e.start)} ${GESTURES[t]}" style="position:absolute;top:3px;height:12px;border-radius:3px;background:var(--s1);cursor:pointer;left:${(e.start / r.duration) * 100}%;width:max(3px,${((e.end - e.start) / r.duration) * 100}%)"></span>`).join("")}</div>`).join("");
  host.appendChild(box);
  box.querySelectorAll("[data-t]").forEach((n) => n.addEventListener("click", () => seek(+n.dataset.t)));
}
// 슬라이드 넘김 위치
if ((r.slides || []).length > 1) {
  const box = document.createElement("div");
  box.innerHTML = `<div class="lane-title"><span>슬라이드</span></div>` +
    `<div style="position:relative;height:22px;margin-left:${(44 / 760) * 100}%;margin-right:${(10 / 760) * 100}%;border-bottom:1px solid var(--line)">` +
    r.slides.filter((x) => x.start != null).map((x) => `<span title="${visitLabel(x)} · ${fmtT(x.start)}" data-t="${x.start}" style="position:absolute;left:${(x.start / r.duration) * 100}%;font-size:11px;cursor:pointer;border-left:2px solid var(--s5);padding-left:2px">${x.page ?? x.slide_id ?? x.n}</span>`).join("") + "</div>";
  host.appendChild(box);
  box.querySelectorAll("[data-t]").forEach((n) => n.addEventListener("click", () => seek(+n.dataset.t)));
}
// 실시간 알림 위치 표시
if ((r.live_alerts || []).length) {
  const box = document.createElement("div");
  box.innerHTML = `<div class="lane-title"><span>실시간 알림</span></div>` +
    `<div style="position:relative;height:22px;margin-left:${(44 / 760) * 100}%;margin-right:${(10 / 760) * 100}%;border-bottom:1px solid var(--line)">` +
    r.live_alerts.map((a) => `<span title="${fmtT(a.t)} ${esc(a.message)}" data-t="${a.t}" style="position:absolute;left:${(a.t / r.duration) * 100}%;transform:translateX(-50%);cursor:pointer">▼</span>`).join("") + "</div>";
  host.appendChild(box);
  box.querySelectorAll("[data-t]").forEach((n) => n.addEventListener("click", () => seek(+n.dataset.t)));
}
media.addEventListener("timeupdate", () => charts.forEach((c) => c.playhead(media.currentTime)));

// 대본 다시 판정
fetch(`/api/reports/${id}/script`).then((x) => x.json()).then((x) => (document.getElementById("scriptEdit").value = x.script || ""));
document.getElementById("rejudge").onclick = async () => {
  const msg = document.getElementById("rejudgeMsg");
  msg.textContent = "판정 중…";
  const res = await fetch(`/api/reports/${id}/script`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ script: document.getElementById("scriptEdit").value }) });
  if (!res.ok) return (msg.textContent = "실패: " + (await res.json()).detail);
  location.reload();
};
document.getElementById("reCtx")?.addEventListener("click", async () => {
  const msg = document.getElementById("reCtxMsg");
  msg.textContent = "채점 중…";
  const context = [...document.querySelectorAll(".ctxEdit:checked")].map((c) => c.value);
  const res = await fetch(`/api/reports/${id}/script`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ context }) });
  if (!res.ok) return (msg.textContent = "실패: " + (await res.json()).detail);
  location.reload();
});
// 고친 SRT로 다시 분석
document.getElementById("srtFile").onchange = async (e) => {
  const f = e.target.files[0], msg = document.getElementById("srtMsg");
  if (!f) return;
  const res = await fetch(`/api/reports/${id}/srt`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ srt: await f.text() }) });
  if (!res.ok) return (msg.textContent = "실패: " + (await res.json()).detail);
  for (;;) {
    const j = await (await fetch(`/api/jobs/${id}`)).json();
    msg.textContent = `다시 분석 중: ${j.step}`;
    if (j.status === "done") return location.reload();
    if (j.status === "error") return (msg.textContent = "실패: " + j.step);
    await new Promise((r) => setTimeout(r, 1500));
  }
};

// 다시 하기 구간 처리 바꾸기
document.getElementById("exRs")?.addEventListener("change", async (e) => {
  document.getElementById("exMsg").textContent = "다시 채점 중…";
  const res = await fetch(`/api/reports/${id}/script`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ exclude_restarts: e.target.checked }) });
  if (!res.ok) return (document.getElementById("exMsg").textContent = "실패: " + (await res.json()).detail);
  location.reload();
});
// 지우기 (촬영 동의·보관·삭제)
document.getElementById("delMedia")?.addEventListener("click", async () => {
  if (!confirm("이 리허설의 영상을 지울까요? 점수·전사문·그래프는 남습니다.")) return;
  await fetch(`/api/reports/${id}/media`, { method: "DELETE" });
  location.reload();
});
document.getElementById("delAll").addEventListener("click", async () => {
  if (!confirm("이 리허설을 통째로 지울까요? 영상·리포트·채점이 모두 지워지고 되돌릴 수 없습니다.")) return;
  const res = await fetch(`/api/reports/${id}`, { method: "DELETE" });
  if (res.ok) location.href = "index.html";
});
