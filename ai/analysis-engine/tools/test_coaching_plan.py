"""선택 당시 두 문장의 경계에 있는 쉼만 센다."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis.coaching_plan import pause_candidates, observe_pause

line = "정답률 기준은 95% 이상입니다. 미달 항목은 확대하지 않습니다."
source = "시범 운영의 정답률은 95% 이상이어야 하고 미달 항목은 확대하지 않는다."
message = "정답률 95% 이상, 미달 항목 확대 제외"
plans = pause_candidates(message, line, source)
assert len(plans) == 1 and plans[0]["kind"] == "PAUSE"
assert plans[0]["anchor_text"] in line
assert not pause_candidates(message, line, "")
assert not pause_candidates(message, line, source.replace("95%", "90%"))
assert not pause_candidates(message.replace("95%", "90%"), line, source)
assert not pause_candidates(message, "미달 항목은 확대하지 않습니다.", source)
assert not pause_candidates(message, line, "할인율은 95%입니다.")
assert observe_pause(None, []) is None

def words(gap):
    return [dict(word="정답률 기준은", start=1, end=2), dict(word="95 % 이상입니다", start=2, end=3),
            dict(word="미달 항목은", start=3+gap, end=5), dict(word="확대하지 않습니다.", start=5, end=6)]
for gap, expected in [(0, "NOT_OBSERVED"), (.2, "NOT_OBSERVED"), (.5, "OBSERVED"),
                      (.6, "OBSERVED"), (1., "OBSERVED"), (1.2, "NOT_OBSERVED")]:
    item = observe_pause(plans[0], words(gap))
    assert (item["status"], item["value"], item["unit"]) == (expected, gap, "s"), item
for clip in [[], words(.6)[:2], [dict(word=line, start=1, end=6)],
             [dict(w, word="오답" + w["word"]) if i == 0 else w for i,w in enumerate(words(.6))],
             words(.6) + [dict(w,start=w["start"]+10,end=w["end"]+10) for w in words(.6)],
             [dict(w,word=w["word"].replace("95", "9.5")) for w in words(.6)],
             [dict(w,word=w["word"].replace("미달", "초과")) for w in words(.6)]]:
    out = observe_pause(plans[0], clip)
    assert out["status"] == "UNAVAILABLE" and out["value"] is None and out["reason"]
print("근거 있는 PAUSE 후보와 같은 문장 경계의 3상태 관측 통과")
