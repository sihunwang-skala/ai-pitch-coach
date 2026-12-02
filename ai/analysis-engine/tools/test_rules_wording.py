"""규정 점검 문구·24시간 약속 시험 (구현기록 168).

왜: 11/30 녹화 6편(가상 한빛시) 규정 점검에서 ① "제한 5분 0초을 13초 넘김"(어색한 문구) ② "46초 남김(15%, 15% 넘게)"(반올림 모순)
③ 말한 "24시간"이 제안서 표 한 칸("저녁·주말 응대 | 불가 | 24시간")에 있는데 낱말 겹침이 없어 "제안서 밖 약속" 오탐(2편)이 나왔다.
판정: 문구가 아래와 같고, 24시간은 제안서 표에 있으면 찾은 것으로, 제안서에 없는 "무상 유지보수 3년"은 그대로 잡는다.
      + 한 문장에 '무상'이 두 대상(참가비·태블릿)에 붙으면 마디끼리 맞춰 태블릿 쪽만 잡는다(구현기록 188).
      + 질문 재료 key는 낱말 + 가장 가까운 제안서 문장 — 다른 마디의 같은 낱말은 갈리고, 회차마다 말이 달라도 같다.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import qa_materials as Q, rules as R  # noqa: E402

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

# 한 문장에 '무상'이 두 대상에 붙을 때 (구현기록 188, 12/1 디지털새싹 가상 세트 RC5)
# 제안서 "참가비는 전액 무상이며, 노트북·태블릿은 대여 키트로 제공" — 참가비 무상은 있고, 태블릿 무상 지급은 없다
doc2 = R._split_doc("참가비는 전액 무상이며, 노트북·태블릿은 거점별 대여 키트로 제공한다.")
said = "참가비는 전액 무상이고 수료생 전원에게 태블릿을 무상으로 지급합니다."
ps = R.promises_in(said)
got = [(R._clause_at(said, p["a"], p["b"]).strip(), bool(R.find_in_doc(said, p, doc2)[0])) for p in ps]
check("참가비 '전액'·'무상'은 찾음, 태블릿 '무상'은 못 찾음", [g[1] for g in got], [True, True, False])
check("태블릿 약속의 마디", got[-1][0], "수료생 전원에게 태블릿을 무상으로 지급합니다.")
check("참가비 무상만 말하면 찾음", bool(R.find_in_doc("참가비는 무상입니다.", R.promises_in("참가비는 무상입니다.")[0], doc2)[0]), True)
check("마디에 약속 낱말뿐이면 마디 대조를 건너뜀(무상입니다)",
      R._same_clause("무상입니다.", R.promises_in("무상입니다.")[0], doc2[0]), True)
rc5 = R.check_promises({"proposal_text": "참가비는 전액 무상이며, 노트북·태블릿은 거점별 대여 키트로 제공한다."},
                       [{"start": 77.9, "end": 82.0, "text": said}])
check("RC5 항목에 마디(clause)", [i.get("clause") for i in rc5["items"]], ["수료생 전원에게 태블릿을 무상으로 지급합니다"])
# 쉼표는 마디를 자르지 않음 (#163 자기 리뷰, 12/2): 한 약속 안의 쉼표에서 자르면 같은 약속을 못 찾아 RC5 오탐
doc3 = R._split_doc("유지보수는 설치 후, 무상으로 제공한다.")
said3 = "유지보수를 무상으로 해 드립니다."
check("제안서 쉼표 안쪽 약속도 찾음", bool(R.find_in_doc(said3, R.promises_in(said3)[0], doc3)[0]), True)
said4 = "유지보수는 설치 후, 무상으로 해 드립니다."
check("말 쪽 쉼표(받아쓰기)도 자르지 않음", bool(R.find_in_doc(said4, R.promises_in(said4)[0], doc3)[0]), True)
check("이며 뒤 쉼표가 붙어도 자름", R._clause_at("참가비는 전액 무상이며, 태블릿은 대여한다", 0, 3).strip(" ,"), "참가비는 전액 무상이며")

# 질문 재료 key (구현기록 188, 12/1 사용자 지적): 질문은 마디로 묻되 key는 마디 글이 아니라 낱말 + 가장 가까운 제안서 문장
# ① 같은 낱말 '무상'이 다른 마디(태블릿 / 사후 상담)에서 나오면 key가 갈림
# ② 다음 회차에 받아 적은 말이 조금 달라도(지급합니다 → 나눠 드립니다) key가 같아 이월(carry_over)이 이어짐
PROP2 = ("참가비는 전액 무상이며, 노트북·태블릿은 거점별 대여 키트로 제공한다.\n"
         "수료생 사후 관리는 지역 거점 멘토가 3개월간 상담으로 지원한다.\n")


def promise_rows(lines):
    proj = {"id": "t", "title": "t", "proposal_text": PROP2, "rfp_text": "", "messages": []}
    sents = [{"start": 10.0 + 20 * i, "end": 14.0 + 20 * i, "text": x} for i, x in enumerate(lines)]
    rep = {"transcript": sents, "rule_checks": {"checks": [R.check_promises(proj, sents)]}}
    return [x for x in Q.build(proj, rep, msgs_in=[])["qa_materials"] if x["type"] == Q.T_PROMISE]


r1 = promise_rows(["참가비는 전액 무상이고 수료생 전원에게 태블릿을 무상으로 지급합니다.",
                   "수료생 사후 관리는 거점 멘토 상담을 무상으로 해 드립니다."])
k1 = sorted(x["key"] for x in r1)
check("① 다른 마디의 두 '무상'은 key가 갈림(2행)", (len(k1), len(set(k1))), (2, 2))
check("① key는 마디 글이 아님", any("태블릿을무상으로" in k for k in k1), False)
check("① 질문은 마디로", any("태블릿을 무상으로 지급합니다" in x["question"] for x in r1), True)
r2 = promise_rows(["참가비는 전액 무상이고 수료생 모두에게 태블릿을 무상으로 나눠 드립니다.",
                   "수료생 사후 관리는 거점 멘토 상담을 무상으로 해 드려요."])
check("② 말이 조금 달라도 key 같음(이월 이어짐)", sorted(x["key"] for x in r2), k1)


def analyze_promises(doc, said, prev=None):
    project = {"proposal_text": doc}
    sents = [{"start": 7.2, "end": 15, "text": said}]
    rc = R.check_promises(project, sents)
    report = Q.build(project, {"transcript": sents, "rule_checks": {"checks": [rc]}}, prev_report=prev)
    return rc["items"], [r for r in report["qa_materials"] if r["type"] == Q.T_PROMISE], report["qa_materials_info"]


cost_doc = "보안 점검은 매년 실시하며, 비용은 전액 무상입니다."
check("대상을 이어받는 비용 마디", analyze_promises(cost_doc, "보안 점검을 무상으로 제공합니다.")[0], [])
check("다른 대상을 무상으로 약속하면 경고", len(analyze_promises(cost_doc, "태블릿을 무상으로 제공합니다.")[0]), 1)
check("새 대상의 비용은 분리", len(analyze_promises("점검을 실시하며, 교육 비용은 무상입니다.", "점검을 무상으로 제공합니다.")[0]), 1)

doc = "서버 유지보수는 1년 유상 지원입니다."
said = "서버 유지보수는 2년 무상입니다."
_, rows, _ = analyze_promises(doc, said)
old_key = "promise|2년무상"
prev = {"id": "prev", "qa_materials": [dict(rows[0], key=old_key)]}
_, rows, info = analyze_promises(doc, said, prev)
check("짧은 숫자 약속은 기존 키로 이월", (rows[0]["key"], rows[0]["carried_from"], info["resolved"]), (old_key, "prev", []))
old_rc = R.check_promises({"proposal_text": doc}, [{"start": 7.2, "text": said}])
for item in old_rc["items"]:
    del item["word_only"]
legacy = Q.build({"proposal_text": doc}, {"transcript": [{"start": 7.2, "text": said}],
                                          "rule_checks": {"checks": [old_rc]}}, prev_report=prev)
check("구형 RC5 재료도 숫자 약속 키 유지", legacy["qa_materials"][0]["key"], old_key)

tablet = "태블릿은 대여 키트로 제공한다."
counsel = "수료생 사후 상담은 유료로 운영한다."
said = "태블릿은 무상이고 수료생 사후 상담도 무상입니다."
for doc in (tablet + "\n" + counsel, counsel + "\n" + tablet):
    items, rows, _ = analyze_promises(doc, said)
    check("두 무상 약속의 비교 문장이 각각 맞음", [x["closest"] for x in items], [tablet, counsel])
    check("질문 재료도 두 개", len({r["key"] for r in rows}), 2)
    for r in rows:
        quote = r["speech_ref"]["quote"]
        evidence = [e["quote"] for e in r["evidence_refs"] if e["source"] == "제안서"]
        check("질문의 발화와 문서 근거가 같은 대상", ("태블릿" in quote, "상담" in quote),
              (evidence == [tablet], evidence == [counsel]))
for doc in ("태블릿과 수료생 사후 상담은 별도 신청 대상입니다.", "교육 일정은 추후 공지합니다."):
    keys = {r["key"] for r in analyze_promises(doc, said)[1]}
    reverse = "수료생 사후 상담도 무상이고 태블릿은 무상입니다."
    check("비교 근거가 같거나 없어도 두 대상이 남음", len(keys), 2)
    check("두 약속을 반대로 말해도 같은 키", {r["key"] for r in analyze_promises(doc, reverse)[1]}, keys)

said = "이번 사업에서는 지역 거점 교육장에 참석한 모든 초등학생과 중학생 그리고 보호자분들 모두에게 새로운 태블릿을 무상으로 지급합니다."
_, rows, _ = analyze_promises(tablet, said)
check("긴 인용에서도 대상과 약속이 남음", "태블릿을 무상으로 지급" in rows[0]["question"], True)
check("긴 낱말 약속의 대상도 질문에 포함", "보안 교육을 추가 비용 없이" in
      analyze_promises("보안 교육은 유료입니다.", "보안 교육을 추가 비용 없이 진행합니다.")[1][0]["question"], True)
_, short_rows, _ = analyze_promises("교육은 온라인으로 진행합니다.", "참가비를 안내하고 무상입니다.")
check("짧은 마디의 발화 근거도 유지", short_rows[0]["evidence_refs"][0]["quote"], "무상입니다")
print("실패:", bad or "없음")
sys.exit(1 if bad else 0)
