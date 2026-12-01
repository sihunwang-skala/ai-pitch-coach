// Display only. The rehearsal recorder and analysis payload do not consume these readings.
const byId = (id) => document.getElementById(id);
const option = byId("optLidar");
const panel = byId("lidarPanel");
const state = byId("lidarState");
const retry = byId("lidarRetry");
const mode = byId("mode");
const endpoint = "http://127.0.0.1:8734/api/rehearsal/angles";
const readings = { shoulder: byId("lidarShoulder"), hip: byId("lidarHip"), twist: byId("lidarTwist") };
let session;
let timer;

function signed(value, positive, negative, unit) {
  if (!Number.isFinite(value)) return "—";
  const rounded = Math.round(Math.abs(value));
  return rounded ? `${value > 0 ? positive : negative} ${rounded}${unit}` : `0${unit}`;
}

function armText(arm) {
  if (!Number.isFinite(arm?.elbow_deg)) return "—";
  const elbow = `팔꿈치 ${Math.round(arm.elbow_deg)}°`;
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
  byId("lidarAdvance").textContent = signed(movement?.advance_cm, "앞", "뒤", "cm");
  byId("lidarLean").textContent = signed(movement?.lean_deg, "앞", "뒤", "°");
  byId("lidarLeftArm").textContent = armText(movement?.left_arm);
  byId("lidarRightArm").textContent = armText(movement?.right_arm);
}

function showStatus(data) {
  if (data.source !== "cable" && data.source !== "demo") return render("맥 수신기를 USB 모드로 실행하세요.");
  if (data.connection !== "connected") return render("아이폰에서 USB 전송을 시작하세요.");
  if (!data.tracking) return render("양쪽 어깨와 골반이 보이게 서세요.");
  if (data.calibration === "collecting") return render("정면 자세를 잠시 유지하세요.");
  if (data.calibration !== "ready") return render("맥 측정 화면에서 정면 기준을 잡으세요.");
  render(data.source === "demo" ? "합성 데모" : "USB 측정 중", data.angles, data.movement);
}

async function poll(signal, timeout) {
  try {
    const response = await fetch(endpoint, {
      credentials: "omit", cache: "no-store", redirect: "error", referrerPolicy: "no-referrer",
      signal: AbortSignal.any([signal, AbortSignal.timeout(timeout)]),
    });
    if (!response.ok) throw new Error("receiver unavailable");
    const data = await response.json();
    if (signal.aborted) return;
    showStatus(data);
    timer = setTimeout(() => poll(signal, 2500), 500);
  } catch {
    if (signal.aborted) return;
    render("맥에서 최신 ‘측정 시작.command’를 실행하고 브라우저의 로컬 네트워크 접근을 허용하세요.");
    retry.hidden = false;
  }
}

function refresh() {
  clearTimeout(timer);
  session?.abort();
  byId("lidarOption").hidden = mode.value !== "camera";
  if (mode.value !== "camera") option.checked = false;
  panel.hidden = !option.checked;
  retry.hidden = true;
  if (panel.hidden) return;
  render("맥 수신기 연결 중…");
  session = new AbortController();
  poll(session.signal, 60000); // Give the first request time for the browser permission prompt.
}

function disconnect() {
  option.checked = false;
  refresh();
}

option.addEventListener("change", refresh);
retry.addEventListener("click", refresh);
mode.addEventListener("change", refresh);
byId("stop").addEventListener("click", disconnect);
window.addEventListener("pagehide", disconnect);
disconnect();
