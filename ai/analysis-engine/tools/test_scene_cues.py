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
print(f"\n통과 {ok} / 실패 {fail}")
sys.exit(1 if fail else 0)
