"""조각 크기 실험: 실시간 받아 적기 조각을 크게 하면 녹화를 따라가는지, 정확도는 어떤지.

배경: 기준 측정(tools/measure_stages.py)에서 지금 브라우저 방식(0.7초 쉬면 끊기, 최대 10초)은 조각이 평균 3초라
      조각마다 Whisper 호출 비용이 커서 노트북 CPU에서 녹화를 못 따라갔다(영상1: 처리 289초 > 녹화 304초에 가까움, 6조각 건너뜀).
비교: (최소, 최대) 초 = (0, 10) 지금 / (8, 20) / (15, 30). 최소보다 짧으면 쉬어도 끊지 않는다.
정확도: 같은 영상의 전체 받아 적기(data/기준측정/<세션>.json "full")를 기준으로 글자 오류율(CER, 띄어쓰기·문장부호 뺌).
        전체 받아 적기도 틀릴 수 있으므로 "전체 대비 얼마나 달라지나"이지 정답 대비 오류율은 아니다.
사용: .venv/bin/python tools/measure_chunks.py [세션ID ...]   (없으면 영상1·8 = 발표자 2명. 영상5~7은 소리가 작아 말소리 기준 0.012를 거의 못 넘어 뺌)
결과: docs/조각크기실험_1112.json
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from analysis import audio as A  # noqa: E402
from tools.measure_stages import DATA, SR, WORDS_OUT, measure_live, norm  # noqa: E402

OUT = ROOT / "docs" / "조각크기실험_1112.json"
CONFIGS = [(8.0, 20.0), (15.0, 30.0)]  # 지금 방식 (0, 10)은 기준 측정에서 잰 단어(data/기준측정 "live")로 정확도만 계산
DEFAULT = ["20261106-094927-e877", "20261106-100555-20c2"]


def cer(ref, hyp):
    """글자 편집 거리 / 기준 글자 수."""
    a, b = norm(ref), norm(hyp)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return round(prev[-1] / max(1, len(a)), 4)


def main():
    sids = sys.argv[1:] or DEFAULT
    res = {"configs": [list(c) for c in CONFIGS], "runs": {}}
    A.transcribe(np.zeros(SR, dtype=np.float32))  # 모델 미리 올림
    for sid in sids:
        full = json.loads((WORDS_OUT / f"{sid}.json").read_text())["full"]
        ref = " ".join(w["word"] for w in full)
        wav = A.load_audio(next((DATA / sid).glob("media.*")))
        saved = json.loads((WORDS_OUT / f"{sid}.json").read_text())
        res["runs"][sid] = {"duration": round(len(wav) / SR, 1),
                            "0-10": {"cer_vs_full": cer(ref, " ".join(w["word"] for w in saved["live"])),
                                     "note": "기준 측정(docs/기준측정_1112.json live)의 시간 값과 짝"}}
        for mn, mx in CONFIGS:
            live, words = measure_live(wav, mn, mx)
            live["cer_vs_full"] = cer(ref, " ".join(w["word"] for w in words))
            res["runs"][sid][f"{mn:g}-{mx:g}"] = live
            print(sid, f"({mn:g},{mx:g})", live, flush=True)
            OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print("저장:", OUT, flush=True)


if __name__ == "__main__":
    main()
