// The optional experiment download stays in the browser, independent of the analysis payload.
const byId = (id) => document.getElementById(id);
const option = byId("optLidar");
const panel = byId("lidarPanel");
const state = byId("lidarState");
const retry = byId("lidarRetry");
const exportOption = byId("optLidarExport");
const mode = byId("mode");
const endpoint = "http://127.0.0.1:8734/api/rehearsal/angles";
const readings = { shoulder: byId("lidarShoulder"), hip: byId("lidarHip"), twist: byId("lidarTwist") };
let session;
let timer;
let experiment;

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
    recordSample(requested, data);
    retry.hidden = true;
    showStatus(data);
    timer = setTimeout(() => poll(signal, 2500), 500);
  } catch {
    if (signal.aborted) return;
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
    t_ms: t, frame_t_ms_est: frameTime, frame_seq: data?.frame_seq ?? null,
    source: data?.source ?? null, connection: data?.connection ?? "unreachable",
    tracking: data?.tracking ?? false, calibration: data?.calibration ?? null,
    angles: data?.angles ?? null, movement: data?.movement ?? null,
  });
}

window.addEventListener("rehearsal-recording-start", ({ detail }) => {
  exportOption.disabled = true;
  if (!option.checked || !exportOption.checked || mode.value !== "camera") return;
  experiment = { t0: detail.t0, samples: [] };
  option.disabled = true;
  refresh();
});

window.addEventListener("rehearsal-recording-end", ({ detail }) => {
  const completed = experiment;
  disconnect();
  if (!completed) return;
  const durationMs = Math.round(detail.durationMs);
  const result = { format: "captainq-lidar-experiment-v1", duration_ms: durationMs,
    samples: completed.samples.filter((sample) => sample.t_ms <= durationMs) };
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
    return;
  }
  render("맥 수신기 연결 중…");
  session = new AbortController();
  poll(session.signal, experiment ? 2500 : 60000); // Allow time for the initial browser permission prompt.
}

function disconnect() {
  experiment = null;
  option.disabled = false;
  exportOption.disabled = false;
  option.checked = false;
  refresh();
}

option.addEventListener("change", refresh);
retry.addEventListener("click", refresh);
mode.addEventListener("change", refresh);
window.addEventListener("rehearsal-recording-interrupted", () => {
  if (exportOption.disabled) disconnect();
});
window.addEventListener("pagehide", disconnect);
disconnect();
