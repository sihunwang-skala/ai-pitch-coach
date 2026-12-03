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
print("근거 있는 PAUSE 후보와 같은 문장 경계의 3상태 관측 통과")
