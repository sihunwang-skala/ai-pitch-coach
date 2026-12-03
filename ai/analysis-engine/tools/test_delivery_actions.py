"""원문 근거와 실제 같은 메시지 행에서만 선택한 행동을 판정한다."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis.delivery_actions import suggest, observe

line = "두 열을 비교하면 정답률 기준은 95% 이상입니다."
slide = "비교표. 두 열을 비교하면 정답률 기준은 95% 이상입니다."
plans = {p["kind"]:p for p in suggest(line, line, slide)}
assert set(plans) == {"SLOWER", "VOLUME", "PITCH", "GESTURE"}
assert all(p["anchor_text"] == line for p in plans.values())
assert "GESTURE" not in {p["kind"] for p in suggest(line,line,line)}
assert not suggest(line, line, slide.replace("95", "90"))
assert not suggest("95% 이상입니다.", "95% 이상입니다.", "195% 이상입니다.")
assert not suggest("다른 메시지입니다.", line, slide)
row = dict(message_id="M1", loud_db_delta=3.2, pitch_delta=2.1, rate_ratio=.88, gesture=False,
           cues={"loud":True, "pitch":True, "gesture":False})
for k in plans:
    out=observe(plans[k], "M1", row, line)
    assert out["status"] == ("NOT_OBSERVED" if k=="GESTURE" else "OBSERVED")
    assert observe(plans[k], "M2", row, line)["status"] == "UNAVAILABLE"
    assert observe(plans[k], "M1", row, "다른 문장.")["status"] == "UNAVAILABLE"
    assert observe(plans[k], "M1", {}, line)["value"] is None
assert observe(plans["SLOWER"], "M1", dict(row, rate_ratio=1), line)["status"]=="NOT_OBSERVED"
assert observe(plans["VOLUME"], "M1", dict(row,loud_db_delta=0,cues={"loud":False}),line)["value"]==0
assert observe(plans["GESTURE"],"M1",dict(row,gesture=None),line)["status"]=="UNAVAILABLE"
assert observe(None,"M1",row,line) is None
print("네 행동의 근거·선택·정렬·측정 불가 처리 통과")
