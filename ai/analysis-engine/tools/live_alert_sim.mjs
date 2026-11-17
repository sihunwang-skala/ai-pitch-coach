// 실시간 알림 흉내: 저장된 timeline(0.1초 장면)을 0.2초마다 AlertEngine(web/js/live.js)에 넣어
// 시선·얼굴 만지기·화면 알림이 정답 초안(data/정답초안_1117/v1~9.json)의 실제 구간에 울리는지 센다 (구현기록 68)
// 실행: node tools/live_alert_sim.mjs   (소리 알림은 흉내 안 함: 소리 없이 장면만 넣음)
// 얼굴을 다시 감지한 timeline(v2·v7_timeline_얼굴재감지.json, 구현기록 67)이 있으면 그것을 쓴다
import fs from "fs";
const E = decodeURIComponent(new URL("../", import.meta.url).pathname);
const { AlertEngine } = await import(E + "web/js/live.js");
const rubric = JSON.parse(fs.readFileSync(E + "rubric.json"));
const sess = fs.readdirSync(E + "data/sessions").filter((d) => d.startsWith("20261106-")).sort();
const at = (iv, t) => iv.find((x) => x.start <= t && t < x.end);
for (const rel of [0]) /* 예전 시험: 끊김 무시 0.4·0.6·1.0초 → 효과 없음 */ {
  const R = { ...rubric, realtime: { ...rubric.realtime, release_sec: rel } };
  let look = { hit: 0, miss: 0 }, ft = { hit: 0, miss: 0 }, epi = 0, epiHit = 0, fr2 = { hit: 0, miss: 0 };
  sess.forEach((s, i) => {
    const re = `${E}data/정답초안_1117/v${i + 1}_timeline_얼굴재감지.json`;
    const frames = JSON.parse(fs.readFileSync(fs.existsSync(re) ? re : `${E}data/sessions/${s}/timeline.json`)).frames;
    const L = JSON.parse(fs.readFileSync(`${E}data/정답초안_1117/v${i + 1}.json`));
    const eng = new AlertEngine(R);
    const audio = { voiced: false, db: -100, counter: { spm: () => 0 } };
    frames.forEach((f, k) => { if (k % 2 === 0) eng.update(f.t, audio, f); });
    for (const a of eng.fired) {
      const g = at(L.gaze, a.t - 0.5)?.label;
      if (a.id === "look") (g === "down" || g === "side" ? look.hit++ : look.miss++);
      if (a.id === "face_touch") (L.face_touch.some((x) => x.start - 1 <= a.t && a.t <= x.end + 1) ? ft.hit++ : ft.miss++);
      if (a.id === "framing") ((g === "unknown" || at(L.out_of_frame || [], a.t - 0.5)) ? fr2.hit++ : fr2.miss++);
    }
    for (const x of L.gaze.filter((x) => (x.label === "down" || x.label === "side") && x.end - x.start >= 5)) {
      epi++; if (eng.fired.some((a) => a.id === "look" && x.start <= a.t && a.t <= x.end + 1)) epiHit++;
    }
  });
  console.log(`시선 알림 맞음 ${look.hit}·틀림 ${look.miss} | 5초+ 이탈 ${epi}번 중 알림 ${epiHit} | 얼굴 만지기 알림 맞음 ${ft.hit}·틀림 ${ft.miss} | 화면 알림 맞음 ${fr2.hit}·틀림 ${fr2.miss}`);
}
