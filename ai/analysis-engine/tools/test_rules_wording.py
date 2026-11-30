"""규정 점검 문구·24시간 약속 시험 (구현기록 168).

왜: 11/30 녹화 6편(가상 한빛시) 규정 점검에서 ① "제한 5분 0초을 13초 넘김"(어색한 문구) ② "46초 남김(15%, 15% 넘게)"(반올림 모순)
③ 말한 "24시간"이 제안서 표 한 칸("저녁·주말 응대 | 불가 | 24시간")에 있는데 낱말 겹침이 없어 "제안서 밖 약속" 오탐(2편)이 나왔다.
판정: 문구가 아래와 같고, 24시간은 제안서 표에 있으면 찾은 것으로, 제안서에 없는 "무상 유지보수 3년"은 그대로 잡는다.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import rules as R  # noqa: E402

bad = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got)
    if not ok:
        bad.append(name)


check("넘김 문구", R.check_time({"time_limit_min": 5}, 313)["message"], "제한 5분을 13초 넘김")
check("1분 넘게 넘김", R.check_time({"time_limit_min": 5}, 386)["message"], "제한 5분을 1분 26초 넘김")
check("15% 경계 소수", R.check_time({"time_limit_min": 5}, 254)["message"].split(" — ")[0], "제한 5분 중 46초 남김(15.3%, 15% 넘게)")
check("남김 23%", R.check_time({"time_limit_min": 5}, 231)["message"].split(" — ")[0], "제한 5분 중 1분 9초 남김(23%, 15% 넘게)")
doc = R._split_doc("저희는 여섯 달 안에 반복 문의를 바로 답하는 서비스로 바꾸겠습니다.\n저녁·주말 응대 | 불가 | 24시간\n무상 유지보수 1년을 제공한다.")
def found(said):
    return {p["frag"]: bool(R.find_in_doc(said, p, doc)[0]) for p in R.promises_in(said)}


g1 = found("저희는 6개월 안에 반복 문의를 밤낮 없이 바로 답하고 2시간 24시간 안내합니다")
check("24시간은 표에 있어 찾음", g1.get("24시간"), True)
check("6개월 = 여섯 달", g1.get("6개월 안에"), True)
g2 = found("그리고 무상 유지보수 3년을 드립니다")
check("무상 유지보수 3년은 못 찾음", next((v for k, v in g2.items() if "3년" in k), None), False)
print("실패:", bad or "없음")
sys.exit(1 if bad else 0)
