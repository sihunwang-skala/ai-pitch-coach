"""규정 점검(RC1~RC6)·질문 재료(qa_materials) 시험 — 구현기록 140~147. 실제 LLM·Whisper 없이 돈다.

무엇을 (E3 "규정 위반 심기"의 코드 판 — 정답은 설계로 정해져 라벨 논쟁이 없음):
  ① 위반 심은 판: RC별로 심은 위반을 모두 잡나(탐지) — PM 아닌 발표자, 시간 +60초·−24%, 슬라이드 표지·바닥글 회사명,
     경쟁사 실명 2회 + 비교·낮춤 1회, 제안서에 없는 약속 4건("무상 유지보수 3년"(제안서 1년)·"8명 투입"(4명)·"추가 비용 없이"·
     "3일 이내"), 공식 용어를 다른 이름으로
  ② 깨끗한 판: 같은 RC가 하나도 안 걸리나(오탐 0), 고스팅("저희는 …")·낮추지 않는 비교("기존 업체와 달리")는 표시 안 함,
     약칭 "한빛"이 발주처 "한빛시" 안에서 나오면 참고만(상태를 올리지 않음)
  ③ 질문 재료: 데모 "370통 vs 300통"이 1순위, 모든 행에 원문 확인된 근거 1개 이상, speech_ref가 시각 또는 "말하지 않음",
     근거 없는 메시지는 버림, 전략 추정 위험은 맨 뒤, A' 근처 이유 발화(QM3)면 가중 낮춤, 요건 경계·산술 탐지·깨끗한 판 오탐 0
  ④ I6 이월·해소, I7 카드 수 = RFP 숫자 조건 수, QA1 평가항목 순서·두 줄, QA5 예비 장표
  ⑤ 발표 건 입력칸 저장(server._apply_project), pipeline.analyze 통합(형식 = 지금 SCHEMA_VERSION, 점수 불변), rescore가 옛 리포트 칸을 채움
입력: 이 파일이 만든 가상 한빛시 문장·문서(회사 "큐랩"·경쟁사 "누리클라우드"·"콜마스터"는 지어낸 이름). 실제 자료 없음
판정: 아래 check 모두 통과
실행: .venv/bin/python tools/test_rules_qa.py (엔진 폴더에서)
"""
import copy
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import crosscheck as C, pipeline as P, qa_materials as Q, rules as R  # noqa: E402

fails = []


def check(name, got, want=True):
    ok = got == want
    print(("✓" if ok else "✗"), name, "" if ok else f"→ {got!r} (기대 {want!r})")
    if not ok:
        fails.append(name)


# ── 가상 자료 ────────────────────────────────────────────────
RFP = """한빛시 AI 민원 안내 서비스 구축 사업 제안요청서 (가상)
- 요구사항 1 (서비스 채널): 전화, 홈페이지, 카카오톡 3개 채널에서 같은 답변을 제공해야 한다. (배점 15점)
- 요구사항 3 (정확도): 시범 운영 기간의 답변 정답률은 95% 이상이어야 한다. (배점 20점)
- 요구사항 5 (운영 시간): 서비스는 24시간 365일 운영되어야 한다. (배점 10점)
- 요구사항 6 (대기 시간): 평일 오후 평균 대기 시간을 3분 이내로 줄여야 한다. (배점 10점)
- 요구사항 7 (관리 기능): 바뀐 근거 문서는 1일 이내에 답변에 반영되어야 한다. (배점 10점)
- 현황: 하루 평균 1,200통의 전화가 들어온다."""
RFP_CONDITIONS = 6  # 3개 · 95% 이상 · 24시간 · 365일 · 3분 이내 · 1일 이내 (현황 1,200통·배점은 조건 아님)

PROPOSAL_BAD = """- 하루 전화 상담 건수 | 1,200건 | 약 830건 (하루 370통 감소)
- 시범 운영 기간 답변 정답률 95% 이상을 지킨다
- 평일 오후 대기 시간을 4분 이내로 줄인다
- 서비스는 24시간 365일 운영한다
- 무상 유지보수 1년을 제공한다
- 개발자 4명을 투입한다
- 상담사 2명 × 주 2시간 × 4주 = 12시간 검토
- 반복 문의는 1,200통의 62%인 700통이다
- 담당 공무원 총 45명을 회당 20명씩 교육한다"""
# 깨끗한 판은 RFP 한도와 같은 값(여유 0)도 두지 않는다 — 여유 0은 그 자체가 요건 경계 질문 재료라서(설계 3절).
# 그래서 "1일 이내" 대신 "12시간 이내"(단위가 달라 엔진은 비교하지 않음 → 카드 margin "제안서에 없음")
PROPOSAL_CLEAN = """- 하루 전화 상담 건수 | 1,200건 | 약 830건 (하루 370통 감소)
- 시범 운영 기간 답변 정답률 97% 이상을 지킨다
- 평일 오후 대기 시간을 2분 이내로 줄인다
- 전화, 홈페이지, 카카오톡 3개 채널에서 같은 답변을 제공한다
- 서비스는 24시간 365일 운영한다
- 바뀐 근거 문서는 12시간 이내에 답변에 반영한다
- 무상 유지보수 1년을 제공한다
- 개발자 4명을 투입한다
- 상담사 2명 × 주 2시간 × 4주 = 16시간 검토
- 반복 문의는 1,200통의 62%인 744통이다
- 담당 공무원 총 40명을 회당 20명씩 2회 교육한다"""

SLIDES_BAD = ("[슬라이드 1]\n한빛시 AI 민원 안내 서비스 제안\n주식회사 큐랩\n\n[슬라이드 2]\n하루 370통 감소\n\n"
              "[슬라이드 3]\n모든 답에 조례·안내문 출처 표시\n\n[슬라이드 5]\n근거 표시 구조\n© QLab 2026")
SLIDES_CLEAN = ("[슬라이드 1]\n한빛시 AI 민원 안내 서비스 제안\n\n[슬라이드 2]\n하루 370통 감소\n\n"
                "[슬라이드 3]\n모든 답에 조례·안내문 출처 표시\n\n[슬라이드 5]\n근거 표시 구조")


def S(t, text):
    return {"start": float(t), "end": float(t) + 6, "text": text}


SPEECH_BAD = [
    S(0, "안녕하십니까 주식회사 큐랩의 이서연입니다."),
    S(10, "반복 문의 절반을 AI가 맡으면 하루 300통의 전화 상담이 감소합니다."),
    S(40, "누리클라우드는 외부 클라우드로 개인정보를 보냅니다."),
    S(50, "타사는 출처 표시 기능이 부족합니다."),
    S(60, "무상 유지보수 3년을 드리겠습니다."),
    S(70, "개발자 8명을 투입하겠습니다."),
    S(80, "추가 비용 없이 직원 교육까지 해 드립니다."),
    S(100, "바뀐 근거 문서는 3일 이내에 답변에 반영합니다."),
    S(108, "왜냐하면 법무 검토를 거쳐야 하기 때문입니다."),
    S(150, "카카오톡 등 2개 채널에서 같은 답변을 드립니다."),
    S(170, "민원봇이 바로 답합니다."),
    S(190, "콜마스터 솔루션은 카카오톡 연동 실적이 없습니다."),
]
SPEECH_CLEAN = [
    S(0, "안녕하십니까 한빛시 AI 민원 안내 서비스 제안 발표를 맡은 PM 김민준입니다."),
    S(10, "반복 문의 절반을 AI가 맡으면 하루 370통의 전화 상담이 감소합니다."),
    S(40, "저희는 모든 답에 조례 출처를 표시합니다."),
    S(50, "기존 업체와 달리 저희는 전산실 안에서 처리합니다."),
    S(60, "무상 유지보수 1년을 드립니다."),
    S(70, "개발자 4명을 투입합니다."),
    S(100, "바뀐 근거 문서는 12시간 이내에 답변에 반영합니다."),
    S(150, "전화, 홈페이지, 카카오톡 3개 채널에서 같은 답변을 드립니다."),
    S(170, "서비스는 24시간 365일 운영합니다."),
]

TERM = "한빛시 AI 민원 안내 서비스"
TERMS_BAD = {"terms": [{"term": TERM, "used": False, "status": "안 씀", "variants": [
    {"name": "민원봇", "quote": "민원봇이 바로 답합니다", "t": 170.0, "status": "다른 이름", "prob": 0.95}]}]}
TERMS_CLEAN = {"terms": [{"term": TERM, "used": True, "status": "썼음", "variants": []}]}

MSGS = [{"id": "M1", "text": "하루 370통 감소", "quote": "하루 370통 감소", "slide": 2},
        {"id": "M2", "text": "모든 답에 조례 출처를 표시한다"},
        {"id": "M3", "text": "블록체인으로 위변조를 막는다"},          # 어느 문서에도 없음 → 근거 없음으로 버려져야 함
        {"id": "M4", "text": "개인정보는 전산실 밖으로 보내지 않는다"}]
CHECKS_BAD = {"checks": [
    {"id": "M1", "text": "하루 370통 감소", "pass": False, "quote": "하루 300통의 전화 상담이 감소합니다", "t": 10.0,
     "rejected": "메시지의 숫자(370통)를 말하지 않음 — 일부만 전달"},
    {"id": "M2", "text": "모든 답에 조례 출처를 표시한다", "pass": False, "quote": "", "t": None, "rejected": ""},
    {"id": "M3", "text": "블록체인으로 위변조를 막는다", "pass": False, "quote": "", "t": None, "rejected": ""},
    {"id": "M4", "text": "개인정보는 전산실 밖으로 보내지 않는다", "pass": True, "quote": "외부로 개인정보를 보냅니다", "t": 40.0}]}
CHECKS_CLEAN = {"checks": [{**c, "pass": True, "rejected": "", "t": c["t"] or 40.0, "quote": c["quote"] or "모든 답에"}
                           for c in CHECKS_BAD["checks"]]}

SLIDE_INFO = [{"n": 1, "title": "표지", "start": 0.0, "end": 30.0}, {"n": 2, "title": "효과", "start": 30.0, "end": 90.0},
              {"n": 5, "title": "근거 표시 구조", "start": 90.0, "end": 200.0}]


def project(bad):
    return {"id": "p1", "title": "한빛시 (가상)", "bid_type": "조달청", "domain": "공공", "time_limit_min": 3.5,
            "rfp_text": RFP, "proposal_text": PROPOSAL_BAD if bad else PROPOSAL_CLEAN,
            "slides_text": SLIDES_BAD if bad else SLIDES_CLEAN, "script_text": "", "messages": MSGS,
            "presenter_name": "이서연" if bad else "김민준", "presenter_role": "기술 총괄" if bad else "PM",
            "pm_name": "김민준", "qa_time_limit_min": 5,
            "company_names": ["큐랩", "QLab", "한빛"], "competitor_names": ["누리클라우드", "콜마스터"]}


def report_of(bad, speech=None, checks=None):
    pr = project(bad)
    sents = speech or (SPEECH_BAD if bad else SPEECH_CLEAN)
    cross = C.check_numbers(sents, pr["proposal_text"], pr["rfp_text"])
    terms = TERMS_BAD if bad else TERMS_CLEAN
    rep = {"transcript": sents, "crosscheck": cross, "messages": checks or (CHECKS_BAD if bad else CHECKS_CLEAN),
           "terms": terms, "slides": SLIDE_INFO, "duration": 200.0}
    rep["rule_checks"] = R.check_all(pr, sents, 200.0, terms=terms)
    return pr, rep


def by_id(rc):
    return {c["id"]: c for c in rc["checks"]}


# ── ① 위반 심은 판: RC별 탐지 ───────────────────────────────
def t1_violations():
    pr, rep = report_of(True)
    rc = by_id(rep["rule_checks"])
    check("rule_checks는 점수 밖(in_score False)", rep["rule_checks"]["in_score"], False)
    check("RC1 발표자 ≠ PM → 확인해 보세요", rc["RC1"]["status"], R.ST_FLAG)
    check("RC1 문구에 'PM이 직접 발표해야 할 수 있습니다'", "PM이 직접 발표해야 할 수 있습니다" in rc["RC1"]["message"])
    check("RC1 문구에 '감점' 없음", "감점" not in rc["RC1"]["message"])
    # RC2: 제한 3.5분(210초) → 270초(+60) / 160초(−24%) / 200초(−4.8%)
    over = R.check_time(pr, 270)
    check("RC2 +60초 → 확인해 보세요", (over["status"], over["over_sec"]), (R.ST_FLAG, 60.0))
    left = R.check_time(pr, 160)
    check("RC2 24% 남김(15% 넘게) → 확인해 보세요", (left["status"], left["left_sec"]), (R.ST_FLAG, 50.0))
    check("RC2 4.8% 남김 → 걸린 곳 없음", R.check_time(pr, 200)["status"], R.ST_CLEAR)
    check("RC2 질의응답 시간 입력값 300초", over["qa_limit_sec"], 300.0)
    # RC3: 슬라이드 1 "주식회사 큐랩", 슬라이드 5 "© QLab", 발화 "큐랩의"
    it = [i for i in rc["RC3"]["items"] if i["flag"]]
    check("RC3 → 확인해 보세요", rc["RC3"]["status"], R.ST_FLAG)
    check("RC3 슬라이드 쪽 번호 1·5", sorted(i["slide"] for i in it if i["where"] == "slide"), [1, 5])
    check("RC3 발화 0초 '큐랩'", [(i["t"], i["name"]) for i in it if i["where"] == "speech"], [(0.0, "큐랩")])
    check("RC3 '이미지는 점검 안 함' 명시", "이미지" in rc["RC3"]["limits"])
    check("RC3 약칭 '한빛' ↔ '한빛시'는 참고(flag False)만",
          all(not i["flag"] for i in rc["RC3"]["items"] if i["name"] == "한빛") and any(i["name"] == "한빛" for i in rc["RC3"]["items"]))
    # RC4: 실명 2(40·190초) + 비교·낮춤 1(50초)
    whys = sorted((i["t"], i["why"]) for i in rc["RC4"]["items"])
    check("RC4 → 확인해 보세요 3곳", (rc["RC4"]["status"], len(whys)), (R.ST_FLAG, 3))
    check("RC4 실명 40초 누리클라우드·190초 콜마스터, 50초 '타사'+'부족'",
          [w[0] for w in whys] == [40.0, 50.0, 190.0] and "타사" in whys[1][1] and "부족" in whys[1][1])
    # RC5: 제안서 밖 약속 4건
    frags = sorted((i["t"], i["frag"]) for i in rc["RC5"]["items"])
    check("RC5 → 확인해 보세요", rc["RC5"]["status"], R.ST_FLAG)
    check("RC5 4건: 3년 무상·8명 투입·추가 비용 없이·3일 이내",
          [t for t, _ in frags], [60.0, 70.0, 80.0, 100.0])
    two = next(i for i in rc["RC5"]["items"] if i["t"] == 60.0)
    check("RC5 '무상 유지보수 3년' 가장 가까운 제안서 문장 = 1년 문장", "1년" in (two["closest"] or ""))
    check("RC5 제안서 글자 수 표시", rc["RC5"]["proposal_chars"], len(PROPOSAL_BAD))
    # RC6: 다른 이름 '민원봇'
    check("RC6 → 확인해 보세요, 민원봇 170초", (rc["RC6"]["status"], [(i.get("t"), i.get("name")) for i in rc["RC6"]["items"]]),
          (R.ST_FLAG, [(170.0, "민원봇")]))
    check("flagged = 5 (RC2는 200초/210초라 안 걸림 — RC2 위반은 위에서 길이만 바꿔 봄)", rep["rule_checks"]["flagged"], 5)


# ── ② 깨끗한 판: 오탐 0 ─────────────────────────────────────
def t2_clean():
    pr, rep = report_of(False)
    rc = by_id(rep["rule_checks"])
    for cid in ("RC1", "RC3", "RC4", "RC5", "RC6"):
        check(f"깨끗한 판 {cid} 걸린 곳 없음", rc[cid]["status"], R.ST_CLEAR)
    check("깨끗한 판 RC2(200초 / 210초) 걸린 곳 없음", rc["RC2"]["status"], R.ST_CLEAR)
    check("깨끗한 판 flagged 0", rep["rule_checks"]["flagged"], 0)
    check("고스팅·'기존 업체와 달리'(낮춤 없음)는 표시 안 함", rc["RC4"]["items"], [])
    check("발주처 '한빛시' 안의 약칭 '한빛'은 참고로 보이되 상태는 그대로",
          len([i for i in rc["RC3"]["items"] if not i["flag"]]) >= 2 and not any(i["flag"] for i in rc["RC3"]["items"]))
    # 입력이 비면 "확인 안 함" (못 본 것을 "문제 없음"으로 보이지 않게)
    empty = R.check_all({"id": "x"}, SPEECH_CLEAN, 200.0, terms=None)
    check("입력 없으면 RC1·RC2·RC3·RC5·RC6 확인 안 함",
          [c["status"] for c in empty["checks"]],
          [R.ST_SKIP, R.ST_SKIP, R.ST_SKIP, R.ST_CLEAR, R.ST_SKIP, R.ST_SKIP])
    check("발표 건 없으면 rule_checks None", R.check_all(None, SPEECH_CLEAN, 200.0), None)
    # RC1 경계: 이름에 직함 붙음, 이름 한쪽 비고 역할 PM
    check("RC1 '김민준 PM' = '김민준'", R.check_pm({"presenter_name": "김민준 PM", "pm_name": "김민준"})["status"], R.ST_CLEAR)
    check("RC1 PM 이름 비고 역할 PM → 걸린 곳 없음", R.check_pm({"presenter_name": "김민준", "presenter_role": "사업책임자"})["status"],
          R.ST_CLEAR)
    check("RC1 PM 이름만 비고 역할 없음 → 확인해 보세요", R.check_pm({"presenter_name": "김민준"})["status"], R.ST_FLAG)
    check("이름 목록 칸: 글 → 목록", R.names_list("큐랩, QLab\n큐랩/한빛"), ["큐랩", "QLab", "한빛"])


# ── ③ 질문 재료 ──────────────────────────────────────────────
def t3_materials():
    pr, rep = report_of(True)
    out = Q.build(pr, rep)
    rows, info = out["qa_materials"], out["qa_materials_info"]
    types = [r["type"] for r in rows]
    print("   재료", len(rows), "개:", info["by_type"])
    for r in rows[:6]:
        print(f"     {r['rank']:2d} {r['type']:10s} {r['priority']['score']:5.2f}  {r['question'][:70]}")
    first = rows[0]
    check("1순위 = 숫자 차이 '370통' vs '300통'(데모)", (first["type"], first["detail"]["doc_frag"], first["detail"]["said"]),
          (Q.T_NUM, "370통", "300통"))
    check("1순위 질문 씨앗", first["question"], "제안서에는 '370통'인데 발표에서는 '300통'이라고 하셨습니다. 어느 쪽이 맞습니까?")
    check("모든 행에 원문 확인된 근거 1개 이상", all(len(r["evidence_refs"]) >= 1 for r in rows))
    texts = Q._texts(pr, rep["transcript"])
    ok = True
    for r in rows:
        for e in r["evidence_refs"]:
            if e["source"] == "발화":
                ok &= any(e["quote"] in s["text"] for s in rep["transcript"])
            else:
                ok &= C.llm.in_text(e["quote"], texts[e["source"]], 6)
    check("근거 인용이 모두 그 출처 원문에 그대로 있음", ok)
    check("speech_ref 100%: 시각 또는 '말하지 않음'",
          all((r["speech_ref"]["said"] and r["said_at"] is not None) or
              (not r["speech_ref"]["said"] and r["speech_ref"]["text"] == "말하지 않음" and r["said_at"] is None) for r in rows))
    check("근거 없는 메시지(M3 블록체인)는 버림", any("블록체인" in r["question"] for r in rows), False)
    check("버린 수 info.dropped_no_evidence ≥ 1", info["dropped_no_evidence"] >= 1)
    # M1 "하루 370통 감소"를 300통으로 말함 → 빠뜨린 메시지 행은 같은 숫자(370통)의 숫자 차이 행에 합쳐진다(구현기록 171)
    check("M1 빠뜨린 메시지는 따로 안 나옴", any(r["type"] == Q.T_MISSED and r["detail"].get("message_id") == "M1" for r in rows), False)
    m1 = next(r for r in rows if r["type"] == Q.T_NUM and "370" in r["detail"].get("doc_frag", ""))
    check("M1은 숫자 차이 행(10초)에 합쳐짐 + 슬라이드 2 근거", (Q.T_MISSED in (m1.get("also_types") or []), m1["said_at"],
                                                     any(e.get("slide") == 2 for e in m1["evidence_refs"])), (True, 10.0, True))
    m2 = next(r for r in rows if r["type"] == Q.T_MISSED and r["detail"]["message_id"] == "M2")
    check("M2 말하지 않음 + 낱말 겹침 근거(슬라이드 3)", (m2["speech_ref"]["said"], m2["evidence_refs"][0]["how"].startswith("낱말 겹침"),
                                                 m2["evidence_refs"][0].get("slide")), (False, True, 3))
    # 약속 4건 모두 재료로, 가중 3
    pro = [r for r in rows if r["type"] == Q.T_PROMISE]
    # 같은 곳 합치기: "무상 유지보수 3년"·"8명 투입"은 숫자 차이(제안서 1년·4명)와 약속이 같은 문장·같은 숫자 → 숫자 차이 한 행에
    #   약속을 also_types로, "3일 이내"는 A'(RFP 1일)와 약속(제안서에 없음)이 같은 곳 → 가중 큰 약속 한 행에 A'를 합침
    pro = [r for r in rows if r["type"] == Q.T_PROMISE]
    check("약속 단독 재료 2개(추가 비용 없이·3일 이내), 가중 3", (sorted(r["detail"]["frag"] for r in pro),
                                                    {r["priority"]["weight"] for r in pro}), (["3일 이내", "추가 비용 없이"], {3}))
    nums = {r["detail"]["said"]: r for r in rows if r["type"] == Q.T_NUM}
    check("숫자 차이 3년·8명에 약속이 합쳐짐(also_types·merged_keys)",
          [(nums[k].get("also_types"), len(nums[k].get("merged_keys", []))) for k in ("3년", "8명")],
          [([Q.T_PROMISE], 1), ([Q.T_PROMISE], 1)])
    p3 = next(r for r in pro if r["detail"]["frag"] == "3일 이내")
    check("'3일 이내' 약속 행에 A' 합침 + A'의 RFP 근거·이유 발화(108초 '왜냐하면')",
          (p3.get("also_types"), any(e["source"] == "RFP" for e in p3["evidence_refs"]), p3["reason"]["said"], p3["reason"]["t"]),
          ([Q.T_ALT], True, True, 108.0))
    check("같은 문장 다른 숫자는 합치지 않음(무상 3년 행에 다른 숫자 행 없음)", len(nums), 3)
    # A' (QM3 이유 발화)를 합치기 전 행으로 확인: 3일 이내(108초 '왜냐하면') → 이유 말함·가중 1 / 2개 채널 → 이유 없음·가중 2
    # (3년·3일로 둔 이유: 2년·2일이면 숫자 대조의 소리 비교 '이' ↔ '일'(구현기록 130)에 걸려 "확인해 보세요"로 보류되어 재료에서 빠진다)
    raw = Q._from_numbers(rep["crosscheck"], rep["transcript"], Q._texts(pr, rep["transcript"]), Q.requirements(pr))
    alt = {r["detail"]["said"]: r for r in raw if r["type"] == Q.T_ALT}
    check("A' '3일 이내' 근처 30초에 '왜냐하면' → 이유 말함·supported·가중 1",
          (alt["3일"]["reason"]["said"], alt["3일"]["reason"]["t"], alt["3일"]["answer_status"], alt["3일"]["_weight"]),
          (True, 108.0, "supported", 1))
    alt2 = next(r for r in rows if r["type"] == Q.T_ALT and r.get("detail", {}).get("said") == "2개")
    check("A' '2개 채널' 이유 없음 → needs_reasoning·가중 2·배점 15점 요구사항 1",
          (alt2["reason"]["said"], alt2["answer_status"], alt2["priority"]["weight"],
           alt2["requirement_refs"][0]["n"], alt2["priority"]["points"]), (False, "needs_reasoning", 2, 1, 15.0))
    check("이유 창 밖(30초 넘게 떨어진 '실적')은 이유로 안 침", Q.reason_near(150.0, rep["transcript"])["said"], False)
    # 요건 경계·산술 (QM3)
    bound = [r for r in rows if r["type"] == Q.T_BOUND]
    check("요건 경계: 제안 95% = RFP 95% 이상(여유 0) 1건, 요구사항 3(20점)",
          [(r["requirement_refs"][0]["n"], r["priority"]["points"]) for r in bound], [(3, 20.0)])
    altdoc = [r for r in rows if r["type"] == Q.T_ALT and r["key"].startswith("altdoc")]
    check("제안서 4분 이내 vs RFP 3분 이내 → 미달(A', 문서)", len(altdoc) == 1 and "4분" in altdoc[0]["question"])
    ar = sorted(r["detail"]["expected"] for r in rows if r["type"] == Q.T_ARITH)
    check("산술 3건: 2×2×4=16(12 아님), 1,200의 62%=744(700 아님), 45÷20=2.25회", ar, [2.25, 16.0, 744.0])
    check("용어 바뀜 1건(민원봇)", [r["detail"]["name"] for r in rows if r["type"] == Q.T_TERM], ["민원봇"])
    check("평가위원·태도 칸 채움", all(r["persona"] and r["attitude"] in ("neutral", "adversarial") for r in rows))
    check("question_type 3종 안", {r["question_type"] for r in rows} <= {"business_overview", "technical_depth", "proposal_validation"})
    check("id QM-001부터·rank 1부터", (rows[0]["id"], rows[0]["rank"], rows[-1]["rank"]), ("QM-001", 1, len(rows)))
    check("LLM 안 씀 표시", info["llm"], False)
    print("   가중 바꿔도 상위 5 겹침:", info["top5_stability"])
    # 성공 기준은 "흔들리는지 표로 공개"(설계 3절 QM2) — 값이 몇이어야 한다는 기준은 없어 표가 나오는지만 본다
    check("가중 바꾼 판 3개의 상위 5 겹침 표", sorted(info["top5_stability"]) == sorted(Q.ALT_WEIGHTS)
          and all(0 <= v <= 5 for v in info["top5_stability"].values()))

    # 깨끗한 판: 재료 0 (요건 경계·산술·약속·숫자 오탐 0)
    pr_c, rep_c = report_of(False)
    out_c = Q.build(pr_c, rep_c)
    check("깨끗한 판 질문 재료 0개(오탐 0)", [r["type"] for r in out_c["qa_materials"]], [])

    # 전략 추정 위험은 점수가 커도 맨 뒤 + 발표 배점 points_pres를 먼저 씀
    pr_s = copy.deepcopy(pr)
    pr_s["strategy"] = {"requirements": [
        {"n": 1, "text": "평일 오후 평균 대기 시간을 3분 이내로 줄여야 한다", "kind": "기술", "points": 10, "points_pres": 40,
         "quote": "평일 오후 평균 대기 시간을 3분 이내로 줄여야 한다"},
        {"n": 2, "text": "시범 운영 기간의 답변 정답률은 95% 이상", "kind": "기술", "points": 20,
         "quote": "시범 운영 기간의 답변 정답률은 95% 이상"}],
        "risks": [{"req": 1, "text": "대기 시간 목표를 맞출 근거가 약함", "why": "실적 없음"}]}
    out_s = Q.build(pr_s, rep)
    rs = out_s["qa_materials"]
    check("전략 추정 위험은 맨 뒤·estimated True", (rs[-1]["type"], rs[-1]["estimated"]), (Q.T_RISK, True))
    risk_score = rs[-1]["priority"]["score"]
    check("위험 순서 점수(배점 40 → 몫 1.33)가 숫자 차이(3.0)보다 작아도/커도 뒤 — 점수 1.33",
          round(risk_score, 2), 1.33)
    altd = next(r for r in rs if r["key"].startswith("altdoc"))
    check("points_pres(발표 배점 40)를 points(10)보다 먼저", altd["priority"]["points"], 40)
    check("기술 요구사항 경계·A' → technical_depth, 평가위원 tech/professor",
          (altd["question_type"], altd["persona"] in ("tech", "professor")), ("technical_depth", True))
    check("발표 건 없으면 빈 칸", Q.build(None, rep)["qa_materials"], [])
    return pr, rep, out


# ── ④ I6 이월 · I7 카드 · QA1 · QA5 ─────────────────────────
def t4_carry_cards_views(pr, rep, out):
    rows1 = out["qa_materials"]
    prev = {"id": "r1", "qa_materials": rows1}
    # 2차: 300 → 370으로 고쳐 말함, M1 전달. 나머지는 그대로
    speech2 = [S(s["start"], s["text"].replace("300통", "370통")) for s in SPEECH_BAD]
    checks2 = copy.deepcopy(CHECKS_BAD)
    checks2["checks"][0].update(**{"pass": True, "quote": "하루 370통의 전화 상담이 감소합니다", "rejected": ""})
    pr2, rep2 = report_of(True, speech=speech2, checks=checks2)
    out2 = Q.build(pr2, rep2, prev_report=prev)
    rows2, info2 = out2["qa_materials"], out2["qa_materials_info"]
    res_keys = {k for x in info2["resolved"] for k in [x["key"]] + x.get("merged_keys", [])}  # 합쳐진 재료도 해소로 셈(구현기록 171)
    check("I6 2차: 370 고쳐 말함 → '숫자 차이 370' 해소", any(k.startswith("num|") and "370" in k for k in res_keys))
    check("I6 2차: M1 전달 → 빠뜨린 메시지 M1 해소", any(k.startswith("msg|M1") for k in res_keys))
    carried = [r for r in rows2 if r["carried_from"]]
    check("I6 2차: 남은 재료는 carried_from r1·status 이월", {(r["carried_from"], r["status"]) for r in carried}, {("r1", "이월")})
    check("I6 2차: 이월 재료가 맨 앞", all(r["carried_from"] for r in rows2[:len(carried)]))
    check("I6 해소율 = 해소 수 ÷ 1차 수", info2["resolve_rate"], round(len(info2["resolved"]) / len(rows1), 3))
    out3 = Q.build(pr2, rep2, prev_report={"id": "r2", "qa_materials": rows2})
    check("I6 3차: 처음 나온 회차 id(r1)를 그대로", {r["carried_from"] for r in out3["qa_materials"]}, {"r1"})
    check("옛 리포트(qa_materials 칸 없음)면 이월 없음·prev_count None",
          (Q.build(pr2, rep2, prev_report={"id": "old"})["qa_materials_info"]["prev_count"]), None)

    cards = out["qa_cards"]
    check(f"I7 카드 수 = RFP 숫자 조건 수({RFP_CONDITIONS})", len(cards), RFP_CONDITIONS)
    c95 = next(c for c in cards if c["frag"] == "95%")
    check("I7 95% 카드: 이상·제안서 95%·여유 0·답 칸 빈칸", (c95["bound"], c95["proposal"]["frag"], c95["margin"], c95["answer_30s"]),
          ("이상", "95%", "여유 0", ""))
    c1d = next(c for c in cards if c["frag"] == "1일")
    check("I7 1일 카드: 제안서에 없음, 발화 '3일 이내'(100초)", (c1d["margin"], c1d["speech"]["said"], c1d["speech"]["t"]),
          ("제안서에 없음", True, 100.0))
    check("I7 RFP 원문 확인", all(c["rfp_verified"] for c in cards))

    view = out["evaluator_view"]
    check("QA1 평가항목 RFP 순서(1·3·5·6·7)", [v["requirement"]["n"] for v in view], [1, 3, 5, 6, 7])
    check("QA1 두 줄씩", all(len(v["lines"]) == 2 for v in view))
    v1 = view[0]
    check("QA1 요구사항 1: 메모할 문장 150초, 물을 곳에 A' '2개 채널'",
          (v1["memo"]["t"], any("2개" in a["question"] for a in v1["ask"])), (150.0, True))
    check("QA1 점수·등급 칸 없음", all("score" not in v and "grade" not in v for v in view))

    bk = out["backup_slides"]
    print("   예비 장표:", [(b["after_slide"], b["count"]) for b in bk])
    check("QA5 예비 장표 추천 있음(재료 2개 이상 장)", bool(bk) and all(b["count"] >= Q.BACKUP_MIN for b in bk))
    check("QA5 근거 문장은 제안서·RFP 원문만, 최대 3", all(e["source"] in ("제안서", "RFP") for b in bk for e in b["evidence"])
          and all(len(b["evidence"]) <= 3 for b in bk))


# ── ⑤ 입력칸 저장 · pipeline 통합 ────────────────────────────
def t5_server_pipeline():
    import server
    pr = {"id": "abcd1234"}
    server._apply_project(pr, {"presenter_name": "  김민준  ", "presenter_role": "PM", "pm_name": "김민준",
                               "company_names": "큐랩, QLab\n큐랩", "competitor_names": ["누리클라우드", " ", "콜마스터"],
                               "qa_time_limit_min": "5", "time_limit_min": 0})
    check("입력칸 저장: 이름 다듬음·목록·분", (pr["presenter_name"], pr["company_names"], pr["competitor_names"], pr["qa_time_limit_min"],
                                     pr["time_limit_min"]), ("김민준", ["큐랩", "QLab"], ["누리클라우드", "콜마스터"], 5.0, None))
    check("PROJECT_FIELDS에 새 칸 6개", all(k in server.PROJECT_FIELDS for k in
                                        ("presenter_name", "presenter_role", "pm_name", "company_names", "competitor_names",
                                         "qa_time_limit_min")))

    # pipeline.analyze: 받아 적기·AI 판정·코칭은 대역, 소리는 30초 사인파
    lines = ["안녕하십니까 주식회사 큐랩의 이서연입니다.", "반복 문의 절반을 AI가 맡으면 하루 300통의 전화 상담이 감소합니다.",
             "무상 유지보수 3년을 드리겠습니다.", "민원봇이 바로 답합니다."]
    words, t = [], 0.5
    for ln in lines:
        for w in ln.split():
            words.append({"start": t, "end": t + 0.4, "word": w, "prob": 0.95})
            t += 0.5
        t += 1.5
    orig = (P.A.transcribe, P.judge_all, P.llm.coach)
    fake_terms = {"terms": [{"term": TERM, "used": False, "status": "안 씀", "variants": [
        {"name": "민원봇", "quote": "민원봇이 바로 답합니다", "t": None, "status": "다른 이름", "prob": 0.95}]}]}
    try:
        P.A.transcribe = lambda *a, **k: [dict(w) for w in words]
        P.judge_all = lambda sents, *a, **k: (None, None, {**fake_terms, "terms": [
            {**fake_terms["terms"][0], "variants": [{**fake_terms["terms"][0]["variants"][0], "t": sents[-1]["start"]}]}]})
        P.llm.coach = lambda *a, **k: {"summary": "", "questions": [], "number_check": [], "expert_followup": [], "model": "가짜"}
        with tempfile.TemporaryDirectory() as d:
            wav = Path(d) / "tone.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=30", str(wav)], check=True)
            proj = {**project(True), "time_limit_min": 0.4}  # 24초 제한 → 30초 영상은 6초 넘김
            rep = P.analyze(wav, {}, "시험", use_llm=True, log=lambda s: None, project=proj)
            bare = {k: v for k, v in proj.items() if k not in ("presenter_name", "presenter_role", "pm_name", "company_names",
                                                                "competitor_names", "qa_time_limit_min")}
            rep_bare = P.analyze(wav, {}, "시험", use_llm=True, log=lambda s: None, project=bare)
    finally:
        P.A.transcribe, P.judge_all, P.llm.coach = orig
    rc = by_id(rep["rule_checks"])
    check("형식 = 지금 SCHEMA_VERSION", rep["schemaVersion"], P.SCHEMA_VERSION)
    check("pipeline RC1·RC2·RC3·RC5·RC6 확인해 보세요",
          [rc[c]["status"] for c in ("RC1", "RC2", "RC3", "RC5", "RC6")], [R.ST_FLAG] * 5)
    check("pipeline RC2 넘긴 초 = report.time.over_sec", rc["RC2"]["over_sec"], rep["time"]["over_sec"])
    check("pipeline 질문 재료 1순위 숫자 차이 300통", (rep["qa_materials"][0]["type"], rep["qa_materials"][0]["detail"]["said"]),
          (Q.T_NUM, "300통"))
    check("새 입력칸이 있어도 없어도 점수 같음(점수 밖)", (rep["total"], rep["items"]), (rep_bare["total"], rep_bare["items"]))
    check("입력칸 없으면 RC1·RC3 확인 안 함", [by_id(rep_bare["rule_checks"])[c]["status"] for c in ("RC1", "RC3")], [R.ST_SKIP] * 2)
    for k in ("qa_materials_info", "qa_cards", "evaluator_view", "backup_slides"):
        check(f"리포트에 {k} 칸", k in rep)

    # rescore: 옛 리포트(1.4, 새 칸 없음)를 다시 채점하면 새 칸을 채운다
    old = copy.deepcopy(rep)
    for k in ("rule_checks", "qa_materials", "qa_materials_info", "qa_cards", "evaluator_view", "backup_slides"):
        old.pop(k)
    old["schemaVersion"] = "1.4"
    old.pop("findings_raw", None)
    old["findings"].append({"code": "FACE_TOUCH", "item": "confidence", "type": "improve", "start": 0.0,
                            "end": 10.0, "text": "손으로 얼굴을 만졌어요", "tip": "손은 허리 높이에 두세요",
                            "value": 1, "events": [{"start": 3.0, "end": 4.0}]})
    again = P.rescore(old, {}, log=lambda s: None, project=proj)
    for field in ("findings", "findings_raw"):
        face = next(f for f in again[field] if f["code"] == "FACE_TOUCH")
        check(f"rescore: 옛 회차의 {field}도 얼굴 접촉 판단 보류", (face["type"], face["events"]),
              ("hold", [{"start": 3.0, "end": 4.0}]))
    check("rescore: 지금 형식 + rule_checks·qa_materials 채움", (again["schemaVersion"], again["rule_checks"] is not None,
                                                         len(again["qa_materials"]) > 0), (P.SCHEMA_VERSION, True, True))


if __name__ == "__main__":
    t1_violations()
    t2_clean()
    pr, rep, out = t3_materials()
    t4_carry_cards_views(pr, rep, out)
    t5_server_pipeline()
    print("\n실패:", fails if fails else "없음")
    sys.exit(1 if fails else 0)
