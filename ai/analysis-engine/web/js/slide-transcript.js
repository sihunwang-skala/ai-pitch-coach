// 어절 수 집계와 동일하게 단어의 시작 시각으로 발표 구간을 정한다.
export function visitSentences(slide, words, transcript, sentenceStarts) {
  if (!words?.length) {
    // 단어 시각이 없는 예전 리포트에서는 경계에 걸친 문장을 나눌 수 없다.
    return transcript.filter((s) => slide.start <= s.start && s.start < slide.end && s.end <= slide.end);
  }
  const lines = [];
  for (const w of words) {
    if (w.start < slide.start || w.start >= slide.end) continue;
    if (!lines.length || sentenceStarts.has(w.start)) lines.push({ start: w.start, text: "" });
    const line = lines[lines.length - 1];
    line.text += (line.text ? " " : "") + w.word.trim();
  }
  return lines;
}
