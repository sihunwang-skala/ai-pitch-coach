// The optional experiment download stays in the browser, independent of the analysis payload.
const byId = (id) => document.getElementById(id);
const option = byId("optLidar");
const panel = byId("lidarPanel");
const state = byId("lidarState");
const retry = byId("lidarRetry");
const exportOption = byId("optLidarExport");
const guideOption = byId("optLidarGuide");
const cue = byId("lidarCue");
const mode = byId("mode");
const endpoint = "http://127.0.0.1:8734/api/rehearsal/angles";
const readings = { shoulder: byId("lidarShoulder"), hip: byId("lidarHip"), twist: byId("lidarTwist") };
let session;
let timer;
let experiment;
let lastGoodAt = -Infinity;
let guideTimer;

function signed(value, positive, negative, unit) {
  if (!Number.isFinite(value)) return "—";
  const rounded = Math.round(Math.abs(value));
  return rounded ? `${value > 0 ? positive : negative} ${rounded}${unit}` : `0${unit}`;
}

function armIssueText(issue) {
  if (!issue) return "—";
  const joint = { shoulder: "어깨", elbow: "팔꿈치", wrist: "손목" }[issue.joint];
  if (issue.reason === "inconsistent_length") return "팔 깊이 확인 중 · 카메라 쪽으로 뻗으면 팔꿈치가 가려질 수 있어요";
  if (!joint) return "—";
  switch (issue.reason) {
    case "out_of_frame": return `화면 밖 · ${joint}까지 보여 주세요`;
    case "missing_landmark":
    case "low_visibility": return `${joint} 위치 확인 중`;
    case "missing_depth": return `${joint} 깊이 측정 대기`;
    case "depth_edge": return `${joint} 주변 깊이가 불안정해요`;
    default: return "—";
  }
}

function armText(arm, issue) {
  if (!Number.isFinite(arm?.elbow_deg)) return armIssueText(issue);
  const elbow = `팔꿈치 ${Math.round(arm.elbow_deg)}°`;
  if (issue?.reason === "torso_unavailable") return `${elbow} · 몸통 방향 대기`;
  if (arm.reach === "forward") return `앞 뻗기 ${Math.round(arm.forward_cm)}cm · ${elbow}`;
  if (arm.reach === "side") return `옆 뻗기 ${Math.round(arm.outward_cm)}cm · ${elbow}`;
  if (arm.reach === "diagonal") return `앞·옆 뻗기 · ${elbow}`;
  return elbow;
}

function render(message, angles, movement) {
  if (state.textContent !== message) state.textContent = message;
  for (const [key, output] of Object.entries(readings)) {
    output.textContent = signed(angles?.[key], "오른쪽", "왼쪽", "°");
  }
  byId("lidarAdvance").textContent = movement && !("hip_advance_cm" in movement)
    ? "맥 수신기 업데이트 필요" : signed(movement?.hip_advance_cm, "앞", "뒤", "cm");
  byId("lidarLean").textContent = signed(movement?.lean_deg, "앞", "뒤", "°");
  byId("lidarLeftArm").textContent = armText(movement?.left_arm, movement?.arm_issues?.left);
  byId("lidarRightArm").textContent = armText(movement?.right_arm, movement?.arm_issues?.right);
}

function showStatus(data) {
  if (data.source !== "cable" && data.source !== "demo") return render("맥 수신기를 USB 모드로 실행하세요.");
  if (data.connection !== "connected") return render("아이폰에서 USB 전송을 시작하세요.");
  if (data.calibration === "ready" && data.angles && !data.tracking) {
    const message = Number.isFinite(data.angles.shoulder) ? "골반도 보이게 서세요." : "어깨도 보이게 서세요.";
    return render(message, data.angles, data.movement);
  }
  if (!data.tracking) return render("양쪽 어깨와 골반이 보이게 서세요.");
  if (data.calibration === "collecting") return render("정면 자세를 잠시 유지하세요.");
  if (data.calibration !== "ready") return render("맥 측정 화면에서 정면 기준을 잡으세요.");
  render(data.source === "demo" ? "합성 데모" : "USB 측정 중", data.angles, data.movement);
}

async function poll(signal, timeout) {
  const requested = performance.now();
  try {
    const response = await fetch(endpoint, {
      credentials: "omit", cache: "no-store", redirect: "error", referrerPolicy: "no-referrer",
      signal: AbortSignal.any([signal, AbortSignal.timeout(timeout)]),
    });
    if (!response.ok) throw new Error("receiver unavailable");
    const data = await response.json();
    if (signal.aborted) return;
    lastGoodAt = data.source === "cable" && data.connection === "connected" && data.calibration === "ready"
      && data.tracking && Object.keys(readings).every(key => Number.isFinite(data.angles?.[key]))
      && Number.isFinite(data.frame_age_ms) ? requested - data.frame_age_ms : -Infinity;
    recordSample(requested, data);
    retry.hidden = true;
    showStatus(data);
    timer = setTimeout(() => poll(signal, 2500), 500);
  } catch {
    if (signal.aborted) return;
    lastGoodAt = -Infinity;
    recordSample(requested, null);
    render("맥에서 최신 ‘측정 시작.command’를 실행하고 브라우저의 로컬 네트워크 접근을 허용하세요.");
    retry.hidden = false;
    if (experiment) timer = setTimeout(() => poll(signal, 2500), 1000);
  }
}

function recordSample(requested, data) {
  if (!experiment || requested < experiment.t0) return;
  const received = performance.now();
  const t = Math.round(received - experiment.t0);
  const frameTime = Number.isFinite(data?.frame_age_ms)
    ? Math.round((requested + received) / 2 - experiment.t0 - data.frame_age_ms) : null;
  experiment.samples.push({
    t_ms: t, frame_t_ms_est: frameTime,
    receiver_run_id: data?.receiver_run_id ?? null, frame_seq: data?.frame_seq ?? null,
    source: data?.source ?? null, connection: data?.connection ?? "unreachable",
    tracking: data?.tracking ?? false, calibration: data?.calibration ?? null,
    angles: data?.angles ?? null, movement: data?.movement ?? null,
  });
}

window.addEventListener("rehearsal-before-camera-start", event => {
  let message;
  if (option.checked && exportOption.checked && guideOption.value) {
    const research = byId("optResearch");
    if (research.disabled) message = "주소에 proposalId가 없는 엔진 데모에서 연구 모드로 비교하세요.";
    else if (!research.checked) message = "두 센서 비교에는 연구 모드가 필요해요. 원자료 저장에 동의하면 연구 모드를 켜세요.";
    else if (performance.now() - lastGoodAt > 1500) message = "아이폰 USB 전송과 정면 보정을 확인하세요. 어깨·골반·비틀림 세 값이 보이면 시작하세요.";
  }
  if (message) {
    byId("status").textContent = message;
    event.preventDefault();
    return;
  }
  // Keep the checked options stable while the browser requests camera permission.
  guideOption.disabled = true;
  exportOption.disabled = true;
  if (option.checked && exportOption.checked) option.disabled = true;
});

// Save the actual cue times relative to the same recording clock used by both sensors.
function guidePose(index) {
  const targets = [0, 15, 30, 45, 60, 90];
  const target = targets[index];
  if (target === undefined) {
    cue.textContent = "측정 종료";
    byId("stop").click();
    return;
  }
  cue.hidden = false;
  cue.textContent = target ? `처음 정면 기준 오른쪽 ${target}°` : "정면 0° · 두 카메라에 어깨와 골반을 맞추세요";
  if (index === 0) cue.scrollIntoView({ block: "start" });
  if ("speechSynthesis" in window) {
    const prompt = new SpeechSynthesisUtterance(target ? `처음 정면 기준, 오른쪽 ${target}도` : "정면을 보세요");
    prompt.lang = "ko-KR";
    window.speechSynthesis.speak(prompt);
  }
  guideTimer = setTimeout(() => {
    const hold = { target_deg: target, start_ms: Math.round(performance.now() - experiment.t0) };
    cue.textContent = `${target}° · 5초간 유지하세요`;
    guideTimer = setTimeout(() => {
      hold.end_ms = Math.round(performance.now() - experiment.t0);
      experiment.holds.push(hold);
      guidePose(index + 1);
    }, 5000);
  }, index === 0 ? 7000 : 4000);
}

window.addEventListener("rehearsal-recording-start", ({ detail }) => {
  if (!option.checked || !exportOption.checked || mode.value !== "camera") return;
  experiment = { t0: detail.t0, samples: [] };
  refresh();
  if (detail.recordingId) experiment.recordingId = detail.recordingId;
  if (guideOption.value === "timed") {
    experiment.holds = [];
    guidePose(0);
  } else if (guideOption.value === "self") {
    cue.hidden = false;
    cue.textContent = "정면 → 오른쪽 45° → 90° · 준비된 자세마다 5초 · 마치면 녹화 종료";
    cue.scrollIntoView({ block: "start" });
  }
});

window.addEventListener("rehearsal-recording-end", ({ detail }) => {
  const completed = experiment;
  disconnect();
  if (!completed) return;
  const durationMs = Math.round(detail.durationMs);
  const result = { format: "captainq-lidar-experiment-v1", duration_ms: durationMs,
    samples: completed.samples.filter((sample) => sample.t_ms <= durationMs) };
  if (completed.holds) result.holds = completed.holds.filter(hold => hold.end_ms <= durationMs);
  if (completed.recordingId) result.recording_id = completed.recordingId;
  const link = document.createElement("a");
  link.download = `lidar-experiment-${new Date().toISOString().replaceAll(":", "-")}.json`;
  link.href = URL.createObjectURL(new Blob([JSON.stringify(result)], { type: "application/json" }));
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
});

function refresh() {
  clearTimeout(timer);
  session?.abort();
  byId("lidarOption").hidden = mode.value !== "camera";
  if (mode.value !== "camera") option.checked = false;
  panel.hidden = !option.checked;
  retry.hidden = true;
  if (panel.hidden) {
    exportOption.checked = false;
    guideOption.value = "";
    lastGoodAt = -Infinity;
    return;
  }
  render("맥 수신기 연결 중…");
  session = new AbortController();
  poll(session.signal, experiment ? 2500 : 60000); // Allow time for the initial browser permission prompt.
}

function disconnect() {
  clearTimeout(guideTimer);
  if (experiment?.holds && "speechSynthesis" in window) window.speechSynthesis.cancel();
  cue.hidden = true;
  experiment = null;
  option.disabled = false;
  exportOption.disabled = false;
  guideOption.disabled = false;
  option.checked = false;
  refresh();
}

option.addEventListener("change", refresh);
guideOption.addEventListener("change", () => { if (guideOption.value) exportOption.checked = true; });
exportOption.addEventListener("change", () => { if (!exportOption.checked) guideOption.value = ""; });
retry.addEventListener("click", refresh);
mode.addEventListener("change", refresh);
window.addEventListener("rehearsal-recording-interrupted", () => {
  if (exportOption.disabled) disconnect();
});
window.addEventListener("pagehide", disconnect);
disconnect();
