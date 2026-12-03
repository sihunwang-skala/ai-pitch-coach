"""장면 카드 단서별 관측과 화면을 가리키는 말(scenes.observed_text·DEICTIC) 시험.

aligned는 단서 하나만 참이어도 참이라, 단서마다 무엇이 관측됐는지를 따로 남기고 문장은 관측만 쓰는지 확인한다.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from analysis import scenes  # noqa: E402

ok = fail = 0


def check(name, cond):
    global ok, fail
    ok, fail = (ok + 1, fail) if cond else (ok, fail + 1)
    print("통과" if cond else "실패", name)


cue = {"loud": True, "pause_after": False, "pitch": None, "gesture": True}
t = scenes.observed_text("하루 370통의 전화가 줄어듭니다.", cue, 3.5, 0.2, None)
check("관측된 단서만 문장에", t == "‘하루 370통의 전화가 줄어듭니다.’라고 말할 때 주변보다 음량이 컸어요, 손 움직임이 있었어요")
check("단서가 모두 거짓 → 관측되지 않음", "관측되지 않았어요" in scenes.observed_text("가", {"loud": False, "pause_after": False, "pitch": False, "gesture": False}, 0, 0, 0))
check("단서를 잴 수 없음 → 잴 수 없음", "잴 수 있는 강조 단서가 없었어요" in scenes.observed_text("가", {"loud": None, "pause_after": None, "pitch": None, "gesture": None}, None, None, None))
check("‘적절’ 같은 해석 낱말 없음", "적절" not in t and "잘" not in t)
for s, want in [("이 그래프를 보시면 민원이 30% 줄었습니다", True), ("여기 표에서 보듯이", True), ("오른쪽 숫자가 목표입니다", True),
                ("저희는 여섯 달 안에 바꾸겠습니다", False), ("이번 사업의 목표는", False)]:
    check(f"화면 가리키는 말 '{s}' → {want}", bool(scenes.DEICTIC.search(s)) == want)

import json
from analysis import pipeline

rubric = pipeline.load_rubric()
def example(word, start, end):
    return dict(word=word, start=start, end=end)

words = [example("가나다라", 0, 1), example("가나다라", 1, 2),
         example("가" * 20, 12, 14), example("나" * 19, 15, 16),
         example("가나다라", 30, 31), example("다", 69, 70)]
sentences = [dict(start=12, end=14, text="검토해 주십시오."),
             dict(start=15, end=16, text="2회입니다.")]
report = dict(duration=72, words=words, transcript=sentences, context=["request"],
              series={"pitch": [200.] * 72},
              messages={"checks": [dict(id="M1", text="하루 370통", t=12, **{"pass": True}),
                                    dict(id="M2", text="검토 요청", t=12, **{"pass": True})]})
out = scenes.build(report, rubric)
first, second, standalone = out["emphasis"]
check("보고서 1.9", pipeline.SCHEMA_VERSION == "1.9")
check("자료와 발화 문장 구별", first["message_text"] == "하루 370통" and second["message_text"] == "검토 요청")
check("한 문장에 매칭된 메시지별 라벨", first["labels"] == ["수치 전달", "요청", "도입", "마무리"]
      and second["labels"] == ["요청", "도입", "마무리"])
check("숫자 단독 구간은 메시지 아님", standalone["message_id"] is None and standalone["message_text"] is None)
check("측정 가능 두 개 중 관측 하나, 구형 필드 유지", (first["cues_expected"], first["cues_measurable"],
      first["cues_observed"], first["cue_count"], first["aligned"]) == (4, 2, 1, "1/2", True))
check("발화 전 간격", first["pause_before"] == 10 and standalone["pause_before"] == 1)
check("문장과 겹치는 10초 창 제외", first["rate_ratio"] == 2.5)
check("19음절 속도 보류", standalone["rate_ratio"] is None)
check("미선택 행동", first["selected_plan"] is None and first["plan_observation"] is None)
short = dict(report, words=words[2:3], transcript=sentences[:1])
only = scenes.build(short, rubric)["emphasis"][0]
check("이전 단어·비교 창 없음", only["pause_before"] is None and only["rate_ratio"] is None)
json.dumps(out, allow_nan=False)

print(f"\n통과 {ok} / 실패 {fail}")
sys.exit(1 if fail else 0)
