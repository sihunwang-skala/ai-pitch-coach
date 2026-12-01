import assert from "node:assert/strict";
import { visitSentences } from "../web/js/slide-transcript.js";

const words = [
  { start: 0, end: 1.2, word: "첫째" }, { start: 1, end: 2, word: "이어서" },
  { start: 2, end: 3, word: "탐색" }, { start: 3, end: 4, word: "재방문" },
  { start: 4, end: 5, word: "끝." },
];
const transcript = [{ start: 0, end: 4, text: "첫째 이어서 탐색 재방문" }, { start: 4, end: 5, text: "끝." }];
const starts = new Set(transcript.map((s) => s.start));
const at = (start, end) => visitSentences({ start, end }, words, transcript, starts);
assert.deepEqual(at(0, 1), [{ start: 0, text: "첫째" }]);
assert.deepEqual(at(1, 2), [{ start: 1, text: "이어서" }]);
assert.deepEqual(at(3, 5), [{ start: 3, text: "재방문" }, { start: 4, text: "끝." }]);
assert.deepEqual(at(5, 6), []);
assert.deepEqual(visitSentences({ start: 3, end: 5 }, [], transcript, starts), [transcript[1]]);
