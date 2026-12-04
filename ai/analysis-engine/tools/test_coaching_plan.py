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
             words(.6) + [dict(w,start=w["start"]+10,end=w["end"]+10) for w in words(.6)],
             [dict(w,word=w["word"].replace("95", "9.5")) for w in words(.6)],
             [dict(w,word=w["word"].replace("미달", "초과")) for w in words(.6)]]:
    out = observe_pause(plans[0], clip)
    assert out["status"] == "UNAVAILABLE" and out["value"] is None and out["reason"]
# 문단을 빈 줄로 나눈 대본(팀 대본·백엔드 저장 형식)에서도 후보가 나오고, 그 anchor를 그대로 관측함 (12/4 W9 배포 시험:
# 빈 줄이 따로 한 대사로 잡혀 메시지 4개 모두 후보 0개였음). 고치기 전 코드면 여기서 실패
blank = "정답률 기준은 95% 이상입니다.\n\n미달 항목은 확대하지 않습니다.\n\n다음은 일정입니다."
blank_plans = pause_candidates(message, blank, source)
assert len(blank_plans) == 1 and blank_plans[0]["anchor_text"] == "정답률 기준은 95% 이상입니다.\n\n미달 항목은 확대하지 않습니다.", blank_plans
item = observe_pause(blank_plans[0], words(.6))
assert (item["status"], item["value"]) == ("OBSERVED", .6), item
# 빈 줄을 건너 이웃이 된 대사도 숫자·근거 검사는 그대로
assert not pause_candidates(message, blank.replace("95%", "90%"), source)
# 빈 줄만 있는 글·빈 글은 대사가 없음
from analysis.coaching_plan import sentences
assert sentences("\n\n\n") == [] and sentences("") == [] and sentences(None) == []
# B(12/4 사용자 결정): 메시지가 한 문장에만 든 실제 대본 — 그 문장과 다음 대사 사이에 쉼을 권함. 대본의 끊어 읽기 "/"·"//"와
# 무대 지시 "[손 들기]"는 대사가 아니고, 관측 때 받아 적은 단어와 정렬됨. 고치기 전 코드면 후보 []
hanbit = ("다음은 보안입니다.\n\n민원 내용에는 이름과 주소, 연락처가 들어갑니다.\n\n"
          "그래서 모든 처리는 한빛시 전산실 안의 서버에서 하고, / 외부 AI 서비스로는 개인정보를 한 글자도 보내지 않습니다. //\n\n"
          "[손 들기] 상담 기록은 개인정보를 가린 뒤에만 씁니다.")
hb_msg, hb_src = "모든 처리는 한빛시 전산실 안에서 합니다.", "모든 처리는 한빛시 전산실 내부 서버에서 하며 외부로 개인정보를 보내지 않는다"
hb = pause_candidates(hb_msg, hanbit, hb_src)
assert len(hb) == 1 and hb[0]["anchor_text"].startswith("그래서 모든 처리는") and hb[0]["anchor_text"].endswith("씁니다."), hb
said = [dict(word="그래서 모든 처리는 한빛시", start=10, end=11), dict(word="전산실 안의 서버에서 하고", start=11, end=12),
        dict(word="외부 AI 서비스로는 개인정보를", start=12, end=13), dict(word="한 글자도 보내지 않습니다.", start=13, end=14),
        dict(word="상담 기록은 개인정보를", start=14.7, end=15.5), dict(word="가린 뒤에만 씁니다.", start=15.5, end=16)]
item = observe_pause(hb[0], said)
assert (item["status"], item["value"]) == ("OBSERVED", .7), item
# 흔한 낱말 하나("한빛시")만 겹친 인사 문장에는 권하지 않음(MIN_SHARED_TERMS)
assert not pause_candidates(hb_msg, "안녕하십니까. 한빛시 콜센터 소개입니다. 감사합니다.", hb_src)
# 메시지 문장이 마지막 대사면 앞 대사와 묶음
last = pause_candidates(hb_msg, "다음은 보안입니다.\n\n모든 처리는 한빛시 전산실 안의 서버에서 합니다.", hb_src)
assert last and last[0]["anchor_text"].startswith("다음은 보안입니다."), last
# 대본 숫자가 원문과 다르면(90% ≠ 95%) 여전히 권하지 않음
assert not pause_candidates("정답률 95%에 못 미치는 항목은 확대하지 않습니다.",
                            "시범 기간에 정답률이 90%에 미치지 못하면 그 항목은 확대하지 않습니다.\n\n다음은 효과입니다.",
                            "정답률이 95%에 못 미치는 항목은 확대하지 않는다")
# 12/4 W9 배포 시험(사용자 결정 A): 받아쓰기 오류가 있어도 같은 대사로 보고 쉼을 잰다(유사도 MATCH_MIN 이상, 숫자는 정확히)
# 앞 단어에 잡음이 붙은 경우("오답정답률") — 예전엔 글자 그대로만 찾아 보류
noisy = [dict(w, word="오답" + w["word"]) if i == 0 else w for i, w in enumerate(words(.6))]
assert observe_pause(plans[0], noisy)["status"] == "OBSERVED"
# 실제 W9 4장: 대본 "한빛시 … 안의", 받아쓰기 "한비씨 … 안에" — 고치기 전 코드면 UNAVAILABLE
from analysis.coaching_plan import pause_candidates as _pc
w9 = _pc("모든 처리는 한빛시 전산실 안에서 합니다.",
         "그래서 모든 처리는 한빛시 전산실 안의 서버에서 하고, / 외부 AI 서비스로는 개인정보를 한 글자도 보내지 않습니다.\n\n"
         "상담 기록은 개인정보를 가린 뒤에만 학습과 개선에 씁니다.",
         "모든 처리는 한빛시 전산실 내부 서버에서 하며 외부로 개인정보를 보내지 않는다")[0]
stt = [dict(word="그래서 모든 처리는 한비씨", start=113.97, end=115.2), dict(word="전산실 안에 서버에서 하고,", start=115.2, end=116.9),
       dict(word="외부 AI 서비스로는 개인정보를", start=117.0, end=118.6), dict(word="한 글자도 보내지 않습니다.", start=118.6, end=120.1),
       dict(word="상담 기록은 개인정보를 가린 뒤에만", start=120.7, end=122.4), dict(word="학습과 개선에 씁니다.", start=122.4, end=123.9)]
got = observe_pause(w9, stt)
assert (got["status"], got["value"]) == ("OBSERVED", 0.6), got
# 같은 대사인데 숫자만 다르게 받아 적힌 자리는 여전히 다른 대사(위 9.5%·1/2 사례와 같은 규칙)
assert observe_pause(plans[0], [dict(w, word=w["word"].replace("95", "85")) for w in words(.6)])["status"] == "UNAVAILABLE"
# #376 지원 님 리뷰 1: 경계가 한 받아쓰기 조각 안("보관합니다. 이")이면 보류 — 짧은 '이'를 앞 대사 오차로 흡수하지 않음
keep = {"kind": "PAUSE", "anchor_text": "이번 분기에는 상담 기록을 모두 보관합니다. 이 기록은 다음 분기 분석에 사용합니다."}
split = [dict(word="이번 분기에는 상담 기록을 모두", start=1.0, end=2.4), dict(word="보관합니다. 이", start=2.4, end=3.2),
         dict(word="기록은 다음 분기 분석에 사용합니다.", start=3.8, end=5.5)]
assert observe_pause(keep, split)["status"] == "UNAVAILABLE"
clean = [dict(word="이번 분기에는 상담 기록을 모두", start=1.0, end=2.4), dict(word="보관합니다.", start=2.4, end=3.2),
         dict(word="이 기록은 다음 분기 분석에 사용합니다.", start=3.8, end=5.5)]
assert observe_pause(keep, clean)["status"] == "OBSERVED"
# #376 지원 님 리뷰 2: 부호가 다른 수치는 다른 대사("-5%" ≠ "+5%")
sign = {"kind": "PAUSE", "anchor_text": "지난 분기 대비 영업 이익률은 -5%입니다. 다음은 비용입니다."}
def said_rate(v):
    return [dict(word=f"지난 분기 대비 영업 이익률은 {v}입니다.", start=1.0, end=3.0), dict(word="다음은 비용입니다.", start=3.6, end=4.5)]
assert observe_pause(sign, said_rate("+5%"))["status"] == "UNAVAILABLE"
assert observe_pause(sign, said_rate("5%"))["status"] == "UNAVAILABLE"
assert observe_pause(sign, said_rate("-5%"))["status"] == "OBSERVED"
# 12/4 QA: 메시지 문장을 장 가운데 넣으면 이웃 대사의 다른 숫자("다음 두 달은") 때문에 후보가 0개였다
MID = "일정은 여섯 달입니다.\n첫 두 달은 질문 삼백 개를 정리합니다.\n시범 운영 정답률이 95%에 못 미치는 항목은 확대하지 않습니다.\n다음 두 달은 시범 운영을 합니다."
SRC_MID = "시범 운영 기간 정답률이 95%에 못 미치는 항목은 확대하지 않는다"
got = pause_candidates("시범 운영 정답률 95% 미달 항목 확대 제외", MID, SRC_MID)
assert got and "95%" in got[0]["anchor_text"], got
assert not pause_candidates("시범 운영 정답률 95% 미달 항목 확대 제외", MID.replace("95%", "90%"), SRC_MID)  # 숫자가 다르면 여전히 없음
print("근거 있는 PAUSE 후보와 같은 문장 경계의 3상태 관측 통과")
