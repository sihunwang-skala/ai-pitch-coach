"""문장별 사전 코칭 연결 시험 (W-E8, 12/3 작업문서 C9·F14 · W5 완료 기준: 선택·미선택·옛 회차·미정렬·다른 제안 메시지).

무엇
  ① suggest API: 한빛시 M1 → PAUSE 후보 1개(대사 안의 실제 두 문장), 원문 근거가 발표 건 문서에 없으면 [],
     발표 건에 없는 메시지(다른 제안의 메시지) 404, 너무 긴 입력 400
  ② attach: 고른 PAUSE가 메시지 구간 주변에서 0.6초 쉼 → OBSERVED, 0.2초 → NOT_OBSERVED
  ③ 미선택(coaching_plans 없음) → coaching_outcomes [] · emphasis의 selected_plan null 그대로 (옛 회차도 같음)
  ④ 미정렬(고른 메시지가 emphasis에 없음) → 시각 null + UNAVAILABLE 사유, emphasis 행을 꾸며 넣지 않음
  ⑤ 모양이 틀린 계획·모르는 종류는 무시, 같은 메시지 두 번이면 처음 것 / VOLUME은 W-J1 cues로
  ⑥ 점수·findings 영향 없음(F14)
실행: .venv/bin/python tools/test_coaching_attach.py
"""
import copy
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402
from analysis import plans  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


SCRIPT = "정답률 기준은 95% 이상입니다. 미달 항목은 확대하지 않습니다."
SOURCE = "시범 운영의 정답률은 95% 이상이어야 하고 미달 항목은 확대하지 않는다."
PROJECT = {"id": "abcd1234", "title": "한빛시", "bid_type": "모름", "created": "2026-12-03T00:00:00",
           "messages": [{"id": "M1", "text": "정답률 95% 이상, 미달 항목 확대 제외"}, {"id": "M3", "text": "상담사 2명이 매주 검토"}],
           "proposal_text": SOURCE, "rfp_text": "", "slides_text": ""}

# ① suggest
real = server.PROJECTS
try:
    with tempfile.TemporaryDirectory() as d:
        server.PROJECTS = Path(d)
        server.save_project(copy.deepcopy(PROJECT))
        c = TestClient(server.app)
        url = "/api/projects/abcd1234/coaching-plan/suggest"
        r = c.post(url, json={"message_id": "M1", "slide_no": 4, "revision": "r1", "script_quote": SCRIPT, "source_quote": SOURCE})
        j = r.json()
        check("① 200·PAUSE 후보 1개", (r.status_code, [x["kind"] for x in j["candidates"]]), (200, ["PAUSE"]))
        check("① 후보 대사는 그 장 대본의 실제 두 문장", j["candidates"][0]["anchor_text"] in SCRIPT, True)
        check("① 판본·장 그대로 돌려줌", (j["revision"], j["slide_no"]), ("r1", 4))
        # W-B8(#347) 계약: 대본 전체·장표 글을 보내면 엔진이 근거·대본 인용을 골라 돌려줌
        r = c.post(url, json={"message_id": "M1", "message_text": PROJECT["messages"][0]["text"], "slide_no": 4, "revision": "r2",
                              "script_text": "안녕하십니까. " + SCRIPT + " 다음은 비용입니다.", "source_text": "정답률 95% 이상"})
        j = r.json()
        check("#347 계약: 후보 PAUSE·근거는 등록 문서 문장·대본 인용은 두 대사", ([x["kind"] for x in j["candidates"]], j["source_quote"], j["script_quote"]),
              (["PAUSE"], SOURCE, SCRIPT))
        # #342 재재재리뷰: 자동 인용에서 한 문장 안의 다른 지표 숫자(만족도 95%)를 정답률 근거로 고르면 안 됨 — 대조군과 한 쌍
        for label, doc, want_n in (("정답률 9.5%·만족도 95% → 후보 없음", "정답률은 9.5%이고 만족도는 95%이며 미달 항목은 확대하지 않는다.", 0),
                                   ("대조군 정답률 95%·만족도 9.5% → 후보 1", "정답률은 95%이고 만족도는 9.5%이며 미달 항목은 확대하지 않는다.", 1)):
            server.save_project({**copy.deepcopy(PROJECT), "proposal_text": doc})
            r = c.post(url, json={"message_id": "M1", "message_text": PROJECT["messages"][0]["text"], "script_text": SCRIPT, "source_text": ""})
            check(f"재재재리뷰 {label}", len(r.json()["candidates"]), want_n)
        server.save_project(copy.deepcopy(PROJECT))
        r = c.post(url, json={"message_id": "M3", "message_text": "상담사 2명이 매주 검토", "script_text": SCRIPT, "source_text": ""})
        check("#347 계약: 등록 문서에 근거 없는 메시지 → 후보·인용 없음", (r.json()["candidates"], r.json()["source_quote"]), ([], None))
        r = c.post(url, json={"message_id": "M1", "script_quote": SCRIPT, "source_quote": "문서에 없는 근거 정답률 95% 이상 미달 항목"})
        check("① 근거가 발표 건 문서에 없으면 []", r.json()["candidates"], [])
        check("① 다른 제안의 메시지 → 404", c.post(url, json={"message_id": "M9", "script_quote": SCRIPT, "source_quote": SOURCE}).status_code, 404)
        check("① 너무 긴 대본 → 400", c.post(url, json={"message_id": "M1", "script_quote": "가" * 5001, "source_quote": SOURCE}).status_code, 400)
        # #342 지원 님 리뷰 1: 원문은 9.5%인데 요청 근거를 95%로 → 후보 없음
        server.save_project({**copy.deepcopy(PROJECT), "proposal_text": SOURCE.replace("95%", "9.5%")})
        check("리뷰1 원문 9.5% ↔ 요청 95% → 후보 없음",
              c.post(url, json={"message_id": "M1", "script_quote": SCRIPT, "source_quote": SOURCE}).json()["candidates"], [])
        # 재리뷰: 다른 문서(RFP)나 같은 문서 다른 문단의 다른 지표 95%로 통과하면 안 됨
        bad = SOURCE.replace("95%", "9.5%")
        for name, extra in (("RFP의 만족도 95%", {"rfp_text": "별첨 사용자 만족도 목표는 95%입니다."}),
                            ("같은 제안서 다른 문단의 만족도 95%", {"proposal_text": bad + "\n\n사용자 만족도 목표는 95%입니다."})):
            server.save_project({**copy.deepcopy(PROJECT), "proposal_text": bad, **extra})
            check(f"재리뷰 {name} → 정답률 9.5% 근거로 95% 후보 없음",
                  c.post(url, json={"message_id": "M1", "script_quote": SCRIPT, "source_quote": SOURCE}).json()["candidates"], [])
        # 재재리뷰: 다른 지표 95%가 앞 문단 / 같은 문장 앞에 있을 때도 후보 없음
        for name, text in (("앞 문단", "사용자 만족도 목표는 95%입니다.\n" + bad),
                           ("같은 문장 앞", "만족도 95%와 함께 " + bad)):
            server.save_project({**copy.deepcopy(PROJECT), "proposal_text": text})
            check(f"재재리뷰 {name}의 다른 지표 95% → 후보 없음",
                  c.post(url, json={"message_id": "M1", "script_quote": SCRIPT, "source_quote": SOURCE}).json()["candidates"], [])
        server.save_project({**copy.deepcopy(PROJECT), "proposal_text": "사용자 만족도 목표는 95%입니다.\n" + SOURCE})
        check("재재리뷰 앞 문단에 다른 95%가 있어도 정상 95% 원문은 추천",
              len(c.post(url, json={"message_id": "M1", "script_quote": SCRIPT, "source_quote": SOURCE}).json()["candidates"]), 1)
        server.save_project({**copy.deepcopy(PROJECT), "rfp_text": "별첨 사용자 만족도 목표는 95%입니다.",
                             "proposal_text": "개요입니다.\n" + SOURCE + "\n다음 문단입니다."})
        check("재리뷰 정상 95% 원문은 다른 문서·문단이 있어도 추천",
              len(c.post(url, json={"message_id": "M1", "script_quote": SCRIPT, "source_quote": SOURCE}).json()["candidates"]), 1)
        server.save_project(copy.deepcopy(PROJECT))
        check("① 없는 발표 건 → 404", c.post("/api/projects/ffff0000/coaching-plan/suggest",
                                                json={"message_id": "M1", "script_quote": SCRIPT, "source_quote": SOURCE}).status_code, 404)
finally:
    server.PROJECTS = real

PLAN = plans.coaching_plan.pause_candidates(PROJECT["messages"][0]["text"], SCRIPT, SOURCE)[0]


def report(gap):
    words = [{"start": 10.0, "end": 11.0, "word": "정답률 기준은"}, {"start": 11.0, "end": 12.0, "word": "95% 이상입니다."},
             {"start": 12.0 + gap, "end": 13.0 + gap, "word": "미달 항목은"}, {"start": 13.0 + gap, "end": 14.0 + gap, "word": "확대하지 않습니다."}]
    return {"words": words, "total": 3.2, "findings": [{"code": "FAST"}],
            "transcript": [{"start": 10.0, "end": 12.0, "text": "정답률 기준은 95% 이상입니다."}],
            "emphasis": [{"message_id": "M1", "t0": 10.0, "t1": 12.0, "loud_db_delta": 3.5, "pitch_delta": None,
                          "rate_ratio": 0.9, "gesture": None, "cues": {"loud": True, "pitch": None}, "selected_plan": None,
                          "plan_observation": None},
                         {"message_id": None, "t0": 20.0, "t1": 22.0, "selected_plan": None, "plan_observation": None}]}


snap = [{"message_id": "M1", **PLAN}]
rep = plans.attach(report(0.6), {"coaching_plans": snap})
row = rep["emphasis"][0]
check("② 0.6초 쉼 → OBSERVED", (row["plan_observation"]["status"], row["plan_observation"]["value"]), ("OBSERVED", 0.6))
check("② emphasis에 고른 계획", row["selected_plan"]["kind"], "PAUSE")
check("② coaching_outcomes 한 줄(시각 있음)", [(o["message_id"], o["t0"], o["plan_observation"]["status"]) for o in rep["coaching_outcomes"]],
      [("M1", 10.0, "OBSERVED")])
check("② 0.2초 → NOT_OBSERVED", plans.attach(report(0.2), {"coaching_plans": snap})["emphasis"][0]["plan_observation"]["status"], "NOT_OBSERVED")
check("② 메시지 아닌 행은 그대로", rep["emphasis"][1]["selected_plan"], None)

# #342 지원 님 리뷰 2: 고른 두 대사가 메시지 구간(10~12초)이 아니라 24초에만 있으면 그 쉼을 붙이지 않음
far = report(0.6)
far["words"] = [{"start": 10.0, "end": 12.0, "word": "안내 기준을 말씀드리겠습니다."}] + \
    [dict(w, start=w["start"] + 14.0, end=w["end"] + 14.0) for w in report(0.6)["words"]]
far["emphasis"][0].update(t0=10.0, t1=12.0)
obs = plans.attach(far, {"coaching_plans": snap})["emphasis"][0]["plan_observation"]
check("리뷰2 다른 구간의 쉼 → UNAVAILABLE", (obs["status"], obs["value"]), ("UNAVAILABLE", None))

# #358 지원 님 리뷰 (후보 생성 → 리포트 관측 끝까지)
HB_MSG = "모든 처리는 한빛시 전산실 안에서 합니다."
HB_SRC = "모든 처리는 한빛시 전산실 내부 서버에서 하며 외부로 개인정보를 보내지 않는다"


def e2e(message, script, source, words, t0, t1):
    cand = plans.coaching_plan.pause_candidates(message, script, source)
    if not cand:
        return None, None
    rep = {"words": words, "transcript": [], "findings": [],
           "emphasis": [{"message_id": "M2", "t0": t0, "t1": t1, "selected_plan": None, "plan_observation": None}]}
    obs = plans.attach(rep, {"coaching_plans": [{"message_id": "M2", **cand[0]}]})["emphasis"][0]["plan_observation"]
    return cand[0]["anchor_text"], (obs["status"], obs["value"])


# 리뷰 1: 무대 지시가 단독 줄 — 인용이 "[손 들기]"에서 끝나지 않고 두 실제 대사 경계에서 잼
anchor, got = e2e(HB_MSG, HB_MSG + "\n[손 들기]\n다음은 보안입니다.", HB_SRC,
                  [{"start": 10.0, "end": 12.0, "word": "모든 처리는 한빛시 전산실 안에서 합니다."},
                   {"start": 12.7, "end": 14.0, "word": "다음은 보안입니다."}], 10.0, 12.0)
check("#358 리뷰1 무대 지시 단독 줄 → 인용은 두 대사·0.7초 OBSERVED",
      (anchor.endswith("다음은 보안입니다."), got), (True, ("OBSERVED", 0.7)))
# 리뷰 2: 메시지가 마지막 대사 — (앞 대사, 메시지)로 묶여도 메시지 구간(10~12초)에서 관측
last_words = [{"start": 7.0, "end": 9.3, "word": "다음은 보안입니다."},
              {"start": 10.0, "end": 12.0, "word": "모든 처리는 한빛시 전산실 안에서 합니다."}]
anchor, got = e2e(HB_MSG, "다음은 보안입니다.\n\n" + HB_MSG, HB_SRC, last_words, 10.0, 12.0)
check("#358 리뷰2 메시지가 마지막 대사 → 0.7초 OBSERVED", got, ("OBSERVED", 0.7))
# 리뷰 2 보호: 같은 두 대사가 메시지 구간(10~12초)이 아닌 30초 뒤에만 있으면 붙이지 않음
_, got = e2e(HB_MSG, "다음은 보안입니다.\n\n" + HB_MSG, HB_SRC,
             [{"start": 10.0, "end": 12.0, "word": "안내 기준을 말씀드리겠습니다."}] +
             [dict(w, start=w["start"] + 30, end=w["end"] + 30) for w in last_words], 10.0, 12.0)
check("#358 리뷰2 보호: 다른 구간의 같은 두 대사 → UNAVAILABLE", got, ("UNAVAILABLE", None))
# 리뷰 3: 숫자 사이 슬래시(1/2)는 수치 — "12"로 말하면 정렬하지 않음, "1/2"로 말하면 관측
HALF = "시범 대상은 전체의 1/2입니다. 다음은 일정입니다."
HALF_SRC = "시범 대상은 전체의 1/2이다"
for said, want in (("전체의 12입니다.", ("UNAVAILABLE", None)), ("전체의 1/2입니다.", ("OBSERVED", 0.7))):
    _, got = e2e("시범 대상은 전체의 1/2입니다.", HALF, HALF_SRC,
                 [{"start": 10.0, "end": 11.0, "word": "시범 대상은"}, {"start": 11.0, "end": 12.0, "word": said},
                  {"start": 12.7, "end": 14.0, "word": "다음은 일정입니다."}], 10.0, 12.0)
    check(f"#358 리뷰3 대본 1/2 · 발화 '{said}'", got, want)

# #358 재리뷰 1: 무대 지시 안 낱말("한빛시·전산실")만으로는 메시지 문장이 아님 → 후보 0
check("#358 재리뷰1 무대 지시 안 낱말만 겹침 → 후보 없음",
      plans.coaching_plan.pause_candidates(HB_MSG, "[한빛시 전산실 화면 가리키기] 다음 장을 보세요. 이제 일정을 안내합니다.", HB_SRC), [])
# #358 재리뷰 2: 띄어 쓴 분수 "1 / 2"도 "1/2"와 같은 값, "12"와는 다른 값
HALF_SP = "시범 대상은 전체의 1 / 2입니다. 다음은 일정입니다."
for said, want in (("전체의 12입니다.", ("UNAVAILABLE", None)), ("전체의 1/2입니다.", ("OBSERVED", 0.7)),
                   ("전체의 1 / 2입니다.", ("OBSERVED", 0.7))):
    _, got = e2e("시범 대상은 전체의 1 / 2입니다.", HALF_SP, "시범 대상은 전체의 1 / 2이다",
                 [{"start": 10.0, "end": 11.0, "word": "시범 대상은"}, {"start": 11.0, "end": 12.0, "word": said},
                  {"start": 12.7, "end": 14.0, "word": "다음은 일정입니다."}], 10.0, 12.0)
    check(f"#358 재리뷰2 대본 '1 / 2' · 발화 '{said}'", got, want)
check("#358 재리뷰2 끊어 읽기 표시는 그대로 지움", plans.coaching_plan.normalized("반복 문의를 / 밤낮없이 //"), "반복문의를밤낮없이")

# 12/4 W9 배포 시험(사용자 결정 A): 받아쓰기 오류("한비씨·안에")가 있어도 후보 → 리포트 관측까지 0.6초 OBSERVED (고치기 전 UNAVAILABLE)
W9_SCRIPT = ("그래서 모든 처리는 한빛시 전산실 안의 서버에서 하고, / 외부 AI 서비스로는 개인정보를 한 글자도 보내지 않습니다.\n\n"
             "상담 기록은 개인정보를 가린 뒤에만 학습과 개선에 씁니다.")
w9_words = [{"start": 113.97, "end": 115.2, "word": "그래서 모든 처리는 한비씨"}, {"start": 115.2, "end": 116.9, "word": "전산실 안에 서버에서 하고,"},
            {"start": 117.0, "end": 118.6, "word": "외부 AI 서비스로는 개인정보를"}, {"start": 118.6, "end": 120.1, "word": "한 글자도 보내지 않습니다."},
            {"start": 120.7, "end": 122.4, "word": "상담 기록은 개인정보를 가린 뒤에만"}, {"start": 122.4, "end": 123.9, "word": "학습과 개선에 씁니다."}]
_, got = e2e(HB_MSG, W9_SCRIPT, HB_SRC, w9_words, 113.97, 123.95)
check("W9 받아쓰기 오류(한비씨·안에) → 0.6초 OBSERVED", got, ("OBSERVED", 0.6))
_, got = e2e(HB_MSG, W9_SCRIPT, HB_SRC, w9_words + [dict(w, start=w["start"] + 10, end=w["end"] + 10) for w in w9_words], 113.97, 123.95)
check("W9 같은 두 대사를 10초 뒤(찾는 범위 안) 또 말함 → UNAVAILABLE", got, ("UNAVAILABLE", None))

# ③ 미선택·옛 회차
rep = plans.attach(report(0.6), {})
check("③ 미선택 → outcomes []", rep["coaching_outcomes"], [])
check("③ 미선택 → selected_plan null 그대로", rep["emphasis"][0]["selected_plan"], None)
check("③ 옛 회차 timeline(None)", plans.attach(report(0.6), None)["coaching_outcomes"], [])

# ④ 미정렬
rep = plans.attach(report(0.6), {"coaching_plans": [{"message_id": "M3", **PLAN}]})
o = rep["coaching_outcomes"][0]
check("④ 미정렬 → 시각 null·UNAVAILABLE·사유", (o["t0"], o["t1"], o["plan_observation"]["status"], bool(o["plan_observation"]["reason"])),
      (None, None, "UNAVAILABLE", True))
check("④ emphasis 행을 꾸며 넣지 않음", len(rep["emphasis"]), 2)

# ⑤ 모양·종류·중복·VOLUME
rep = plans.attach(report(0.6), {"coaching_plans": [{"message_id": "M1", "kind": "DANCE"}, "x", {"kind": "PAUSE"},
                                                    {"message_id": "M1", "kind": "VOLUME", "instruction": "크게",
                                                     "anchor_text": "정답률 기준은 95% 이상입니다."},
                                                    {"message_id": "M1", **PLAN}]})
check("⑤ 모르는 종류·모양 틀림 무시, 같은 메시지는 처음 것", [o["selected_plan"]["kind"] for o in rep["coaching_outcomes"]], ["VOLUME"])
check("⑤ VOLUME은 W-J1 cues.loud로 OBSERVED", rep["emphasis"][0]["plan_observation"]["status"], "OBSERVED")

# 정상 API가 허용한 후보를 그대로 회차에 넣는다. 숫자 문장 하나만 있으면 쉼 자리는 없다.
volume_line = "시범 운영 정답률 기준은 95% 이상입니다."
project = {"messages": [{"id": "M1", "text": "시범 운영 정답률 95% 이상"}], "proposal_text": "시범 운영 정답률 95% 이상."}
for script, kinds in [(volume_line, ["VOLUME"]), (volume_line + " 미달 항목은 확대하지 않습니다.", ["PAUSE", "VOLUME"])]:
    options = plans.suggest(project, "M1", script)["candidates"]
    check("문장 수에 맞는 후보만", [x["kind"] for x in options], kinds)
volume = {"message_id": "M1", **options[-1]}
check("음량 후보는 문장 전체", volume["anchor_text"], volume_line)
def volume_recording():
    sample = report(.6)
    sample["words"][0]["word"] = "시범 운영 정답률 기준은"
    return sample


for value, cue, expected in [(3.5, True, "OBSERVED"), (0.0, False, "NOT_OBSERVED"),
                             (None, None, "UNAVAILABLE")]:
    recording = volume_recording()
    recording["emphasis"][0].update(loud_db_delta=value, cues={"loud": cue})
    actual = plans.attach(recording, {"coaching_plans": [volume]})["coaching_outcomes"][0]["plan_observation"]
    check("음량 관측과 측정값", (actual["status"], actual["value"]), (expected, value))
    check("측정 가능하면 dB, 보류면 사유", actual["unit"] if value is not None else bool(actual["reason"]),
          "dB" if value is not None else True)
    check("음량 선택은 기존 평가 보존", (recording["total"], recording["findings"]), (3.2, [{"code": "FAST"}]))

recording = volume_recording()
recording["emphasis"].insert(0, dict(recording["emphasis"][0], t0=2., t1=4.))
recording["transcript"].insert(0, {"start": 2., "end": 4., "text": "앞 문장입니다."})
out = plans.attach(recording, {"coaching_plans": [volume]})
check("같은 메시지의 다른 문장에 붙이지 않음",
      (out["emphasis"][0]["selected_plan"], out["coaching_outcomes"][0]["t0"]), (None, 10.))
for first, second in [(volume_line, volume_line), ("다른 문장", "정답률 기준은 90%입니다.")]:
    recording = copy.deepcopy(recording)
    recording["words"] = [dict(start=t, end=t+2, word=text) for t, text in ((2., first), (10., second))]
    for row in recording["emphasis"]:
        row.update(selected_plan=None, plan_observation=None)
    result = plans.attach(recording, {"coaching_plans": [volume]})["coaching_outcomes"][0]
    check("대상 문장을 특정하지 못하면 위치까지 보류", (result["plan_observation"]["status"], result["t0"]),
          ("UNAVAILABLE", None))

# 조각 텍스트 대신 단어 시각으로 위치를 찾는다. 다른 수·부호·여러 관측은 보류한다.
for phrase, status in [("95퍼센트", "OBSERVED"), ("구십오 퍼센트", "OBSERVED"),
                       ("9.5%", "UNAVAILABLE"), ("-95%", "UNAVAILABLE"), ("95명", "UNAVAILABLE")]:
    sample = volume_recording()
    parts = ("시범 운영 정답율 기준은 " + phrase + " 이상입니다").split()
    sample["words"] = [dict(word=w, start=10+i*.2, end=10+(i+1)*.2) for i,w in enumerate(parts)]
    sample["transcript"] = [{"start": 9., "end": 16., "text": "앞뒤 문장과 합쳐진 전사 조각"}]
    result = plans.attach(sample, {"coaching_plans":[volume]})["coaching_outcomes"][0]
    check("단어 정렬 " + phrase, result["plan_observation"]["status"], status)

sample = volume_recording()
sample["emphasis"].append(dict(sample["emphasis"][0], t0=11.5))
out = plans.attach(sample, {"coaching_plans":[volume]})["coaching_outcomes"][0]
check("두 행에 걸친 음량 보류", (out["t0"], out["plan_observation"]["value"]), (None, None))

for line in ("[시범 운영] 기준은 95%입니다.", "시범 운영 정답률은 9.5%입니다.",
             "시범 운영 정답률은 95%이고 20곳에 적용합니다.", "시범 운영 목표는 -95%입니다."):
    check("단어·수치 근거 부족 " + line, plans.suggest(project, "M1", line)["candidates"], [])

# ⑥ 점수·findings 그대로
before = report(0.6)
after = plans.attach(copy.deepcopy(before), {"coaching_plans": snap})
check("⑥ 점수·findings 영향 없음", (after["total"], after["findings"]), (before["total"], before["findings"]))

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
