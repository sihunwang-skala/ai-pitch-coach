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

// ── 팀 앱(Spring) 저장 연동 (구현기록 85) ──
// ?proposalId=는 RDS의 제안 id(Spring), ?project=·timeline.project_id는 엔진의 발표 건 id. 같은 발표라도 값이 다르다.
// proposalId가 있으면 upload()가 Spring을 거쳐 S3·RDS에 저장하고, 없으면 예전처럼 엔진 /api/analyze로 바로 보낸다.
// 엔진 발표 건은 그대로 timeline.project_id로 보낸다 → Spring이 timeline을 엔진에 그대로 넘기므로
// 엔진은 같은 발표 건끼리 앞 회차를 찾고(server.previous) 메시지·용어·슬라이드 판정도 한다.
// Spring 주소는 같은 출처(배포 Ingress가 /api/proposals·/api/videos를 백엔드로 보냄). 로컬 엔진만 켠 곳에서는 안 된다.
const proposalId = (() => {
  const v = new URLSearchParams(location.search).get("proposalId");
  return v && /^\d+$/.test(v) ? v : null;  // Spring id는 Long. 다른 글자는 주소에 넣지 않게 거른다
})();
if (proposalId) {
  $("springInfo").hidden = false;
  $("springInfo").innerHTML = `<b>팀 앱 저장</b>: 제안 #${proposalId}의 새 회차로 S3·RDS에 저장합니다. 리포트 제목은 팀 앱이 "제안 제목 N회차"로 붙입니다. ` +
    `앞 회차와 이어 보려면 위 발표 건도 고르세요(엔진은 발표 건으로 앞 회차를 찾음).`;
  // 연구 모드 원자료(research.json.gz)는 Spring 분석 API가 아직 받지 않는다 → 켜도 빠지므로 아예 끈다
  $("optResearch").checked = false;
  $("optResearch").disabled = true;
  $("optResearch").parentElement.title = "팀 앱 저장 모드에서는 원자료를 보낼 길이 아직 없습니다";
}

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
  $("slideVideoOption").hidden = $("mode").value !== "file";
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
// 띄어쓰기·문장부호만 떼고 본다. 숫자·%가 붙은 '%에'는 군말이 아니다(엔진 audio.is_filler와 같은 규칙, 구현기록 92)
const isFiller = (w) => /^(음|어|아|에|으|흠)+$/.test(w.replace(/[\s.,?!…·~\-"'“”‘’()[\]:;]/g, ""));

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

function notifyRecordingInterrupted() {
  window.dispatchEvent(new Event("rehearsal-recording-interrupted"));
}

async function start() {
  if (running) return;
  const mode = $("mode").value;
  if (mode === "file" && !file) return $("file").click();
  if (!$("consent").checked) { $("status").textContent = "촬영 동의에 체크해야 시작할 수 있습니다"; $("consent").focus(); return; }
  $("status").textContent = "";
  researchRecordingId = undefined;
  if (mode === "file") return analyzeFile();
  if (!window.dispatchEvent(new Event("rehearsal-before-camera-start", { cancelable: true }))) return;
  running = true;
  $("start").hidden = true;
  $("status").textContent = "카메라와 마이크를 준비하고 있어요.";
  const unlockInputs = lockInputs();
  const media = {};
  try {
    await startRecording(mode, media);
  } catch (error) {
    media.audio?.stop();
    if (media.recorder?.state === "recording") media.recorder.stop();
    media.stream?.getTracks().forEach(track => track.stop());
    video.srcObject = null;
    if (media.context) await media.context.close().catch(() => {});
    running = false;
    unlockInputs();
    $("start").hidden = false;
    $("start").focus();
    if (error.name === "NotAllowedError") {
      throw new Error("브라우저에서 카메라·마이크 접근을 허용한 뒤 시작을 다시 눌러 주세요.");
    }
    throw error;
  }
}

async function startRecording(mode, media) {
  const slides = [];
  let slideN = 1;
  const limitSec = project?.time_limit_min ? project.time_limit_min * 60 : 0;
  let warned1 = false, warnedOver = false;

  const ctx = new AudioContext();
  media.context = ctx;
  let source, recorder, chunks = [], clock;
  if (mode === "camera") {
    // 음량 지표가 왜곡되지 않도록 자동 음량 조절·잡음 제거를 끈다
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { width: 1280, height: 720 },
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
    });
    media.stream = stream;
    video.srcObject = stream;
    await video.play();
    source = ctx.createMediaStreamSource(stream);
    const mime = ["video/webm;codecs=vp9,opus", "video/webm", "video/mp4"].find((m) => MediaRecorder.isTypeSupported(m));
    recorder = new MediaRecorder(stream, { mimeType: mime });
    recorder.addEventListener("error", notifyRecordingInterrupted, { once: true });
    recorder.addEventListener("stop", notifyRecordingInterrupted, { once: true });
    recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    media.recorder = recorder;
    recorder.start(1000);
    const t0 = performance.now();
    clock = () => (performance.now() - t0) / 1000;
    if ($("optResearch").checked) researchRecordingId = globalThis.crypto?.randomUUID?.();
    window.dispatchEvent(new CustomEvent("rehearsal-recording-start", { detail: { t0, recordingId: researchRecordingId } }));
  } else {
    video.muted = false;
    video.currentTime = 0;
    source = ctx.createMediaElementSource(video);
    source.connect(ctx.destination);
    await video.play();
    clock = () => video.currentTime;
    video.onended = () => running && stop();
  }
  const audio = new LiveAudio(ctx, source);
  media.audio = audio;
  audio.start(clock);
  const engine = new AlertEngine(rubric, { smile_practice: $("optSmile").checked });
  const frames = [];
  const plans = parseScript($("script").value);
  const tagged = plans.some((p) => p.gesture !== "none");

  // 실시간 자막: AudioWorklet → 말소리 구간 → 서버 Whisper
  const caps = new LiveCaptions(renderCaps, (s) => ($("capsState").textContent = "— " + s));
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

  $("status").textContent = "";
  $("stop").hidden = false;
  $("slide").hidden = false;
  $("slideBox").hidden = false;
  $("leftBox").hidden = !limitSec;
  if (limitSec) $("limitT").textContent = `제한 ${project.time_limit_min}분`;
  $("log").innerHTML = "";
  $("empty").hidden = true;
  $("rec").hidden = false;
  $("tagsCard").hidden = !tagged;
  $("capsCard").hidden = !$("optCaps").checked;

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
      recorder.removeEventListener("stop", notifyRecordingInterrupted);
      try {
        await new Promise((resolve, reject) => {
          recorder.onstop = resolve;
          recorder.onerror = (event) => reject(event.error || new Error("녹화 파일을 마무리하지 못했습니다."));
          recorder.stop();
        });
        window.dispatchEvent(new CustomEvent("rehearsal-recording-end", { detail: { durationMs: end * 1000 } }));
      } finally {
        recorder.onstop = recorder.onerror = null;
        recorder.removeEventListener("error", notifyRecordingInterrupted);
        video.srcObject.getTracks().forEach((t) => t.stop());
      }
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
  const ids = ["mode", "title", "optSlideVideo", "optHands", "optCaps", "optSmile", "script", "project", "consent", "optRestart", "optResearch"];
  const enabled = [...ids.map($), ...document.querySelectorAll(".ctx")].filter(input => !input.disabled);
  enabled.forEach(input => { input.disabled = true; });
  return () => enabled.forEach(input => { input.disabled = false; });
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
               { fast_file: true, slide_video: $("optSlideVideo").checked, detect_mode: TOGETHER ? "together" : "separate", vision_models: models,
                 detect_sec: Math.round((performance.now() - t0) / 100) / 10 });
}

let stop = () => {};

// ── 연구 모드 원자료(구현기록 75): 장면마다 받은 _raw를 시각(t)으로 모아 두었다가 업로드 때 gzip JSON 파일 하나로 보낸다
const research = new Map();  // t → raw (모델을 따로 훑으면 같은 t에 합친다)
let researchRecordingId;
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
    recording_id: researchRecordingId,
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
  // timeline은 두 길(엔진 직접·Spring 경유)이 같은 것을 보낸다. 브라우저 감지·실시간 자막 live_id·발표 건이 모두 여기 들어 있다
  const timeline = {
    fps: 10, frames, alerts, script: $("script").value,
    context: [...document.querySelectorAll(".ctx:checked")].map((c) => c.value),
    live_caption: { words: caps.words.length, failed: caps.failed, skipped: caps.skipped, live_id: caps.liveId || null },
    vision: `MediaPipe ${(extra.vision_models || detector.models).join(", ")} (브라우저 Worker${extra.detect_mode === "separate" ? ", 모델별로 따로" : ""})`,
    project_id: project?.id || null, exclude_restarts: $("optRestart").checked,
    consent: { at: new Date().toISOString(), retention_days: info.retention_days, research: !!$("optResearch")?.checked }, ...extra,
  };
  if (proposalId) return uploadViaSpring(blob, timeline, ext);
  const fd = new FormData();
  fd.append("title", $("title").value || "제목 없음");
  fd.append("timeline", JSON.stringify(timeline));
  fd.append("file", blob, blob.name || `rehearsal${ext}`);
  const raw = $("optResearch")?.checked ? await researchBlob(extra.vision_models || detector.models) : null;
  if (raw) fd.append("research", raw, "research.json.gz");
  const res = await fetch("/api/analyze", { method: "POST", body: fd });
  const { id, detail } = await res.json().catch(() => ({}));
  if (!res.ok || !id) { p.innerHTML = `<b style="color:var(--bad)">업로드 실패</b>: ${detail || res.status}`; return; }
  for (;;) {
    const j = await (await fetch(`/api/jobs/${id}`)).json();
    p.innerHTML = `분석 중: <b>${j.step}</b> <span class="muted small">(3분 발표 기준 2~3분, 판정을 ${info.votes}번 물어 다수결)</span>`;
    if (j.status === "done") return (location.href = `report.html?id=${id}`);
    if (j.status === "error") return (p.innerHTML = `분석 실패: ${j.step}`);
    await new Promise((r) => setTimeout(r, 1500));
  }
}

// ── Spring 경유 저장 (구현기록 85, 백엔드 feature/attempt-analyze 기준) ──
// ① 회차 만들기 → ② S3 올리기 주소 → ③ S3에 PUT + 완료 확인 → ④ 분석 시작(Spring이 timeline을 S3에 두고 엔진에 video_url로 맡김)
// → ⑤ 5초마다 Spring 상태 조회. Spring은 이 조회를 받을 때 엔진 작업을 확인하고 끝났으면 report.json을 RDS에 저장한다
//   (따로 도는 작업이 없음). 그래서 엔진 /api/jobs만 보면 RDS 저장이 안 된다.
const SPRING_POLL_MS = 5000;  // 백엔드 AttemptController 주석의 "분석 중 화면이 5초마다"에 맞춤
// 백엔드가 받는 형식(VideoService.EXTENSIONS). 녹화 Blob은 "video/webm;codecs=vp9,opus"처럼 코덱이 붙는다 → ; 앞만.
// 백엔드도 138d7e0부터 코덱을 떼지만, 그 전 판에도 맞게 브라우저에서 먼저 뗀다
const VIDEO_TYPES = { ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime" };
const FAIL_REASONS = {  // 백엔드 AttemptFailReason. 엔진의 원래 실패 이유는 백엔드 로그에만 있다
  UPLOAD_INCOMPLETE: "영상이 끝까지 올라가지 않았습니다",
  VIDEO_URL_EXPIRED: "분석 대기가 길어 영상 주소가 만료됐고, 자동으로 다시 요청한 것도 실패했습니다",
  ANALYSIS_FAILED: "엔진 분석이 실패했습니다(엔진 재시작으로 작업이 사라진 경우 포함)",
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function videoType(blob, ext) {
  const base = (blob.type || "").split(";")[0].trim().toLowerCase();
  if (Object.values(VIDEO_TYPES).includes(base)) return base;
  const name = blob.name || "";
  const e = (name.includes(".") ? name.slice(name.lastIndexOf(".")) : ext || "").toLowerCase();
  return VIDEO_TYPES[e] || base || "application/octet-stream";  // 모르는 형식은 그대로 보내 백엔드가 거절 이유를 돌려주게
}

// Spring 호출. 실패면 백엔드 ErrorResponse {code, message}를 글로 바꿔 던진다(상태 번호도 붙여 둠)
async function spring(path, opts = {}) {
  const res = await fetch(path, { credentials: "same-origin", ...opts });
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const err = new Error(`${body?.message || res.statusText || "요청 실패"} (${res.status}${body?.code ? " " + body.code : ""})`);
    err.status = res.status;
    throw err;
  }
  return body;
}
const postJson = (b) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) });

// DONE이 되면 엔진 리포트 화면(report.html?id=엔진 id)을 연다. Spring 상태 응답에는 엔진 id가 없어서
// 엔진 리포트 목록에서 attemptId가 같은 DONE 리포트 중 가장 늦은 것을 고른다(영상 주소 만료로 다시 요청하면 같은 attemptId가 둘).
// Spring이 DONE 응답에 engineReportId를 넣어 주면 그것을 먼저 쓴다
async function engineReportFor(s) {
  if (s.engineReportId) return s.engineReportId;
  const rows = await (await fetch("/api/reports")).json();
  const mine = rows.filter((r) => r.status === "DONE" && String(r.attemptId) === String(s.attemptId));
  mine.sort((a, b) => (a.created < b.created ? 1 : -1));  // created는 모두 "+09:00" 붙은 같은 꼴이라 글자 비교로 순서가 맞음
  return mine[0]?.id || null;
}

async function uploadViaSpring(blob, timeline, ext) {
  const p = $("progress");
  const base = `/api/proposals/${proposalId}/attempts`;
  const say = (n, step) => (p.innerHTML = `팀 앱 저장 ${n}/5: <b>${step}</b>`);
  let attemptId = null, started = false;
  try {
    say(1, "회차 만들기");
    // 파일을 고른 경우는 File, 카메라 녹화는 MediaRecorder가 만든 Blob
    const a = await spring(base, postJson({ videoSource: blob instanceof File ? "UPLOAD" : "RECORDING" }));
    attemptId = a.attemptId;
    const type = videoType(blob, ext);
    say(2, "영상 올릴 주소 받기");
    const up = await spring("/api/videos/uploads", postJson({
      attemptId, fileName: blob.name || `rehearsal${ext || ".webm"}`, contentType: type, sizeBytes: blob.size }));
    say(3, `영상 올리기 (${(blob.size / 1048576).toFixed(1)}MB)`);
    // 받은 headers를 그대로 넣어야 서명과 맞는다(Content-Type이 서명에 들어 있음). headers가 Blob 형식보다 먼저 쓰인다
    const put = await fetch(up.uploadUrl, { method: "PUT", headers: up.headers || { "Content-Type": type }, body: blob });
    if (!put.ok) throw new Error(`S3에 올리기 실패 (${put.status})`);
    await spring(`/api/videos/${up.videoId}/complete`, { method: "POST" });  // 서버가 S3에서 실제 크기를 확인
    say(4, "분석 맡기기");
    const fd = new FormData();  // Spring은 timeline을 파일 칸(@RequestPart)으로 받는다
    fd.append("timeline", new Blob([JSON.stringify(timeline)], { type: "application/json" }), "timeline.json");
    await spring(`${base}/${attemptId}/analyze?videoId=${encodeURIComponent(up.videoId)}`, { method: "POST", body: fd });
    started = true;
  } catch (e) {
    // 분석을 맡기기 전에 멈춘 회차는 UPLOADING으로 남으므로 지운다(백엔드는 업로드 중·실패 회차만 지우게 해 둠)
    if (attemptId && !started) await fetch(`${base}/${attemptId}`, { method: "DELETE", credentials: "same-origin" }).catch(() => {});
    p.innerHTML = `<b style="color:var(--bad)">팀 앱 저장 실패</b>: ${esc(e.message)}`;
    return;
  }
  const t0 = Date.now();
  let misses = 0;
  for (;;) {
    let s;
    try {
      s = await spring(`${base}/${attemptId}`);
      misses = 0;
    } catch (e) {
      // 4xx(회차 없음 등)는 기다려도 안 바뀐다. 5xx·네트워크는 잠깐일 수 있어 3번까지 다시 묻는다
      if ((e.status >= 400 && e.status < 500) || ++misses > 3) {
        p.innerHTML = `<b style="color:var(--bad)">상태 확인 실패</b>: ${esc(e.message)} <span class="muted small">(회차 ${attemptId})</span>`;
        return;
      }
      await sleep(SPRING_POLL_MS);
      continue;
    }
    if (s.status === "DONE") {
      const id = await engineReportFor(s).catch(() => null);
      if (id) return (location.href = `report.html?id=${id}`);
      p.innerHTML = `팀 앱 ${s.attemptNo}회차 저장 완료. 엔진 리포트를 찾지 못해 여기서는 열지 못합니다(팀 앱 리포트에서 보세요).`;
      return;
    }
    if (s.status === "FAILED") {
      p.innerHTML = `<b style="color:var(--bad)">분석 실패</b>: ${FAIL_REASONS[s.failReason] || esc(s.failReason || "이유 없음")}`;
      return;
    }
    const sec = Math.round((Date.now() - t0) / 1000);
    p.innerHTML = `분석 중: 팀 앱 <b>${s.attemptNo}회차</b> · ${Math.floor(sec / 60)}분 ${sec % 60}초 지남 ` +
      `<span class="muted small">(3분 발표 기준 2~3분. 이 화면이 5초마다 물을 때 결과가 팀 앱에 저장되니 끝날 때까지 열어 두세요)</span>`;
    await sleep(SPRING_POLL_MS);
  }
}

$("start").onclick = () => start().catch((e) => {
  notifyRecordingInterrupted();
  $("status").textContent = "시작 실패: " + e.message;
});
$("stop").onclick = async () => {
  try {
    await stop();
  } catch (e) {
    notifyRecordingInterrupted();
    $("status").textContent = "종료 실패: " + e.message;
  }
};
