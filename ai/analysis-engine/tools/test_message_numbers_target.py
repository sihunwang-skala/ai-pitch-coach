"""메시지 숫자 확인의 대상·철회 시험 (#220 지원 님 리뷰 P2, 구현기록 203). LLM 안 씀.

왜: 발표 전체 길이 공유 낱말 하나("교육")만으로 다른 대상의 같은 숫자를 인정했고, 창 안에서 고쳐 말해 철회한 앞 값도 인정했다.
무엇을
  1. 다른 대상: 메시지 "취약계층 디지털 교육을 6000명에게", 먼 문장 "내부 직원 교육 참가자는 6000명" → 6000명 빠뜨림
  2. 철회: 인용 "디지털 교육을 6000명, 아 죄송합니다 4200명으로 정정" → 6000명 빠뜨림
  3. 정정 뒤 값은 먼 문장에서도 인정: "총 5,000명, 아 죄송합니다 6000명을 교육합니다" → 빠뜨림 없음
  4. 조사가 덜 떨어진 대상("최소 목표인 사천이백 명" ↔ 메시지 "최소 목표 4,200명")은 같은 대상 → 빠뜨림 없음
판정: assert 모두 통과 / 실행: .venv/bin/python tools/test_message_numbers_target.py (엔진 폴더에서)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import llm  # noqa: E402


def S(texts):
    return [{"start": float(i), "end": i + 0.9, "text": t} for i, t in enumerate(texts)]


def main():
    msg = "취약계층 디지털 교육을 6000명에게 제공합니다"
    fl = ["다음 내용입니다"] * 5
    s = S(["취약계층 디지털 교육을 제공합니다"] + fl + ["내부 직원 교육 참가자는 6000명입니다"])
    assert llm._missing_numbers(msg, s[0]["text"], s, 0.0) == ["6000명"]
    s = S(["취약계층 디지털 교육을 6000명, 아 죄송합니다 4200명으로 정정하겠습니다"])
    assert llm._missing_numbers(msg, s[0]["text"], s, 0.0) == ["6000명"]
    s = S(["취약계층 디지털 교육을 제공합니다"] + fl + ["총 5,000명, 아 죄송합니다 6000명을 교육합니다"])
    assert llm._missing_numbers(msg, s[0]["text"], s, 0.0) == []
    m2 = "최소 목표 4,200명 대비 교육을 확대한다"
    s = S(["교육을 확대하겠습니다"] + fl + ["최소 목표인 사천이백 명보다 훨씬 많은 인원입니다"])
    assert llm._missing_numbers(m2, s[0]["text"], s, 0.0) == []
    # 5. 지원 님 재리뷰: 인용이 정정 앞에서 잘림("취약계층 교육은 6000명") → 원래 문장으로 보면 6000은 철회 → 빠뜨림
    s = S(["취약계층 교육은 6000명, 아 죄송합니다 4200명으로 정정합니다."])
    assert llm._missing_numbers("취약계층 교육을 6000명에게 제공합니다", "취약계층 교육은 6000명", s, 0.0) == ["6000명"]
    print("메시지 숫자 대상·철회 시험 통과 5/5")


if __name__ == "__main__":
    main()
