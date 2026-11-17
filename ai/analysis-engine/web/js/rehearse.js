import { MotionDetector } from "./detect.js";
import { LiveAudio, AlertEngine } from "./live.js";
import { GESTURES, STATUS, parseScript, evaluateLive, SpeechChunks, spliceLiveWords } from "./gestures.js";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const rubric = await (await fetch("/api/rubric")).json();
$("rv").textContent = rubric.version;
const spmRule = rubric.items.speech_rate.parts.find((p) => p.metric === "spm");
const SPM_MAX = 520;
$("spmOk").style.left = `${(spmRule.ideal[0] / SPM_MAX) * 100}%`;
$("spmOk").style.width = `${((spmRule.ideal[1] - spmRule.ideal[0]) / SPM_MAX) * 100}%`;

const video = $("video"), canvas = $("overlay"), g = canvas.getContext("2d");
let detector = null, file = null, running = false, project = null;

// 발표 건 (꼭 전달할 메시지·제한 시간·RFP). 주소의 ?project=로 미리 고를 수 있다
const info = await (await fetch("/api/llm")).json();
$("keepDays").textContent = info.retention_days > 0 ? info.retention_days : "무기한(자동 삭제 꺼짐)";
const projects = await (await fetch("/api/projects")).json();
$("project").innerHTML += projects.map((x) => `<option value="${x.id}">${esc(x.title)}</option>`).join("");
$("project").onchange = async () => {
  const id = $("project").value;
  project = id ? await (await fetch(`/api/projects/${id}`)).json() : null;
  $("projLink").href = id ? `project.html?id=${id}` : "project.html";
  $("projInfo").innerHTML = project
    ? `꼭 전달할 메시지 ${project.messages.length}개 · 제한 시간 ${project.time_limit_min ? project.time_limit_min + "분" : "없음"}` +
      (project.messages.length ? `<ol style="margin:4px 0 0;padding-left:18px">${project.messages.map((m) => `<li>${esc(m.text)}</li>`).join("")}</ol>` : "")
    : "발표 건을 고르면 꼭 전달할 메시지·제한 시간·RFP를 함께 봅니다.";
  if (project && !$("title").value) $("title").value = project.title;
};
const want = new URLSearchParams(location.search).get("project");
if (want && projects.some((x) => x.id === want)) { $("project").value = want; await $("project").onchange(); }

// 손 모양 인식을 켜고 끄면 모델을 다시 불러온다
async function loadModels() {
  $("start").disabled = true;
  detector?.close();
  detector = new MotionDetector();
  try {
    await detector.init((s) => ($("status").textContent = s), { hands: $("optHands").checked });
    $("start").disabled = false;
    $("start").textContent = "시작";
    $("status").textContent = detector.models.join(" · ");
  } catch (e) { $("status").textContent = "모델을 불러오지 못했습니다: " + e.message; }
}
loadModels();
$("optHands").onchange = () => !running && loadModels();

$("mode").onchange = () => {
  $("screen").classList.toggle("mirror", $("mode").value === "camera");
  if ($("mode").value === "file") $("file").click();
};
$("file").onchange = () => {
  file = $("file").files[0];
  if (!file) return;
  video.srcObject = null;
  video.src = URL.createObjectURL(file);
  $("empty").hidden = true;
  if (!$("title").value) $("title").value = file.name.replace(/\.[^.]+$/, "");
};

// ── 대본 ──
function scriptInfo() {
  const plans = parseScript($("script").value);
  const tags = plans.filter((p) => p.gesture !== "none"), bad = plans.filter((p) => p.invalid);
  $("scriptInfo").textContent = plans.length
    ? `— ${plans.length}줄, 태그 ${tags.length}개${bad.length ? ` · 모르는 태그 ${bad.length}개 (무시됨)` : ""}`
    : "— 넣으면 [손 들기] 같은 태그를 그 대사에서 제때 했는지 봅니다";
}
try { $("script").value = localStorage.getItem("rehearse.script") || ""; } catch {}
scriptInfo();
$("script").oninput = () => { scriptInfo(); try { localStorage.setItem("rehearse.script", $("script").value); } catch {} };
$("loadExample").onclick = async () => {
  $("script").value = await (await fetch("samples/hanbit_script.txt")).text();
  $("script").oninput();
  if (!$("title").value) $("title").value = "한빛시 AI 민원 제안";
};
$("loadTxt").onclick = () => $("txt").click();
$("txt").onchange = async () => { const f = $("txt").files[0]; if (f) { $("script").value = await f.text(); $("script").oninput(); } };

function toast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toast.t);
  toast.t = setTimeout(() => el.classList.remove("show"), 3000);
}

const fmtT = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const isFiller = (w) => /^(음|어|아|에|으|흠)+$/.test(w.replace(/[^가-힣]/g, ""));

function draw(f, front) {
  if (canvas.width !== video.videoWidth) {
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
  }
  g.clearRect(0, 0, canvas.width, canvas.height);
  const W = canvas.width, H = canvas.height, L = f._landmarks;
  g.fillStyle = front ? "rgba(12,163,12,.85)" : "rgba(208,59,59,.9)";
  (L.face || []).forEach(([x, y]) => g.fillRect(x * W - 1, y * H - 1, 2.5, 2.5));
  const line = (pts, pairs) => {
    for (const [a, b] of pairs) {
      if (!pts[a] || !pts[b] || (pts[a][2] ?? 1) < 0.5 || (pts[b][2] ?? 1) < 0.5) continue;
      g.beginPath();
      g.moveTo(pts[a][0] * W, pts[a][1] * H);
      g.lineTo(pts[b][0] * W, pts[b][1] * H);
      g.stroke();
    }
  };
  g.lineWidth = 3;
  g.strokeStyle = f.g ? "rgba(42,120,214,.95)" : "rgba(255,255,255,.8)"; // 몸 동작이 잡히면 파란 선
  if (L.pose) line(L.pose, [[11, 12], [11, 13], [13, 15], [12, 14], [14, 16]]);
  g.lineWidth = 2;
  g.strokeStyle = f.hk?.length ? "rgba(235,104,52,.95)" : "rgba(255,255,255,.6)";
  const HAND = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12], [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [17, 18], [18, 19], [19, 20], [0, 17]];
  for (const h of L.hands || []) line(h, HAND);
}

function show(m, f, fillers30) {
  const spm = m.live_spm;
  $("spm").textContent = spm == null ? "–" : Math.round(spm);
  $("spmDot").style.left = spm == null ? "-10px" : `${Math.min(spm / SPM_MAX, 1) * 100}%`;
  $("gaze").textContent = !f?.face ? "얼굴 안 보임" : m.gaze_front ? "청중을 보는 중" : `벗어남 ${m.gaze_away_sec.toFixed(1)}초`;
  $("gazeT").textContent = f?.face ? `좌우 ${f.yaw.toFixed(0)}° 위아래 ${f.pitch.toFixed(0)}°` : "";
  $("db").textContent = `${m.db.toFixed(0)} dB`;
  $("dbT").textContent = m.baseline_db == null ? "평소 음량 재는 중" : `평소 ${m.baseline_db.toFixed(0)} dB`;
  const handsVis = f?.pose && (f.lwVis >= 0.5 || f.rwVis >= 0.5);
  const kinds = [f?.g, ...(f?.hk || [])].filter(Boolean).map((k) => GESTURES[k]);
  $("hand").textContent = m.hand_near_face ? "얼굴 근처" : kinds.length ? kinds.join(" + ") : handsVis ? "보임" : "화면 밖";
  $("handT").textContent = f ? `양팔 ${f.gObs ? "보임" : "일부 가림"}${f.hk ? ` · 양손 ${f.hObs ? "보임" : "일부 가림"}` : ""}` : "";
  $("fill").textContent = $("optCaps").checked ? `${fillers30}회` : "자막 꺼짐";
}

function renderCaps(words) {
  $("caps").innerHTML = words.length
    ? words.map((w) => (isFiller(w.word) ? `<mark>${esc(w.word)}</mark>` : esc(w.word))).join(" ")
    : '<span class="muted">아직 없음</span>';
  $("caps").scrollTop = $("caps").scrollHeight;
}

function renderTags(results) {
  $("tags").innerHTML = results.map((r) => {
    const [label, kind] = STATUS[r.status];
    return `<div><span class="pill info">${esc(GESTURES[r.gesture])}</span><span class="txt" title="${esc(r.text)}">${esc(r.text)}</span>` +
      `<span class="pill ${kind}" title="${esc(r.reason)}">${label}</span></div>`;
  }).join("");
}

// 실시간 자막: 음성 구간을 하나씩 서버로 보내 전사한다 (대기 6개를 넘으면 그 구간은 건너뜀)
class LiveCaptions {
  constructor(onWords, onState) {
    Object.assign(this, { onWords, onState, words: [], queue: [], busy: false, failed: 0, skipped: 0, lastEnd: null });
  }
  add(chunk) {
    if (this.queue.length >= 6) { this.skipped++; return; }
    this.queue.push(chunk);
    this.run();
  }
  async run() {
    if (this.busy) return;
    this.busy = true;
    while (this.queue.length) {
      const c = this.queue.shift();
      this.onState(`전사 중 (대기 ${this.queue.length}개)`);
      try {
        const r = await fetch(`/api/live/transcribe?offset=${c.start.toFixed(3)}&live_id=${this.liveId || ""}`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: c.pcm });
        if (!r.ok) throw Error((await r.json()).detail);
        const { words, ms } = await r.json();
        this.words = spliceLiveWords(this.words, words, c.start, c.end, this.lastEnd);  // 서버 세션과 같은 규칙
        this.lastEnd = Math.max(this.lastEnd ?? 0, c.end);
        this.onWords(this.words);
        this.onState(`마지막 구간 ${(ms / 1000).toFixed(1)}초 걸림`);
      } catch (e) { this.failed++; this.onState(`전사 실패 ${this.failed}건: ${e.message}`); }
    }
    this.busy = false;
    this.done?.();
  }
  drain(timeoutMs = 30000) {
    if (!this.busy && !this.queue.length) return Promise.resolve();
    return new Promise((r) => { this.done = r; setTimeout(r, timeoutMs); });
  }
}

async function start() {
  const mode = $("mode").value;
  if (mode === "file" && !file) return $("file").click();
  if (!$("consent").checked) { $("status").textContent = "촬영 동의에 체크해야 시작할 수 있습니다"; $("consent").focus(); return; }
  $("status").textContent = "";
  if (mode === "file") return analyzeFile();
  running = true;
  $("start").hidden = true;
  $("stop").hidden = false;
  lockInputs();
  $("log").innerHTML = "";
  const slides = [];
  let slideN = 1;
  $("slide").hidden = false;
  $("slideBox").hidden = false;
  const limitSec = project?.time_limit_min ? project.time_limit_min * 60 : 0;
  $("leftBox").hidden = !limitSec;
  if (limitSec) $("limitT").textContent = `제한 ${project.time_limit_min}분`;
  let warned1 = false, warnedOver = false;

  const ctx = new AudioContext();
  let source, recorder, chunks = [], clock;
  if (mode === "camera") {
    // 음량 지표가 왜곡되지 않도록 자동 음량 조절·잡음 제거를 끈다
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { width: 1280, height: 720 },
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
    });
    video.srcObject = stream;
    await video.play();
    source = ctx.createMediaStreamSource(stream);
    const mime = ["video/webm;codecs=vp9,opus", "video/webm", "video/mp4"].find((m) => MediaRecorder.isTypeSupported(m));
    recorder = new MediaRecorder(stream, { mimeType: mime });
    recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    recorder.start(1000);
    const t0 = performance.now();
    clock = () => (performance.now() - t0) / 1000;
  } else {
    video.muted = false;
    video.currentTime = 0;
    source = ctx.createMediaElementSource(video);
    source.connect(ctx.destination);
    await video.play();
    clock = () => video.currentTime;
    video.onended = () => running && stop();
  }
  $("empty").hidden = true;
  $("rec").hidden = false;

  const audio = new LiveAudio(ctx, source);
  audio.start(clock);
  const engine = new AlertEngine(rubric, { smile_practice: $("optSmile").checked });
  const frames = [];
  const plans = parseScript($("script").value);
  const tagged = plans.some((p) => p.gesture !== "none");
  $("tagsCard").hidden = !tagged;

  // 실시간 자막: AudioWorklet → 말소리 구간 → 서버 Whisper
  const caps = new LiveCaptions(renderCaps, (s) => ($("capsState").textContent = "— " + s));
  $("capsCard").hidden = !$("optCaps").checked;
  let worklet, chunker;
  if ($("optCaps").checked) {
    // 받아 적은 단어를 서버 세션에 쌓아 두면 최종 분석이 다시 쓴다(2단계 A, 결정기록 23). 실패해도 자막은 그대로 돈다
    try { caps.liveId = (await (await fetch("/api/live/sessions", { method: "POST" })).json()).live_id; } catch { caps.liveId = null; }
    await ctx.audioWorklet.addModule("js/audio-capture.js");
    worklet = new AudioWorkletNode(ctx, "cue-capture");
    chunker = new SpeechChunks({ rate: ctx.sampleRate, onChunk: (c) => caps.add(c) });
    worklet.port.onmessage = ({ data }) => {
      if (data.type === "flushed") return worklet.flushed?.();
      if (data.type !== "audio" || !running) return;
      // 오디오 시계 → 녹화 시계 (영상 파일이면 재생 위치)
      const start = data.startFrame / ctx.sampleRate + (clock() - ctx.currentTime);
      if (start >= 0) chunker.push(data.samples, start);
    };
    const mute = ctx.createGain();
    mute.gain.value = 0;
    source.connect(worklet).connect(mute).connect(ctx.destination);
  }
  const fillers30 = (t) => caps.words.filter((w) => w.start > t - 30 && isFiller(w.word)).length;

  let lastFrame = null, nShown = 0, nFrames = 0, fpsT = performance.now();
  const vTimer = setInterval(async () => {
    if (video.readyState < 2 || video.paused) return;
    const f = await detector.detect(video, clock(), null, $("optResearch").checked).catch(() => null);
    if (!f) return; // 앞 프레임 처리 중
    lastFrame = f;
    const { _landmarks, _raw, ...plain } = f;
    keepRaw(f, plain.t);
    frames.push(plain);
    nFrames++;
  }, 100);
  const aTimer = setInterval(() => {
    const t = clock();
    const fc = fillers30(t);
    const m = engine.update(t, audio, lastFrame, { fillers30: fc });
    if (lastFrame) draw(lastFrame, m.gaze_front);
    show(m, lastFrame, fc);
    $("elapsed").textContent = $("rec").textContent = `● ${fmtT(t)}`;
    if (performance.now() - fpsT > 2000) {
      $("fps").textContent = `감지 ${(nFrames / ((performance.now() - fpsT) / 1000)).toFixed(0)}fps · ${detector.ms}ms`;
      nFrames = 0;
      fpsT = performance.now();
    }
    if (limitSec) {
      const left = limitSec - t;
      $("left").textContent = left >= 0 ? fmtT(left) : `+${fmtT(-left)} 초과`;
      if (!warned1 && left <= 60 && left > 0) { warned1 = true; engine.fired.push({ t, id: "time_left", value: Math.round(left), message: "남은 시간 1분입니다. 마무리하세요" }); }
      if (!warnedOver && left < 0) { warnedOver = true; engine.fired.push({ t, id: "time_over", value: Math.round(-left), message: "제한 시간을 넘었어요" }); }
    }
    while (nShown < engine.fired.length) {
      const a = engine.fired[nShown++];
      toast(a.message);
      $("log").insertAdjacentHTML("afterbegin", `<div><b class="num">${fmtT(a.t)}</b> ${a.message} <span class="muted">(${a.id} = ${a.value})</span></div>`);
    }
  }, 200);
  const tTimer = tagged && setInterval(() => renderTags(evaluateLive(plans, caps.words, frames, clock())), 1000);
  // 슬라이드 넘김: 버튼, 키보드 →·PageDown(발표 리모컨), ←·PageUp은 이전
  const mark = (d) => {
    slideN = Math.max(1, slideN + d);
    slides.push({ n: slideN, t: Math.round(clock() * 10) / 10 });
    $("slideN").textContent = slideN;
  };
  $("slide").onclick = () => mark(1);
  const onKey = (e) => {
    if (["ArrowRight", "PageDown"].includes(e.key)) { e.preventDefault(); mark(1); }
    if (["ArrowLeft", "PageUp"].includes(e.key)) { e.preventDefault(); mark(-1); }
  };
  document.addEventListener("keydown", onKey);

  stop = async () => {
    running = false;
    document.removeEventListener("keydown", onKey);
    $("slide").hidden = true;
    clearInterval(vTimer);
    clearInterval(aTimer);
    clearInterval(tTimer);
    audio.stop();
    $("stop").disabled = true;
    $("rec").hidden = true;
    let blob;
    const end = clock();
    if (recorder) {
      await new Promise((r) => { recorder.onstop = r; recorder.stop(); });
      video.srcObject.getTracks().forEach((t) => t.stop()); // 장치는 자막 마무리 전에 먼저 끈다
      blob = new Blob(chunks, { type: recorder.mimeType });
    } else {
      video.pause();
      blob = file;
    }
    if (chunker) {
      chunker.flush();
      $("progress").hidden = false;
      $("progress").textContent = "마지막 자막 마무리 중…";
      await caps.drain();
      if (tagged) renderTags(evaluateLive(plans, caps.words, frames, end, { finished: true, failedChunks: caps.failed }));
    }
    ctx.close();
    await upload(blob, frames, engine.fired, recorder ? (recorder.mimeType.includes("mp4") ? ".mp4" : ".webm") : "", caps, { slides });
  };
}

function lockInputs() {
  for (const id of ["mode", "title", "optHands", "optCaps", "optSmile", "script", "project", "consent", "optRestart", "optResearch"]) $(id).disabled = true;  // 연구 모드도 녹화 중에 못 바꿈(원자료가 중간부터만 남지 않게)
  document.querySelectorAll(".ctx").forEach((c) => (c.disabled = true));
}

// 영상 파일 빠른 분석 (검토 M4): 재생하지 않고 0.1초 간격으로 장면을 옮겨 가며 감지만 한다.
// 1배속으로 재생하면 1시간 영상은 1시간을 기다려야 해서 바꿨다. 음성 분석은 서버가 파일에서 한다.
// 모델을 따로 돌린다(교수님 의견, 결정기록 12, 구현기록 43): 얼굴 → 자세 → (손) 순서로 영상을 모델마다 한 번씩 훑고,
// 한 번에 모델 하나만 메모리에 둔다. 결과는 같은 0.1초 시각 t로 합친다(분석 코드는 t로 엮으므로 그대로).
// 예전 방식(장면마다 모델 3개를 한꺼번에)은 주소 끝에 ?together=1
// 영상 위치 옮기기(seek). 브라우저가 "옮겼다" 신호를 안 보내고 멈추는 일이 있어(11/8 시험 중 영상 2의 18.6초, 영상 9의 8.7초),
// 2초 안에 신호가 없으면 아주 조금(1ms) 옮겨 다시 시도하고, 3번째부터는 영상을 다시 불러온 뒤 옮긴다.
// 6번 실패하면 그 장면은 건너뛴다(false) — 구현기록 43
const seekTo = (video, t) => new Promise((resolve) => {
  let tries = 0, timer;
  const done = (ok) => { clearTimeout(timer); video.removeEventListener("seeked", onSeeked); resolve(ok); };
  const onSeeked = () => done(true);
  const go = async () => {
    if (tries++ >= 6) return done(false);
    if (tries >= 3) { // 재생기가 막힌 것으로 보고 같은 영상을 다시 불러온다
      const src = video.currentSrc || video.src;
      video.removeEventListener("seeked", onSeeked);
      video.removeAttribute("src"); video.load(); video.src = src;
      await new Promise((r) => { video.addEventListener("loadeddata", r, { once: true }); setTimeout(r, 5000); });
      video.addEventListener("seeked", onSeeked);
    }
    timer = setTimeout(go, 2000);
    video.currentTime = t + (tries > 1 ? 0.001 * tries : 0);
  };
  video.addEventListener("seeked", onSeeked);
  go();
});
const TOGETHER = new URLSearchParams(location.search).get("together") === "1";
async function analyzeFile() {
  running = true;
  lockInputs();
  $("start").hidden = true;
  $("stop").hidden = false;
  $("stop").textContent = "그만두기";
  $("capsCard").hidden = true;
  $("empty").hidden = true;
  video.muted = true;
  video.pause();
  if (video.readyState < 1) await new Promise((r) => (video.onloadedmetadata = r));
  const dur = video.duration;
  if (!isFinite(dur) || dur <= 0) { $("status").textContent = "영상 길이를 읽지 못했습니다 (다른 형식으로 바꿔 보세요)"; return; }
  let cancel = false;
  stop = () => { cancel = true; };
  const hands = $("optHands").checked;
  // 자세를 얼굴보다 먼저 훑는다: 얼굴 훑기에서 같은 시각의 코 위치(hint)로 못 찾은 얼굴을 잘라 다시 찾으려고(구현기록 67)
  // 얼굴·손 훑기에는 같은 시각 자세의 코·손목을 hint로 넘겨, 여러 사람 중 발표자 얼굴·손을 고르게 한다(구현기록 77)
  const passes = TOGETHER ? [null] : ["pose", "face", ...(hands ? ["hand"] : [])];
  const NAME = { face: "얼굴", pose: "자세", hand: "손" };
  const byT = new Map(), models = [], t0 = performance.now();
  if (!TOGETHER) detector?.close(); // 화면을 열 때 올린 모델 3개를 내려놓고 하나씩 다시 올린다
  for (let k = 0; k < passes.length; k++) {
    const only = passes[k];
    let det = detector;
    if (only) {
      det = new MotionDetector();
      await det.init((s) => ($("status").textContent = `${NAME[only]} 모델 ${s}`), { hands, only });
    }
    models.push(...det.models);
    const label = only ? `${NAME[only]} ${k + 1}/${passes.length}` : "모두 한꺼번에";
    for (let i = 0; i * 0.1 < dur; i++) {
      if (cancel) { running = false; $("status").textContent = "그만뒀습니다"; return location.reload(); }
      const t = Math.round(i * 10) / 100;
      if (!(await seekTo(video, t))) continue;
      const prev = byT.get(t);
      const f = await det.detect(video, t, (only === "face" || only === "hand") && prev ? { pose: prev.pose, nose: prev.nose, ls: prev.ls, rs: prev.rs, lw: prev.lw, rw: prev.rw } : null, $("optResearch").checked);
      if (!f) continue;
      const { _landmarks, _raw, ...plain } = f;
      keepRaw(f, t);
      byT.set(t, { ...(byT.get(t) || {}), ...plain });
      if (i % 10 === 0) {
        draw(f, true);
        const el = (performance.now() - t0) / 1000;
        const done = (k + t / dur) / passes.length;
        $("elapsed").textContent = fmtT(t);
        $("fps").textContent = `${label} · ${Math.round(done * 100)}% · 걸린 시간 ${Math.round(el)}초`;
        $("rec").hidden = false;
        $("rec").textContent = `영상 감지 ${label} ${Math.round((t / dur) * 100)}%`;
      }
    }
    if (only) det.close();
  }
  // 모든 모델의 결과가 있는 시각만 남긴다(한 모델이라도 빠진 장면은 예전에도 빠졌음)
  const frames = [...byT.entries()].sort((a, b) => a[0] - b[0]).map(([, f]) => f)
    .filter((f) => !TOGETHER ? ("face" in f && "pose" in f && (!hands || "hk" in f)) : true);
  running = false;
  $("rec").hidden = true;
  await upload(file, frames, [], "", { words: [], failed: 0, skipped: 0 },
               { fast_file: true, detect_mode: TOGETHER ? "together" : "separate", vision_models: models,
                 detect_sec: Math.round((performance.now() - t0) / 100) / 10 });
}

let stop = () => {};

// ── 연구 모드 원자료(구현기록 75): 장면마다 받은 _raw를 시각(t)으로 모아 두었다가 업로드 때 gzip JSON 파일 하나로 보낸다
const research = new Map();  // t → raw (모델을 따로 훑으면 같은 t에 합친다)
const keepRaw = (f, t) => {
  if (!f?._raw) return;
  const { face_bs_names, ...r } = f._raw;
  if (face_bs_names) research.names = face_bs_names;
  research.set(t, { ...(research.get(t) || {}), ...r });
};
async function researchBlob(models) {
  if (!research.size) return null;
  const body = JSON.stringify({
    schema: "research-1", fps: 10, created: new Date().toISOString(), models,
    face_bs_names: research.names || null,
    note: "pose/pose_world: 몸 33점 [x,y,z,보임]/[x,y,z m], hands: [{side, pts 21×[x,y,z], world 21×[x,y,z m], gesture}], face_bs: 표정 계수(face_bs_names 순서), face_mat: 머리 방향 4×4(열 우선)",
    frames: [...research.entries()].sort((a, b) => a[0] - b[0]).map(([t, r]) => ({ t, ...r })),
  });
  const gz = new Blob([body]).stream().pipeThrough(new CompressionStream("gzip"));
  return new Blob([await new Response(gz).arrayBuffer()], { type: "application/gzip" });
}

async function upload(blob, frames, alerts, ext, caps, extra = {}) {
  const p = $("progress");
  p.hidden = false;
  p.innerHTML = "업로드 중…";
  const fd = new FormData();
  fd.append("title", $("title").value || "제목 없음");
  fd.append("timeline", JSON.stringify({
    fps: 10, frames, alerts, script: $("script").value,
    context: [...document.querySelectorAll(".ctx:checked")].map((c) => c.value),
    live_caption: { words: caps.words.length, failed: caps.failed, skipped: caps.skipped, live_id: caps.liveId || null },
    vision: `MediaPipe ${(extra.vision_models || detector.models).join(", ")} (브라우저 Worker${extra.detect_mode === "separate" ? ", 모델별로 따로" : ""})`,
    project_id: project?.id || null, exclude_restarts: $("optRestart").checked,
    consent: { at: new Date().toISOString(), retention_days: info.retention_days, research: !!$("optResearch")?.checked }, ...extra,
  }));
  fd.append("file", blob, blob.name || `rehearsal${ext}`);
  const raw = $("optResearch")?.checked ? await researchBlob(extra.vision_models || detector.models) : null;
  if (raw) fd.append("research", raw, "research.json.gz");
  const res = await fetch("/api/analyze", { method: "POST", body: fd });
  const { id, detail } = await res.json().catch(() => ({}));
  if (!res.ok || !id) { p.innerHTML = `<b style="color:var(--danger)">업로드 실패</b>: ${detail || res.status}`; return; }
  for (;;) {
    const j = await (await fetch(`/api/jobs/${id}`)).json();
    p.innerHTML = `분석 중: <b>${j.step}</b> <span class="muted small">(3분 발표 기준 2~3분, 판정을 ${info.votes}번 물어 다수결)</span>`;
    if (j.status === "done") return (location.href = `report.html?id=${id}`);
    if (j.status === "error") return (p.innerHTML = `분석 실패: ${j.step}`);
    await new Promise((r) => setTimeout(r, 1500));
  }
}

$("start").onclick = () => start().catch((e) => { $("status").textContent = "시작 실패: " + e.message; });
$("stop").onclick = () => stop();
