"""STT 후보 모델을 예시 음성에 돌려 정확도·속도·군말 보존을 비교한다.

측정값
- CER: 원고 대비 글자 오류율 (한글만 남기고 비교, 낮을수록 좋음)
- 속도: 처리 시간 / 음성 길이 (RTF, 1보다 작으면 실시간보다 빠름)
- 군말 보존: 원고의 '음', '어'가 전사문에 남았는지 (전달력·자신감 평가에 필요)

사용: .venv/bin/python tools/compare_stt.py [모델 ...]
결과는 docs/stt_compare.json에 저장되고 표로 출력된다.
"""
import json
import re
import sys
import time
from pathlib import Path

import soundfile as sf
from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "samples" / "sample_first"
FILLER_PROMPT = "음, 어, 그러니까 발표를 시작하겠습니다."


def hangul(s):
    return re.sub(r"[^가-힣]", "", s)


def cer(ref, hyp):
    ref, hyp = hangul(ref), hangul(hyp)
    prev = list(range(len(hyp) + 1))
    for i, rc in enumerate(ref, 1):
        cur = [i]
        for j, hc in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rc != hc)))
        prev = cur
    return prev[-1] / max(len(ref), 1)


def fillers(text):
    return len(re.findall(r"(?:^|[\s,.])(음|어)(?=[\s,.]|$)", text))


def main():
    models = sys.argv[1:] or ["tiny", "base", "small", "large-v3-turbo"]
    truth = json.loads((SAMPLE / "truth.json").read_text())
    ref = truth["script"]
    want_fillers = fillers(ref)
    audio, _ = sf.read(SAMPLE / "audio.wav", dtype="float32")  # 16kHz 모노
    rows = []
    for name in models:
        t0 = time.time()
        model = WhisperModel(name, device="cpu", compute_type="int8")
        load = time.time() - t0
        for prompt in (None, FILLER_PROMPT):
            t0 = time.time()
            segs, info = model.transcribe(audio, language="ko",
                                          word_timestamps=True, initial_prompt=prompt,
                                          vad_filter=False)
            text = " ".join(s.text.strip() for s in segs)
            el = time.time() - t0
            rows.append({
                "model": name, "filler_prompt": prompt is not None,
                "cer": round(cer(ref, text), 3), "rtf": round(el / truth["duration"], 3),
                "sec": round(el, 1), "load_sec": round(load, 1),
                "fillers": f"{fillers(text)}/{want_fillers}", "text": text,
            })
            r = rows[-1]
            print(f"{name:16s} prompt={str(r['filler_prompt']):5s} CER={r['cer']:.3f} "
                  f"RTF={r['rtf']:.2f} 군말={r['fillers']}", flush=True)
    out = ROOT / "docs" / "stt_compare.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
