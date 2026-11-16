"""2단계 A 확인: 녹화 중 받아 적은 단어를 최종 분석이 다시 쓸 때, 업로드 분석과 점수가 얼마나 다른가 (계획 L-2의 규칙 부분, L-4).

1. 영상 소리를 브라우저와 같은 규칙(SpeechChunks: 15~30초, 말소리 기준 자동)으로 자르고 조각마다 받아 적는다 = 녹화 중 서버에 쌓이는 것
2. drop_every > 0 이면 N번째 조각마다 버려 "건너뛴 조각"을 만든다 → 최종 분석이 빠진 구간만 다시 받아 적는지 본다
3. pipeline.analyze(live=...)와 analyze(words=전체 받아 적기)를 LLM 없이(use_llm=False) 돌려 항목 점수·종합·구간 지적 수를 비교
   LLM 판정(메시지·구성·코칭)은 같은 입력에도 흔들려 따로 본다(L-2의 나머지, S5)
리포트는 저장하지 않는다. 전체 받아 적기는 data/기준측정/<세션>.json "full"을 쓴다(없으면 새로 받아 적음).
사용: .venv/bin/python tools/test_live_reuse.py [drop_every] [세션ID ...]
결과: docs/실시간재사용시험_1116.json (11/12 것은 _1112.json)
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from analysis import audio as A  # noqa: E402
from analysis.pipeline import analyze  # noqa: E402
from tools.measure_stages import DATA, PROJECTS, SR, WORDS_OUT, SpeechChunks  # noqa: E402

OUT = ROOT / "docs" / "실시간재사용시험_1116.json"  # 11/12 결과(조각 겹치기 전)는 _1112.json
DEFAULT = ["20261106-094927-e877", "20261106-095643-6509", "20261106-095910-b5ec", "20261106-100555-20c2"]


def live_from(wav, drop_every):
    ch = SpeechChunks(SR, min_sec=15.0, max_sec=30.0, adaptive=True, overlap=2.5)
    for i in range(0, len(wav), 683):
        ch.push(wav[i:i + 683], i / SR)
    ch.flush()
    words, covered, dropped = [], [], []
    for k, (start, end, pcm) in enumerate(ch.chunks, 1):
        if drop_every and k % drop_every == 0:
            dropped.append([round(start, 1), round(end, 1)])
            continue
        pcm16 = (np.clip(pcm, -1, 1) * 32767).astype("<i2").astype(np.float32) / 32768.0
        end = start + len(pcm) / SR
        prev_end = max((b for _, b in covered), default=None)
        words = A.splice_words(words, A.transcribe(pcm16, A.STT_MODEL, start), start, end, prev_end)  # 서버 live_transcribe와 같은 계산
        covered.append([round(start, 2), round(end, 2)])
    return {"words": words, "covered": covered}, dropped


def main():
    args = sys.argv[1:]
    drop = int(args.pop(0)) if args and args[0].isdigit() else 0
    sids = args or DEFAULT
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    A.transcribe(np.zeros(SR, dtype=np.float32))
    for sid in sids:
        d = DATA / sid
        tl = json.loads((d / "timeline.json").read_text())
        pid = tl.get("project_id")
        pr = json.loads((PROJECTS / f"{pid}.json").read_text()) if pid and (PROJECTS / f"{pid}.json").exists() else None
        media = next(d.glob("media.*"))
        wf = WORDS_OUT / f"{sid}.json"
        full = json.loads(wf.read_text())["full"] if wf.exists() else None
        base = analyze(media, tl, sid, use_llm=False, log=lambda m: None, words=full, reuse_words=full is not None, project=pr)
        wav = A.load_audio(media)
        live, dropped = live_from(wav, drop)
        logs = []
        t = time.time()
        rep = analyze(media, tl, sid, use_llm=False, log=logs.append, project=pr, live=live)
        items = {k: (base["items"][k]["score"], rep["items"][k]["score"]) for k in base["items"]}
        out = {"drop_every": drop, "dropped": dropped, "after_stop_sec": round(time.time() - t, 1),
               "stt_sec": rep["timing"].get("stt"), "gap_log": [m for m in logs if "다시 받아 적음" in m],
               "total": (base["total"], rep["total"]), "items": items,
               "max_item_diff": round(max(abs(a - b) for a, b in items.values() if a is not None and b is not None), 2),
               "findings": (len(base["findings"]), len(rep["findings"])),
               "words": (len(base["words"]), len(rep["words"])), "models_stt": rep["models"]["stt"]}
        res[f"{sid}·drop{drop}"] = out
        print(sid, out, flush=True)
        OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
