"""메시지 추출이 고정 시드를 쓰는지 시험 (결정기록 34, 구현기록 125)

무엇을: messages.extract가 call_llm에 시드를 넘기는지 — 1번째 SEED, 다시 물을 때 SEED+1, LLM_SEED=off(SEED None)면 None
입력: 가짜 call_llm(실제 LLM 안 부름) + 슬라이드 2장
판정: 넘어간 seed·temperature 값을 기록해 기대값과 비교
사용: .venv/bin/python tools/test_extract_seed.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import llm, messages  # noqa: E402

slides = [{"n": 1, "text": "표지"}, {"n": 2, "text": "하루 전화 370통 감소"}]
calls = []


def fake(system, user, schema, temperature=0.2, out_tokens=2048, warn=None, seed=None):
    calls.append((temperature, seed))
    return {"messages": []}  # 아무것도 안 남겨 2번째 질문까지 가게 함


orig_call, orig_seed = llm.call_llm, llm.SEED
llm.call_llm = fake
ok = True
try:
    for seed_set, want in [(7, [(0.2, 7), (0.4, 8)]), (None, [(0.2, None), (0.4, None)])]:
        calls.clear()
        llm.SEED = seed_set
        messages.extract(slides, "", n=(3, 5))
        good = calls == want
        ok &= good
        print(f"SEED={seed_set}: {calls} 기대 {want} → {'통과' if good else '실패'}")
finally:
    llm.call_llm, llm.SEED = orig_call, orig_seed
print("모두 통과" if ok else "실패 있음")
sys.exit(0 if ok else 1)
