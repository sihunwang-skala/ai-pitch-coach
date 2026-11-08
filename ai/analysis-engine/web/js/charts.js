// 손으로 그리는 SVG 차트. 한 차트 = 한 축 = 한 계열(시간축) 또는 회차 추이(여러 계열 + 범례).
const NS = "http://www.w3.org/2000/svg";
const el = (tag, attrs = {}, parent) => {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  parent?.appendChild(e);
  return e;
};
export const fmtT = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
// 정확한 시각(0.1초까지): 구간 지적의 events에 쓴다 (구현기록 46)
export const fmtP = (s) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, "0")}`;

function niceTicks(lo, hi, n = 3) {
  const step0 = (hi - lo) / n, mag = 10 ** Math.floor(Math.log10(step0 || 1));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= step0) || mag;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(6));
  return out;
}

/**
 * 시간축 선 차트.
 * opts: { y: [...] (1초 간격, null 허용), duration, unit, fmt, band: [lo, hi], domain: [lo, hi],
 *         marks: [{start, end, kind, events?: [{t} | {start, end}]}], onSeek(t), height }
 * events가 있으면 띠 안에 정확한 시각을 진한 선(순간)·진한 막대(구간)로 그린다 (구현기록 46)
 */
export function timeChart(host, opts) {
  const W = 760, H = opts.height || 120, L = 44, R = 10, T = 8, B = 20;
  host.classList.add("chart");
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": opts.label || "" }, host);
  const tip = document.createElement("div");
  tip.className = "tip";
  host.appendChild(tip);
  const ys = opts.y.filter((v) => v != null);
  let [lo, hi] = opts.domain || [Math.min(...ys), Math.max(...ys)];
  if (opts.band) { lo = Math.min(lo, opts.band[0]); hi = Math.max(hi, opts.band[1]); }
  if (!opts.domain) { const pad = (hi - lo) * 0.1 || 1; lo -= pad; hi += pad; }
  const dur = opts.duration;
  const x = (t) => L + ((W - L - R) * t) / dur;
  const y = (v) => T + (H - T - B) * (1 - (v - lo) / (hi - lo));

  for (const m of opts.marks || []) {
    el("rect", { x: x(m.start), y: T, width: Math.max(x(m.end) - x(m.start), 2), height: H - T - B,
      fill: m.kind === "good" ? "var(--good-soft)" : "var(--bad-soft)" }, svg);
  }
  const evLayer = [];  // 정확한 시각 표시는 선 그래프 위에 그린다(아래에서 붙임)
  for (const m of opts.marks || []) {
    const color = m.kind === "good" ? "var(--good)" : m.kind === "hold" ? "var(--warn, #c98a00)" : "var(--bad)";
    for (const e of m.events || []) {
      const a = e.t ?? e.start, b = e.t ?? e.end;
      evLayer.push(["rect", { x: x(a) - (e.t != null ? 1 : 0), y: H - B - 6, width: Math.max(x(b) - x(a), 2), height: 6, fill: color, rx: 1 }]);
    }
  }
  if (opts.band) {
    el("rect", { x: L, y: y(opts.band[1]), width: W - L - R, height: y(opts.band[0]) - y(opts.band[1]), fill: "var(--band)" }, svg);
  }
  for (const v of niceTicks(lo, hi)) {
    el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "var(--line)", "stroke-width": 1 }, svg);
    el("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end" }, svg).textContent = opts.fmt ? opts.fmt(v) : v;
  }
  const step = dur > 240 ? 60 : dur > 90 ? 30 : 10;
  for (let t = 0; t <= dur; t += step) el("text", { x: x(t), y: H - 4, "text-anchor": "middle" }, svg).textContent = fmtT(t);

  let d = "", pen = false;
  opts.y.forEach((v, i) => {
    if (v == null) { pen = false; return; }
    d += `${pen ? "L" : "M"}${x(i + 0.5).toFixed(1)},${y(v).toFixed(1)}`;
    pen = true;
  });
  el("path", { d, fill: "none", stroke: opts.color || "var(--s1)", "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);

  const cross = el("line", { y1: T, y2: H - B, stroke: "var(--ink-3)", "stroke-width": 1, visibility: "hidden" }, svg);
  const dot = el("circle", { r: 4, fill: opts.color || "var(--s1)", stroke: "var(--surface)", "stroke-width": 2, visibility: "hidden" }, svg);
  const play = el("line", { y1: T, y2: H - B, stroke: "var(--ink)", "stroke-width": 1.5, visibility: "hidden" }, svg);
  for (const [tag, attrs] of evLayer) el(tag, attrs, svg);
  const hit = el("rect", { x: L, y: 0, width: W - L - R, height: H, fill: "transparent", style: "cursor:pointer" }, svg);
  const tAt = (ev) => {
    const r = svg.getBoundingClientRect();
    const px = ((ev.clientX - r.left) / r.width) * W;
    return Math.max(0, Math.min(dur, ((px - L) / (W - L - R)) * dur));
  };
  hit.addEventListener("mousemove", (ev) => {
    const t = tAt(ev), i = Math.min(Math.floor(t), opts.y.length - 1), v = opts.y[i];
    cross.setAttribute("x1", x(t)); cross.setAttribute("x2", x(t)); cross.setAttribute("visibility", "visible");
    if (v != null) { dot.setAttribute("cx", x(i + 0.5)); dot.setAttribute("cy", y(v)); dot.setAttribute("visibility", "visible"); }
    else dot.setAttribute("visibility", "hidden");
    tip.style.display = "block";
    tip.innerHTML = `<b>${fmtT(t)}</b> ${v == null ? "측정 없음" : (opts.fmt ? opts.fmt(v) : v) + (opts.unit ? " " + opts.unit : "")}`;
    const r = svg.getBoundingClientRect();
    const left = ev.clientX - r.left;
    tip.style.left = `${Math.min(left + 10, r.width - tip.offsetWidth - 4)}px`;
    tip.style.top = `0px`;
  });
  hit.addEventListener("mouseleave", () => {
    tip.style.display = "none";
    cross.setAttribute("visibility", "hidden");
    dot.setAttribute("visibility", "hidden");
  });
  hit.addEventListener("click", (ev) => opts.onSeek?.(tAt(ev)));
  return {
    playhead(t) {
      play.setAttribute("x1", x(t)); play.setAttribute("x2", x(t)); play.setAttribute("visibility", "visible");
    },
  };
}

/**
 * 회차 추이: series = [{label, color, values:[...]}], xs = 회차 라벨
 */
export function trendChart(host, xs, series, { domain = [1, 5], height = 220 } = {}) {
  const W = 1100, H = height, L = 34, R = 90, T = 10, B = 24;
  host.classList.add("chart");
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "회차별 항목 점수 추이" }, host);
  const tip = document.createElement("div");
  tip.className = "tip";
  host.appendChild(tip);
  const [lo, hi] = domain;
  const x = (i) => (xs.length === 1 ? (L + W - R) / 2 : L + ((W - L - R) * i) / (xs.length - 1));
  const y = (v) => T + (H - T - B) * (1 - (v - lo) / (hi - lo));
  for (let v = lo; v <= hi; v++) {
    el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "var(--line)" }, svg);
    el("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end" }, svg).textContent = v;
  }
  xs.forEach((lab, i) => (el("text", { x: x(i), y: H - 6, "text-anchor": "middle" }, svg).textContent = lab));
  const labels = [];
  for (const s of series) {
    const pts = s.values.map((v, i) => (v == null ? null : [x(i), y(v)]));
    el("path", { d: pts.filter(Boolean).map((p, i) => `${i ? "L" : "M"}${p[0]},${p[1]}`).join(""), fill: "none",
      stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round" }, svg);
    pts.forEach((p) => p && el("circle", { cx: p[0], cy: p[1], r: 4, fill: s.color, stroke: "var(--surface)", "stroke-width": 2 }, svg));
    const last = pts.filter(Boolean).pop();
    if (last) labels.push({ y: last[1], text: s.label, color: s.color });
  }
  // 오른쪽 끝 직접 라벨 (겹치면 아래로 민다)
  labels.sort((a, b) => a.y - b.y);
  let prev = -1e9;
  for (const lb of labels) {
    const yy = Math.max(lb.y, prev + 14);
    prev = yy;
    el("text", { x: W - R + 8, y: yy + 4, style: "fill:var(--ink-2);font-size:12px" }, svg).textContent = lb.text;
  }
  const hit = el("rect", { x: 0, y: 0, width: W, height: H, fill: "transparent" }, svg);
  hit.addEventListener("mousemove", (ev) => {
    const r = svg.getBoundingClientRect();
    const px = ((ev.clientX - r.left) / r.width) * W;
    let i = 0, best = 1e9;
    xs.forEach((_, k) => { const dd = Math.abs(x(k) - px); if (dd < best) { best = dd; i = k; } });
    tip.style.display = "block";
    tip.innerHTML = `<b>${xs[i]}</b><br>` + series.map((s) => `<i style="display:inline-block;width:10px;height:3px;background:${s.color};vertical-align:middle;margin-right:4px"></i>${s.label} ${s.values[i] ?? "–"}`).join("<br>");
    tip.style.left = `${Math.min((x(i) / W) * r.width + 10, r.width - tip.offsetWidth - 4)}px`;
    tip.style.top = "0px";
  });
  hit.addEventListener("mouseleave", () => (tip.style.display = "none"));
}
