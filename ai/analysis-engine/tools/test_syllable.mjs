// 실시간 말 속도 추정(web/js/syllable.js)을 예시 음성에 돌려, 전사문 기준 속도와 비교한다.
// 사용: node tools/test_syllable.mjs samples/sample_first
import { readFileSync } from "node:fs";
import { SyllableCounter, rmsDb, bandpass, FRAME_MS } from "../web/js/syllable.js";

const dir = process.argv[2] || "samples/sample_first";
const buf = readFileSync(`${dir}/audio.wav`);
// RIFF 청크를 따라가 data 청크를 찾는다 (16bit PCM 모노 16kHz)
let off = 12, data = null;
while (off < buf.length) {
  const id = buf.toString("ascii", off, off + 4), size = buf.readUInt32LE(off + 4);
  if (id === "data") { data = buf.subarray(off + 8, off + 8 + size); break; }
  off += 8 + size + (size % 2);
}
const raw = new Float32Array(data.length / 2);
for (let i = 0; i < raw.length; i++) raw[i] = data.readInt16LE(i * 2) / 32768;
const pcm = bandpass(raw);

const report = JSON.parse(readFileSync(`${dir}/report.json`, "utf8"));
const ref = report.series.spm; // 전사문 기준 1초 간격 속도 (±3초 창)
const n = (16000 * FRAME_MS) / 1000;
const c = new SyllableCounter({ windowSec: 6 });
const est = [];
for (let i = 0, t = 0; i + n <= pcm.length; i += n, t += FRAME_MS) {
  c.push(rmsDb(pcm.subarray(i, i + n)), t);
  if (t % 1000 === 0) est.push(c.spm());
}
// 실시간 창(직전 6초)과 기준 창(±3초)의 중심을 맞춘다
const pairs = [];
for (let s = 0; s < ref.length; s++) {
  const e = est[s + 3];
  if (ref[s] != null && e != null) pairs.push([ref[s], e]);
}
const ratio = 1; // 보정 계수는 SyllableCounter 기본값에 이미 들어 있음
const mae = pairs.reduce((a, [r, e]) => a + Math.abs(r - e * ratio), 0) / pairs.length;
const corr = (() => {
  const xs = pairs.map((p) => p[0]), ys = pairs.map((p) => p[1]);
  const mx = xs.reduce((a, b) => a + b) / xs.length, my = ys.reduce((a, b) => a + b) / ys.length;
  let sxy = 0, sxx = 0, syy = 0;
  xs.forEach((x, i) => { sxy += (x - mx) * (ys[i] - my); sxx += (x - mx) ** 2; syy += (ys[i] - my) ** 2; });
  return sxy / Math.sqrt(sxx * syy);
})();
console.log(`비교 ${pairs.length}초, 평균 오차 ${mae.toFixed(0)}음절/분, 상관 ${corr.toFixed(2)}`);
