"""말소리 기준 실험 (S4): 고정 RMS 0.012 vs 소음 바닥에 맞춘 기준(adaptive), 조각 15~30초.

배경: 고정 0.012는 소리가 큰 영상에서도 덩어리의 약 20%만 말소리로 봄(영상 8 7.7%, 영상 5~7 0.5~1.1%) → 조각이 덜 잘리고 빠짐.
비교: 영상 1·4·5·8, (15,30) 조각에서 고정 vs adaptive. 정확도는 전체 받아 적기 대비 글자 차이(CER)와 덮은 비율(전체 단어 중 조각 단어에 시각이 겹치는 것).
영상 5는 기준 측정 단어 파일이 있어 전체 받아 적기와 비교 가능.
사용: .venv/bin/python tools/measure_threshold.py [세션ID ...]
결과: docs/말소리기준실험_1112.json
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from analysis import audio as A  # noqa: E402
from tools.measure_chunks import cer  # noqa: E402
from tools.measure_stages import DATA, SR, WORDS_OUT, measure_live  # noqa: E402

OUT = ROOT / "docs" / "말소리기준실험_1112.json"
DEFAULT = ["20261106-094927-e877", "20261106-095643-6509", "20261106-095910-b5ec", "20261106-100555-20c2"]


def coverage(full, live):
    hit = sum(any(min(w["end"], x["end"]) > max(w["start"], x["start"]) for x in live) for w in full)
    return round(hit / max(1, len(full)), 3)


def main():
    sids = sys.argv[1:] or DEFAULT
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    A.transcribe(np.zeros(SR, dtype=np.float32))
    for sid in sids:
        full = json.loads((WORDS_OUT / f"{sid}.json").read_text())["full"]
        ref = " ".join(w["word"] for w in full)
        wav = A.load_audio(next((DATA / sid).glob("media.*")))
        res.setdefault(sid, {})
        for name, adaptive in [("fixed", False), ("adaptive", True)]:
            live, words = measure_live(wav, 15.0, 30.0, adaptive)
            live["cer_vs_full"] = cer(ref, " ".join(w["word"] for w in words))
            live["coverage"] = coverage(full, words)
            res[sid][name] = live
            print(sid, name, live, flush=True)
            OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
