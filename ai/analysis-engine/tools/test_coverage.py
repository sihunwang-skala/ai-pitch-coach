"""배점표 추출 · BM25 · 4축 레지스트리 · 배점 커버리지 · 요건 경계·산술 · pipeline 연결 시험 (구현기록 132~139)

무엇을:
  ① 배점표 추출(strategy.score_table): 한빛시 가상 RFP 2쪽 "5. 평가 기준 (기술 80점)" → 항목 4개 15·30·20·15, 합계 80 = 총점,
     띄어쓰기를 잃은 pypdf 글도 같게, 줄 안 배점("(배점 15점)") RFP의 합계 100 ≠ 기술 90 경고, 붙은 숫자("3010") 나누기,
     나눌 수 없는 경우 비워 두기, 큰 항목(부모) 찾기, 믿을 수 없는 표(trust False), 사람이 넣은 배점표
  ② 요구사항 번호 줄(req_rows)·평가 항목 잇기(map_items), strategy.build(가짜 LLM)에서 번호 줄 보충·배점 칸·2단계 입력
  ③ BM25(search): 조각 나누기·순위·같은 입력 같은 순위, 줄 바꿈 이어 붙이기, 쪽 번호
  ④ 추적 매트릭스(가짜 LLM): 넘어간 온도·시드, 입력 길이, 인용 확인(후보에 없는 인용 → 누락), LLM 실패 → 낱말 겹침
  ⑤ 배점 가중 커버리지·알림(배점 큰 항목 빠짐 맨 위)·슬라이드 시간 비율
  ⑥ 요건 경계(여유 0·못 미침·기준 그대로·지금 상태 거르기)·산술(비율·차이·변화율·곱)
  ⑦ 4축 레지스트리·메시지 상태(confirmed·asserted·missing)·메시지 숫자 "제안서 370통 / 발화 300통"
  ⑧ 메시지 중요도(S7) 점수 구성
  ⑨ pipeline.analyze: report.coverage·report.registry 칸, 발표 건 없으면 null, LLM 켬(가짜)·끔, timing.coverage
입력: 실제 LLM·Whisper 없이(가짜 call_llm·가짜 받아 적기). 한빛시 PDF(07_리허설_대본/촬영_1127)가 있으면 그 글로, 없으면 같은 내용의
      글(이 파일 안 HANBIT_RFP)로 — 가상 자료라 시험에 넣어도 됨(실제 기관 자료 아님)
사용: .venv/bin/python tools/test_coverage.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import coverage, crosscheck, llm, registry, search, strategy  # noqa: E402
from analysis import pipeline as P  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


# 한빛시 가상 RFP(server.pdf_text로 뽑은 글과 같은 줄 구성 — PDF가 없을 때 씀)
HANBIT_RFP = """한빛시 AI 민원 안내 서비스 구축 사업
제안요청서
1. 사업 개요
사업명 한빛시 AI 민원 안내 서비스 구축 사업
사업 기간 계약일부터 6개월
계약 방법 협상에 의한 계약 (기술 80점 + 가격 20점)
2. 추진 배경과 현황
민원 콜센터에 하루 평균 1,200건의 전화가 들어오며, 그중 62%(약 744건)가 여권 발급 서류, 쓰레기 배출 요일, 주차 과
태료 납부 방법 등 답이 정해진 반복 문의이다.
평일 오후 평균 대기 시간이 7분을 넘고, 저녁·주말에는 상담을 받을 수 없다.
3. 사업 목표
반복 문의를 24시간 자동으로 안내하여 상담 대기를 줄인다.
평일 오후 평균 대기 시간을 3분 이내로 낮춘다.
4. 요구사항
번호 요구사항 세부 내용
SFR-001 다채널 응대 전화(음성 안내), 홈페이지, 카카오톡 채널에서 하나의 답변 기준으로 같
은 안내를 제공할 것
SFR-002 근거 표시 모든 답변에 근거가 된 조례·안내문의 출처를 표시할 것
SFR-003 오답 방지 근거를 찾지 못한 질문은 추측하여 답하지 말고 상담사에게 연결할 것
SFR-004 상담사 이관 상담사 연결 시 시민의 질문 내용과 찾은 근거를 함께 전달하여 같은 질
문을 반복하지 않게 할 것
SFR-005 근거 문서 관리 담당 공무원이 관리 화면에서 근거 문서를 바꾸면 다음 날부터 답변에 반
영될 것
SER-001 개인정보 보호 모든 처리는 한빛시 전산실 내부 서버에서 수행하고, 외부 AI 서비스로
개인정보를 전송하지 말 것
SER-002 기록 활용 상담 기록은 이름·주소·연락처를 가린 뒤에만 개선에 사용할 것
PER-001 시범 운영 1개 부서에서 시범 운영하고, 정답률 90% 이상인 항목만 전체 부서로 확
대할 것
PMR-001 수행 일정 6개월 안에 구축·시범 운영·전체 확대·운영 이관을 마칠 것
5. 평가 기준 (기술 80점)
평가 항목 배점 주요 평가 내용
사업 이해도 15 현황·문제와 사업 목표 이해
기술 방안 30 다채널 응대, 근거 표시, 오답 방지, 보안
수행 계획 20 일정의 실현 가능성, 시범 운영과 확대 기준
기대 효과 15 대기 시간·상담 건수 개선의 구체성
6. 제안 발표
제안 발표 15분, 질의응답 10분
발표자는 사업 책임자로 한다."""
HANBIT_PROPOSAL = """1. 사업 이해
한빛시 민원 콜센터에는 하루 평균 1,200건의 전화가 들어오고, 그중 62%(약 744건)가 답이 정해진 반복 문의입니다. 평일 오후
평균 대기 시간은 7분을 넘고, 저녁과 주말에는 상담을 받을 수 없습니다.
2. 제안 핵심
① 세 채널 같은 답 전화·홈페이지·카카오톡 세 곳에서 같은 답을 드립니다. SFR-001
② 근거 있는 답 모든 답에 조례·안내문 근거를 붙이고, 근거가 없으면 추측하지 않고 상담사에게 바로 연결합니다. SFR-002·003
3. 시스템 구성과 보안
모든 처리는 한빛시 전산실 내부 서버에서 하고, 개인정보를 외부로 보내지 않습니다. (SER-001)
4. 추진 일정
5~6개월 전체 부서 확대, 상담사 교육, 운영 이관 운영 매뉴얼 인수
시범 운영에서 정답률 90%에 못 미치는 항목은 확대하지 않습니다. (PER-001)
5. 기대 효과 (목표)
하루 전화 상담 건수 1,200건 약 830건 (하루 370통 감소)
평일 오후 평균 대기 7분 이상 3분 이내"""
# 12/2 데모 RFP를 정성·정량 구역으로 바꿨다(E5, 구현기록 200) → 이 시험의 기대값(4항목·기술 80)은 11/27 판 PDF 기준이라 그 판을 본다
PDF = Path("/Users/choieunju/project/Skala_final/07_리허설_대본/촬영_1127/03_제안요청서_한빛시_1127판.pdf.bak")


def rfp_from_pdf():
    """한빛시 PDF가 있으면 서버와 같은 방법(server.pdf_text)으로 뽑은 글, 없으면 None."""
    if not PDF.exists():
        return None
    import pypdf
    from server import pdf_text
    return pdf_text(pypdf.PdfReader(str(PDF)))


# ── ① 배점표 추출 ───────────────────────────────────────────
print("① 배점표 추출")
pdf_rfp = rfp_from_pdf()
for label, text in (("한빛시 PDF(server.pdf_text)", pdf_rfp), ("한빛시 글(파일 안)", HANBIT_RFP)):
    if text is None:
        print(f"  (건너뜀: {label} 없음 — {PDF})")
        continue
    tab = strategy.score_table(text)
    check(f"{label}: 항목·배점", [(i["name"], i["points_doc"], i["points_pres"]) for i in tab["items"]],
          [("사업 이해도", 15.0, None), ("기술 방안", 30.0, None), ("수행 계획", 20.0, None), ("기대 효과", 15.0, None)])
    check(f"{label}: 총점 80(표 위 제목)·합계 80·합계 맞음·믿음", (tab["declared"], tab["sum_doc"], tab["sum_ok"], tab["trust"]),
          (80.0, 80.0, True, True))
    check(f"{label}: 열 하나·경고 없음", (tab["columns"], tab["warnings"]), (1, []))
    check(f"{label}: 주요 평가 내용", tab["items"][1]["desc"], "다채널 응대, 근거 표시, 오답 방지, 보안")
if PDF.exists():
    import pypdf
    raw = "\n".join(p.extract_text() for p in pypdf.PdfReader(str(PDF)).pages)  # 띄어쓰기 자리에 \x01이 남는 pypdf 그대로
    tab = strategy.score_table(raw)
    check("pypdf 그대로(띄어쓰기 잃음)도 같은 배점", [i["points_doc"] for i in tab["items"]], [15.0, 30.0, 20.0, 15.0])
    check("pypdf 그대로: 제어 문자 지움", "\x01" in tab["declared_quote"], False)

inline = (ROOT / "web" / "samples" / "hanbit_rfp.txt").read_text()
tab = strategy.score_table(inline)
check("줄 안 배점: 항목 7개", [i["name"] for i in tab["items"]],
      ["서비스 채널", "답변 근거", "정확도", "개인정보 보호", "운영 시간", "대기 시간", "관리 기능"])
check("줄 안 배점: 합계 100 ≠ 기술 90 → 경고, 비율로는 믿음", (tab["sum_doc"], tab["declared"], tab["sum_ok"], tab["trust"],
                                                     any("100점" in w and "90점" in w for w in tab["warnings"])),
      (100.0, 90.0, False, True, True))

JOINED = """평가 기준
평가 항목 서류 배점 발표 배점 주요 평가 내용
사업 이해 3010 현황 이해
기술 방안 2510 기능과 보안
수행 계획 2010 일정과 인력
기대 효과 55 효과의 구체성
계 8035"""
tab = strategy.score_table(JOINED)
check("붙은 숫자: 두 열", tab["columns"], 2)
check("붙은 숫자: 서류·발표로 나눔", [(i["points_doc"], i["points_pres"], i["joined"]) for i in tab["items"]],
      [(30.0, 10.0, "3010"), (25.0, 10.0, "2510"), (20.0, 10.0, "2010"), (5.0, 5.0, "55")])
check("붙은 숫자: 계 8035 → 80·35, 합계 맞음", (tab["total_doc"], tab["total_pres"], tab["sum_ok"], tab["trust"]),
      (80.0, 35.0, True, True))
check("붙은 숫자: 나눴다는 경고", any("붙어 나온 숫자 4개" in w for w in tab["warnings"]), True)
AMBIG = """평가 항목 서류 배점 발표 배점
가 항목 1010
나 항목 1010
계 2020"""
tab = strategy.score_table(AMBIG)
check("나누기가 여럿(10·10 / 10·10 뿐이지만 101·0 등은 상한으로 막힘) → 하나면 나눔",
      [(i["points_doc"], i["points_pres"]) for i in tab["items"]], [(10.0, 10.0), (10.0, 10.0)])
AMBIG2 = """평가 항목 서류 배점 발표 배점
가 항목 10
나 항목 10
계 1010"""
tab = strategy.score_table(AMBIG2)
check("한 칸씩만 적힌 두 열(어느 열인지 둘 다 됨) → 비워 두고 경고, 믿지 않음",
      ([(i["points_doc"], i["points_pres"]) for i in tab["items"]], tab["trust"], any("나누지 못함" in w for w in tab["warnings"])),
      ([(None, None), (None, None)], False, True))
PARENT = """제안서 평가 항목 및 배점 (총 60점)
평가 항목 배점 평가 내용
기술 부문 40
기술 방안 25 기능의 적절성
보안 대책 15 보안의 적절성
관리 부문 20 일정의 실현성"""
tab = strategy.score_table(PARENT)
check("큰 항목(부모): 25+15=40인 줄은 부모로, 합계 60", ([(i["name"], i["leaf"], i["parent"]) for i in tab["items"]],
                                                tab["sum_doc"], tab["sum_ok"]),
      ([("기술 부문", False, None), ("기술 방안", True, "기술 부문"), ("보안 대책", True, "기술 부문"), ("관리 부문", True, None)],
       60.0, True))
BAD = """평가 항목 배점
가가 3
나나 1"""
tab = strategy.score_table(BAD)
check("총점을 못 찾은 표는 믿지 않음(같은 무게로)", (tab["sum_ok"], tab["trust"]), (None, False))
man = strategy.manual_score_table("사업 이해도 | 15 | 5\n기술 방안 | 30 | 10\n계 | 45 | 15")
check("사람이 넣은 배점표(두 열·계 줄)", ([(i["name"], i["points_doc"], i["points_pres"]) for i in man["items"]], man["sum_ok"],
                                  man["trust"], man["columns"]),
      ([("사업 이해도", 15.0, 5.0), ("기술 방안", 30.0, 10.0)], True, True, 2))
basis = strategy.rfp_basis(HANBIT_RFP, None, "사업 이해도 | 15 | 5\n기술 방안 | 30 | 10")
check("rfp_basis: 사람이 넣은 표가 먼저", (basis["score_table"]["source"], len(basis["score_table"]["items"])), ("직접 입력", 2))

# ── ② 요구사항 번호 줄 · 평가 항목 잇기 · strategy.build ──────────────────
print("② 요구사항 번호 줄")
rows = strategy.req_rows(pdf_rfp or HANBIT_RFP)
check("번호 줄 9개", [r["req_id"] for r in rows],
      ["SFR-001", "SFR-002", "SFR-003", "SFR-004", "SFR-005", "SER-001", "SER-002", "PER-001", "PMR-001"])
check("줄 바꿈 이어 붙임(같은 질 + 문을)", "같은 질문을" in rows[3]["text"], True)
check("종류(번호 머리)", [rows[0]["kind"], rows[5]["kind"], rows[7]["kind"], rows[8]["kind"]], ["기능", "보안", "기술", "사업"])
basis = strategy.rfp_basis(pdf_rfp or HANBIT_RFP)
check("평가 항목 잇기: SFR·SER → 기술 방안, PER·PMR → 수행 계획", [r["eval_name"] for r in basis["requirements"]],
      ["기술 방안"] * 7 + ["수행 계획"] * 2)
check("요구사항의 points_doc = 그 항목 배점, points_pres 없음", (basis["requirements"][0]["points_doc"],
                                                       basis["requirements"][0]["points_pres"]), (30.0, None))
check("요구사항 번호 붙은 자리(줄·쪽)", (rows[0]["line"] is not None, rows[0]["page"]), (True, None))

calls = []


def fake_strategy_llm(system, user, schema, temperature=0.2, out_tokens=2048, warn=None, seed=None):
    calls.append((system, user, temperature))
    if system == strategy.REQ_SYSTEM:  # 1단계: LLM이 9개 중 2개만 뽑았다고 함
        return {"requirements": [
            {"text": "세 채널에서 같은 답", "kind": "기능", "points": 0, "quote": "하나의 답변 기준으로 같"},
            {"text": "개인정보를 외부로 보내지 않음", "kind": "보안", "points": 0, "quote": "외부 AI 서비스로"}],
            "terms": ["한빛시 AI 민원 안내 서비스"], "evaluation": {"found": False, "method": "", "tech_points": 0,
                                                            "price_points": 0, "presentation": "", "evaluators": "", "quote": ""}}
    return {"customer_value": [], "plans": [], "differentiators": [], "competitive": [], "extras": [], "risks": [],
            "messages": [], "flow": []}


orig = llm.call_llm
llm.call_llm = fake_strategy_llm
try:
    warn = []
    st = strategy.build(pdf_rfp or HANBIT_RFP, "회사 정보", "", "", warn)
finally:
    llm.call_llm = orig
check("build: LLM 2개 + 번호 줄 보충 = 9개", len(st["requirements"]), 9)
check("build: 보충 경고", any("코드로 더함" in w for w in warn), True)
check("build: score_table 칸", (len(st["score_table"]["items"]), st["score_table"]["trust"]), (4, True))
check("build: LLM 요구사항에도 번호·항목·배점", (st["requirements"][0].get("req_id"), st["requirements"][0].get("eval_name"),
                                         st["requirements"][0].get("points_doc")), ("SFR-001", "기술 방안", 30.0))
check("build: 배점 큰 항목의 요구사항이 앞(기술 방안 30 → 수행 계획 20)", [r["eval_name"] for r in st["requirements"]][-2:],
      ["수행 계획", "수행 계획"])
check("build: 2단계 입력에 평가 항목 배점", "[평가 항목: 기술 방안 30점]" in calls[-1][1], True)

# ── ③ BM25 ─────────────────────────────────────────────────
print("③ BM25")
docs = ["모든 답변에 조례 근거를 표시한다", "평일 오후 대기 시간을 3분 이내로", "상담사에게 연결할 때 근거를 함께 넘긴다", "인사말"]
idx = search.BM25(docs)
check("순위: '근거 표시' → 0번 먼저", [i for i, _ in idx.top("답변 근거 표시", k=2)], [0, 2])
check("겹친 낱말 없는 조각은 뺌", [i for i, _ in idx.top("카카오톡", k=3)], [])
check("같은 입력 같은 순위", idx.top("대기 시간 3분", k=3), search.BM25(docs).top("대기 시간 3분", k=3))
check("숫자 값 조각: 90%와 95%는 다름", ("#90%" in search.tokens("정답률 90% 이상"), "#95%" in search.tokens("정답률 90% 이상")),
      (True, False))
check("천이백 통 = 1,200건 같은 조각", "#1200건" in search.tokens("하루 천이백 통") and "#1200건" in search.tokens("1,200건"), True)
check("서술어 끝 조각(니다) 뺌", "니다" in search.tokens("줄어듭니다"), False)
check("낱말 비율", search.overlap("근거 표시", "모든 답변에 근거를 표시"), 1.0)
segs = search.segments("4. 요구사항\nSFR-004 같은 질\n문을 반복하지 않게 할 것\nSFR-005 다음", "RFP")
check("줄 바꿈 이어 붙이기(번호 줄 앞에서 끊음)", [s["text"] for s in segs], ["4. 요구사항", "SFR-004 같은 질 문을 반복하지 않게 할 것",
                                                                 "SFR-005 다음"])
segs = search.segments("첫 쪽 글\f둘째 쪽 글\f셋째", "제안서")
check("쪽 번호(\\f 경계)", [s["page"] for s in segs], [1, 2, 3])

# ── ④ 추적 매트릭스 (가짜 LLM) ─────────────────────────────────
print("④ 추적 매트릭스")
SLIDES = ("[슬라이드 1]\n한빛시 AI 민원 안내\n6개월 안에, 반복 문의를 24시간 서비스로\n"
          "[슬라이드 2]\n01 현황과 문제\n1,200통\n하루 평균 민원 전화\n7분+\n평일 오후 평균 대기\n"
          "[슬라이드 3]\n02 기술 방안\n세 곳에서 같은 답\n답마다 근거 표시\n근거가 없으면 상담사에게 연결\n"
          "[슬라이드 4]\n03 수행 계획\n6개월 일정\n정답률 90% 이상인 항목만 확대\n"
          "[슬라이드 5]\n04 기대 효과\n하루 전화 상담 1,200통\n약 830통\n하루 370통 감소")
SCRIPT = ("[슬라이드 1]\n안녕하십니까.\n[슬라이드 2]\n하루 평균 천이백 통의 전화가 들어옵니다.\n"
          "[슬라이드 3]\n전화와 홈페이지와 카카오톡 세 곳에서 같은 답을 드립니다.\n"
          "[슬라이드 4]\n일정은 여섯 달입니다.\n[슬라이드 5]\n하루 삼백칠십 통의 전화가 줄어듭니다.")
MSGS = [{"id": "M1", "text": "전화·홈페이지·카카오톡 세 곳에서 같은 답을 드린다"},
        {"id": "M2", "text": "하루 370통의 전화 상담이 줄어든다"},
        {"id": "M3", "text": "상담사 교육 영상을 매달 새로 만든다"},           # 어느 자료에도 없음 → missing
        {"id": "M4", "text": "정답률 90% 이상인 항목만 확대"}]               # 슬라이드·RFP에 있음
project = {"rfp_text": HANBIT_RFP, "proposal_text": HANBIT_PROPOSAL, "slides_text": SLIDES, "script_text": SCRIPT,
           "messages": MSGS}
sents = [{"start": 0.0, "end": 3.0, "text": "안녕하십니까."},
         {"start": 4.0, "end": 9.0, "text": "하루 평균 천이백 통의 전화가 들어옵니다."},
         {"start": 10.0, "end": 16.0, "text": "전화와 홈페이지와 카카오톡 세 곳에서 같은 답을 드립니다."},
         {"start": 17.0, "end": 20.0, "text": "일정은 여섯 달입니다."},
         {"start": 200.0, "end": 205.0, "text": "하루 삼백 통의 전화가 줄어듭니다."}]
words = []
for s in sents:
    ws = s["text"].split()
    step = (s["end"] - s["start"]) / len(ws)
    words += [{"start": s["start"] + k * step, "end": s["start"] + (k + 1) * step - 0.01, "word": w,
               "prob": 0.55 if w == "삼백" else 0.95} for k, w in enumerate(ws)]
seen = []


def fake_cover(system, user, schema, temperature=0.2, out_tokens=2048, warn=None, seed=None):
    """요구사항 줄마다: 기술 방안 쪽(SFR·SER)은 발화 후보 1번 인용으로 충족, SFR-003은 지어낸 인용(후보에 없음), 나머지는 누락."""
    assert system == coverage.COVER_SYSTEM
    seen.append({"temperature": temperature, "seed": seed, "tokens": llm.est_tokens(system) + llm.est_tokens(user) + out_tokens,
                 "user": user})
    first = lambda src: next((ln.split(". ", 1)[1].split(") ", 1)[-1] for blk in [user.split(f"[{src}]")[1:2]]
                              for ln in (blk[0].split("\n[")[0].splitlines() if blk else []) if ln[:2] == "1."), "")
    req = user.split("\n")[0]
    cells = []
    for src in coverage.SOURCES:
        q = first(src)
        if "SFR-003" in user or "오답 방지" in req:
            cells.append({"source": src, "status": "충족", "cand": 1, "quote": "지어낸 인용 문장입니다 열 글자 넘게"})
        elif "같은 안내를 제공" in req:
            cells.append({"source": src, "status": "충족", "cand": 1, "quote": q[:30]})
        else:
            cells.append({"source": src, "status": "누락", "cand": 0, "quote": ""})
    return {"cells": cells}


llm.call_llm = fake_cover
try:
    warn = []
    cov = coverage.build(project, sents, words, None, None, 205.0, use_llm=True, warn=warn)
finally:
    llm.call_llm = orig
row = {r["id"]: r for r in cov["rows"]}
check("행: 요구사항 9 + 요구사항 없는 평가 항목 2(사업 이해도·기대 효과)", (len(cov["rows"]), [r["id"] for r in cov["rows"]][-2:]),
      (11, ["E1", "E4"]))
check("LLM 호출 = 행 수, 온도 0·고정 시드", (len(seen), {x["temperature"] for x in seen}, {x["seed"] for x in seen}),
      (11, {0}, {llm.SEED}))
check("입력이 8,192토큰 한도 안(가장 긴 호출)", max(x["tokens"] for x in seen) < 8192, True)
check("평가 항목 행은 관련 RFP 내용을 같이 보냄", any("관련 RFP 내용:" in x["user"] and "사업 이해도" in x["user"] for x in seen), True)
c = row["SFR-001"]["cells"]
check("SFR-001: 칸 네 개 충족(인용이 후보에 있음)", [c[k]["status"] for k in ("proposal", "slides", "script", "speech")],
      ["충족"] * 4)
check("SFR-001 발화 칸: 시각·확신값", (c["speech"].get("t"), c["speech"].get("prob")), (10.0, 0.95))
check("SFR-003: 후보에 없는 인용 → 누락으로 내림", (row["SFR-003"]["cells"]["speech"]["status"],
                                           row["SFR-003"]["cells"]["speech"]["rejected"]), ("누락", "인용이 후보 조각에 없음"))
check("제안서 'SFR-002·003' 줄이 SFR-003 제안서 후보에 먼저", "SFR-002·003" in next(
    x["user"] for x in seen if "오답 방지" in x["user"].split("\n")[0]).split("[제안서]")[1].split("\n")[1], True)
check("method = llm, model 칸", (cov["method"], cov["model"]), ("llm", llm.LLM_MODEL))


def boom(*a, **k):
    raise RuntimeError("연결 안 됨")


llm.call_llm = boom
try:
    warn = []
    cov2 = coverage.build(project, sents, words, None, None, 205.0, use_llm=True, warn=warn)
finally:
    llm.call_llm = orig
check("LLM 실패 → 낱말 겹침으로, 경고 두 줄(첫 실패·행 수)", (cov2["method"], sum("추적 표 LLM 판정" in w for w in warn)), ("code", 2))
llm.call_llm = fake_cover
orig_cap, orig_par = coverage.MAX_LLM_ROWS, llm.PARALLEL
try:
    coverage.MAX_LLM_ROWS = 3
    seen.clear()
    warn = []
    capped = coverage.build(project, sents, words, None, None, 205.0, use_llm=True, warn=warn)
    check("행 상한 3: LLM 3번, 배점 큰 기술 방안(30점) 행부터, 경고", (len(seen), {r["eval_item"] for r in capped["rows"]
                                                                       if r["cells"]["speech"]["method"] == "llm"},
                                                              any("3행만 LLM" in w for w in warn), capped["method"]),
          (3, {"E2"}, True, "code+llm"))
    coverage.MAX_LLM_ROWS = orig_cap
    llm.PARALLEL = "all"
    par = coverage.build(project, sents, words, None, None, 205.0, use_llm=True, warn=[])
    check("동시에 묻기(LLM_PARALLEL=all)도 차례대로와 같은 결과", [r["cells"] for r in par["rows"]] == [r["cells"] for r in cov["rows"]],
          True)
finally:
    coverage.MAX_LLM_ROWS, llm.PARALLEL, llm.call_llm = orig_cap, orig_par, orig
cov3 = coverage.build(project, sents, words, None, None, 205.0, use_llm=False, warn=[])
check("use_llm False → LLM 안 부름(낱말 겹침)", cov3["method"], "code")
# 낱말 겹침은 대비책이라 거칠다: "전화와 홈페이지와 카카오톡 세 곳에서 같은 답" ↔ SFR-001 긴 요구 글 → 부분(비율 0.25~0.5)
check("낱말 겹침: SFR-001 발화는 누락이 아님(부분)", cov3["rows"][0]["cells"]["speech"]["status"], "부분")

# ── ⑤ 배점 가중 커버리지 · 알림 · 시간 ──────────────────────────────
print("⑤ 배점 가중 커버리지")
items = {i["id"]: i for i in cov["items"]}
check("기술 방안(30점): 요구사항 7개 중 SFR-001만 발화 충족 → 1/7", items["E2"]["cover"]["speech"], round(1 / 7, 2))
check("무게 근거: 발표 배점 열 없음 → 서류 배점", cov["weights"], "서류 배점(발표 배점 열 없음)")
check("알림 맨 위 = 배점 큰 항목부터(기술 방안 30 → 수행 계획 20 → …)", [a["item"] for a in cov["alerts"]][:3], ["E2", "E3", "E1"])
check("알림 종류", [a["type"] for a in cov["alerts"]][:2], ["일부만 말함", "발표에서 빠짐"])
check("배점 가중 발화 커버 = Σ배점×커버 ÷ Σ배점", cov["weighted"]["speech"],
      round(sum((i["weight"] or 0) * (i["cover"]["speech"] or 0) for i in cov["items"]) / 80, 3))
# 슬라이드 시간표: 기술 방안 장(3)을 10초만, 사업 이해도 장(2)에 150초
slides_report = [{"n": 1, "start": 0, "dur": 20}, {"n": 2, "start": 20, "dur": 150}, {"n": 3, "start": 170, "dur": 10},
                 {"n": 4, "start": 180, "dur": 30}, {"n": 5, "start": 210, "dur": 30}]
cov4 = coverage.build(project, sents, words, None, slides_report, 240.0, use_llm=False, warn=[])
it4 = {i["id"]: i for i in cov4["items"]}
check("슬라이드 시간: 장 제목에 항목 이름이 있으면 그 항목(02 기술 방안 → 10초, 03 수행 계획 → 30초, 04 기대 효과 → 30초)",
      (it4["E2"]["time_sec"], it4["E3"]["time_sec"], it4["E4"]["time_sec"]), (10.0, 30.0, 30.0))
check("시간 근거·쓸 수 있음", (cov4["time"]["basis"], cov4["time"]["usable"]), ("슬라이드", True))
check("기술 방안: 배점 37.5%인데 시간 4.5% → '배점에 비해 짧게' 알림",
      [a["type"] for a in cov4["alerts"] if a["item"] == "E2" and "배점에 비해" in a["type"]], ["배점에 비해 짧게"])
check("문장 기준 시간이면 시간 알림 안 냄", any("배점에 비해" in a["type"] for a in cov3["alerts"]), False)

# ── ⑥ 요건 경계 · 산술 ────────────────────────────────────────
print("⑥ 요건 경계·산술")
check("한도 읽기", [(b["frag"], b["op"]) for b in coverage.bounds_in("정답률 90% 이상, 3분 이내, 6개월 안에, 최대 20명")],
      [("90%", ">="), ("3분", "<="), ("6개월", "<="), ("20명", "<=")])
b90 = {"v": 90.0, "unit": "%", "op": ">="}
check("check_bound: 85% → 못 미침 / 90% → 여유 0 / 95% → 여유 있음",
      [coverage.check_bound(v, "%", b90)["status"] for v in (85.0, 90.0, 95.0)], ["못 미침", "여유 0", "여유 있음"])
check("check_bound: 단위 다르면 None", coverage.check_bound(90.0, "분", b90), None)
claims = [{"text": "5~6개월 전체 부서 확대, 운영 이관", "source": "제안서", "line": 1},
          {"text": "시범 운영 항목 중 정답률 85% 이상인 항목만 전체 부서로 확대합니다", "source": "발화", "t": 30.0},
          {"text": "정답률 90% 이상인 항목만 확대", "source": "슬라이드", "slide": 4},
          {"text": "평일 오후 평균 대기 시간을 7분에서 3분 안쪽으로 줄입니다", "source": "발화", "t": 40.0},
          {"text": "평일 오후 평균 대기 7분 이상 3분 이내", "source": "제안서", "line": 9},
          {"text": "지금은 평일 오후 평균 대기 시간이 7분입니다", "source": "발화", "t": 5.0}]
bc = coverage.boundary_checks(HANBIT_RFP, claims)
got = [(b["source"], b["said_frag"], b["status"]) for b in bc]
check("경계: 85% 이상 ↔ RFP 90% 이상 → 못 미침(맨 위)", got[0], ("발화", "85%", "못 미침"))
check("경계: 5~6개월 ↔ 6개월 안에 → 여유 0", ("제안서", "6개월", "여유 0") in got, True)
check("경계: RFP 기준을 옮겨 적음 → 기준 그대로", ("슬라이드", "90%", "기준 그대로") in got, True)
check("경계: 출발값 '7분에서'·현황 '7분 이상'·'지금은 … 7분'은 맞대지 않음", [g for g in got if g[1] in ("7분",)], [])
check("경계: 3분 안쪽 ↔ 3분 이내 → 기준 그대로", ("발화", "3분", "기준 그대로") in got, True)
check("RFP 쪽 한도는 문서체만('7분을 넘고'는 요구가 아님)", any(b["rfp_frag"] == "7분" for b in bc), False)
ar = coverage.arithmetic_in("하루 평균 1,200건의 전화가 들어오며, 그중 62%(약 744건)가 반복 문의이다.")
check("산술 비율 1,200 × 62% = 744 맞음", [(a["kind"], a["expected"], a["ok"]) for a in ar], [("비율", 744.0, True)])
ar = coverage.arithmetic_in("하루 1,200건 중 62%, 약 700건이 반복 문의입니다")
check("산술 비율 틀림(약 700 ≠ 744, ±5% 밖)", [(a["kind"], a["ok"]) for a in ar], [("비율", False)])
ar = coverage.arithmetic_in("하루 전화 상담 건수 1,200건 약 830건 (하루 370통 감소)")
check("산술 차이 1,200 − 830 = 370 맞음", [(a["kind"], a["ok"]) for a in ar], [("차이", True)])
ar = coverage.arithmetic_in("1,200건에서 900건으로, 하루 370통 감소")
check("산술 차이 틀림(300 ≠ 370)", [(a["kind"], a["expected"], a["ok"]) for a in ar], [("차이", 300.0, False)])
ar = coverage.arithmetic_in("대기 시간을 7분에서 3분으로 57% 단축합니다")
check("산술 변화율 (7−3)/7 = 57.1% 맞음", [(a["kind"], a["expected"], a["ok"]) for a in ar], [("변화율", 57.1, True)])
ar = coverage.arithmetic_in("상담사 2명 × 2시간 = 5시간")
check("산술 곱 2 × 2 = 4 ≠ 5", [(a["kind"], a["expected"], a["ok"]) for a in ar], [("곱", 4.0, False)])
check("산술: 숫자 두 개 이어 말한 것은 검사 안 함", coverage.arithmetic_in("1~2개월 질문 300개, 3~4개월 시범 운영"), [])
check("cov.arithmetic: 제안서 비율·차이 맞음 둘", sorted((a["kind"], a["ok"], a["source"]) for a in cov["arithmetic"]),
      [("비율", True, "제안서"), ("차이", True, "제안서"), ("차이", True, "슬라이드")] if any(
          a["source"] == "슬라이드" for a in cov["arithmetic"]) else [("비율", True, "제안서"), ("차이", True, "제안서")])

# ── ⑦ 4축 레지스트리 · 메시지 상태 ─────────────────────────────────
print("⑦ 레지스트리")
cross = crosscheck.check_numbers(sents, HANBIT_PROPOSAL, HANBIT_RFP, words=words)
judge = {"checks": [{"id": "M1", "text": MSGS[0]["text"], "pass": True, "quote": "세 곳에서 같은 답을 드립니다", "t": 10.0,
                     "rejected": "", "reason": ""},
                    {"id": "M2", "text": MSGS[1]["text"], "pass": False, "quote": "하루 삼백 통의 전화가 줄어듭니다", "t": 200.0,
                     "rejected": "메시지의 숫자(370통)를 말하지 않음 — 일부만 전달", "reason": ""},
                    {"id": "M3", "text": MSGS[2]["text"], "pass": False, "quote": "", "t": None, "rejected": "", "reason": "말하지 않음"}]}
reg = registry.build(project, sents, words, judge, cross)
m = {r["id"]: r for r in reg["messages"]}
check("상태: M1·M2 제안서 근거 → confirmed, M3 어디에도 없음 → missing",
      (m["M1"]["evidence_status"], m["M2"]["evidence_status"], m["M3"]["evidence_status"]), ("confirmed", "confirmed", "missing"))
check("상태: M4는 제안서·RFP·슬라이드에 다 있음 → 근거는 제안서가 먼저", (m["M4"]["evidence_status"], m["M4"]["evidence_basis"]),
      ("confirmed", "제안서"))
check("전달 칸: 전달·부분·누락·판정 안 함", [m[k]["speech"]["delivery"] for k in ("M1", "M2", "M3", "M4")],
      ["전달", "부분", "누락", None])
check("M1 발화 인용 확신값", m["M1"]["speech"]["prob"], 0.95)
n370 = m["M2"]["numbers"][0]
check("M2 숫자 370통: 제안서·슬라이드에 있음", (n370["frag"], n370["proposal"], n370["slides"]), ("370통", True, True))
check("M2 숫자: 발표에서는 '삼백 통'(다름) — 200초", [(s["said"], s["same"], s["t"]) for s in n370["speech"]][:1],
      [("삼백 통", False, 200.0)])
check("4축 채움: M1 = 제안서·슬라이드·발화(+RFP) 축", m["M1"]["axes"], {"rfp": True, "proposal": True, "slides": True, "speech": True})
kinds = {(f["axis"], f["kind"]) for f in reg["facts"]}
check("사실 종류", {("rfp", "score_item"), ("rfp", "requirement"), ("rfp", "bound"), ("proposal", "number"),
                  ("proposal", "promise"), ("slides", "number"), ("speech", "number")} <= kinds, True)
sp = [f for f in reg["facts"] if f["axis"] == "speech" and f["frag"] == "삼백 통"][0]
check("발화 숫자 사실: 시각·확신값·상태(숫자 대조 결과)", (sp["ref"]["t"], sp["ref"]["prob"], sp["status"] in ("다름", "판정 보류")),
      (200.0, 0.55, True))
check("슬라이드 숫자 상태: 제안서에 있는 370통 → 확인됨",
      [f["status"] for f in reg["facts"] if f["axis"] == "slides" and f["frag"] == "370통"], ["확인됨"])
check("요구사항 번호 펼치기", registry.expand_ids("SFR-002·003, PER-001~003"),
      ["SFR-002", "SFR-003", "PER-001", "PER-002", "PER-003"])
check("약속 문장(공용 함수)", [p["frag"] for p in registry.promises("세 곳에서 같은 답을 드립니다.\n일정표")], ["드립니다"])
check("발표 건이 비면 None", registry.build({}, sents), None)

# ── ⑧ 메시지 중요도(S7) ─────────────────────────────────────
print("⑧ 메시지 중요도")
mi = {x["id"]: x for x in cov["messages"]}
check("순위 칸·점수 구성", (sorted(mi) == ["M1", "M2", "M3", "M4"], set(mi["M1"]["parts"])),
      (True, {"points", "title", "summary", "repeat", "opening", "closing", "votes"}))
check("M1(기술 방안 30점과 가까움) 배점 몫 > M3(어디에도 없음)", mi["M1"]["parts"]["points"] > mi["M3"]["parts"]["points"], True)
check("M1은 첫 2분에 말함(10초) → opening", mi["M1"]["parts"]["opening"], 1.0)
check("점수 = 구성 합", all(abs(x["score"] - sum(x["parts"].values())) < 0.011 for x in cov["messages"]), True)
check("S5 나온 횟수가 있으면 더함", coverage.message_importance({"messages": [{"id": "M1", "text": "같은 답", "count": 4, "runs": 5}]},
                                                     [], {}, [], 100)[0]["parts"]["votes"], 0.8)

# ── ⑨ pipeline 연결 ───────────────────────────────────────
print("⑨ pipeline.analyze")
WORDS = [dict(w) for w in words]
orig_p = (P.A.transcribe, P.judge_all, P.llm.coach, P.habits.find, P.impressions.make, llm.call_llm)
P.A.transcribe = lambda *a, **k: [dict(w) for w in WORDS]
P.judge_all = lambda *a, **k: (judge, None, None)
P.llm.coach = lambda *a, **k: {"summary": "", "questions": [], "number_check": [], "expert_followup": [], "model": "가짜"}
P.habits.find = lambda *a, **k: {}
P.impressions.make = lambda *a, **k: []
try:
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d) / "tone.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=3", str(wav)], check=True)
        seen.clear()
        llm.call_llm = fake_cover
        rep = P.analyze(wav, {}, "시험", use_llm=True, log=lambda s: None, project=dict(project, id="t1"))
        check("LLM 켬: report.coverage·registry 칸", (rep["coverage"] is not None, rep["registry"] is not None), (True, True))
        check("LLM 켬: 추적 표 LLM(가짜) 호출", (rep["coverage"]["method"], len(seen) > 0), ("llm", True))
        check("timing에 coverage 칸", "coverage" in rep["timing"], True)
        check("coverage 칸 구성", sorted(rep["coverage"]), sorted(["version", "score_table", "req_source", "weights", "rows", "items",
                                                                "weighted", "alerts", "time", "messages", "boundaries",
                                                                "arithmetic", "method", "model", "map"]))  # map: 배점 지도(구현기록 196)
        check("registry 칸 구성", sorted(rep["registry"]), sorted(["version", "facts", "messages", "counts", "fill", "truncated",
                                                                "method"]))
        check("형식 번호는 그대로(다른 담당이 올림)", rep["schemaVersion"], P.SCHEMA_VERSION)
        import json
        check("리포트 JSON으로 저장 가능(서버가 json.dumps)", bool(json.dumps({k: rep[k] for k in ("coverage", "registry")},
                                                                     ensure_ascii=False)), True)
        llm.call_llm = boom
        rep = P.analyze(wav, {}, "시험", use_llm=False, log=lambda s: None, project=dict(project, id="t1"))
        check("LLM 끔: 낱말 겹침으로(LLM 안 부름)", rep["coverage"]["method"], "code")
        rep = P.analyze(wav, {}, "시험", use_llm=False, log=lambda s: None)
        check("발표 건 없음 → 두 칸 null, timing에 coverage 없음", (rep["coverage"], rep["registry"], "coverage" in rep["timing"]),
              (None, None, False))
        rep = P.analyze(wav, {}, "시험", use_llm=False, log=lambda s: None, project={"id": "t2", "messages": MSGS[:1],
                                                                                    "slides_text": SLIDES})
        check("RFP 없이 슬라이드만 → coverage null, registry는 있음", (rep["coverage"], rep["registry"] is not None), (None, True))
finally:
    P.A.transcribe, P.judge_all, P.llm.coach, P.habits.find, P.impressions.make, llm.call_llm = orig_p

# 지원 님 12/3(구현기록 217): 낱말이 겹쳐도 부정·조건 문장은 충족이 아니라 "확인 필요"
from analysis import coverage as CV  # noqa: E402
REQ = {"text": "개인정보를 암호화하여 저장할 것"}
cell = CV._code_cell("제안서", REQ, [{"text": "개인정보 암호화 의무를 지키지 않는다", "line": 3}])
check("부정 문장 → 확인 필요(낱말 겹침)", (cell["status"], cell["judged"]), ("확인 필요", "충족"))
cell = CV._cell("제안서", [{"text": "개인정보 암호화 의무를 지키지 않는다", "line": 3}], "충족", 1, "암호화 의무를 지키지 않는다", "llm",
                req_text=REQ["text"])
check("부정 문장 → 확인 필요(LLM 충족도)", cell["status"], "확인 필요")
check("조건으로 범위를 좁힘 → 확인 필요", CV._needs_check(REQ["text"], "장애가 발생한 경우에만 암호화합니다") is not None, True)
check("긍정 문장은 그대로", CV._code_cell("제안서", REQ, [{"text": "모든 개인정보는 암호화하여 저장합니다", "line": 1}])["status"], "충족")
check("금지 요구사항엔 '하지 않습니다'가 근거", CV._needs_check("외부로 개인정보를 전송하지 말 것", "개인정보를 외부로 전송하지 않습니다"), None)
check("평범한 '~면' 설명은 조건 아님", CV._needs_check("근거 문서를 바꿀 수 있을 것", "안내문이 바뀌면 다음 날부터 답이 바뀝니다"), None)
got = CV._map_cell([{"id": "R1", "cells": {"proposal": {"status": "확인 필요", "quote": "지키지 않는다"}}}], "proposal")
check("배점 지도 칸: 확인 필요(없음과 구분)", (got["status"], got["cover"]), ("확인 필요", 0.0))
check("LLM은 확인 필요를 못 고름(코드만 붙임)", CV.COVER_SCHEMA["properties"]["cells"]["items"]["properties"]["status"]["enum"],
      ["충족", "부분", "누락"])

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
