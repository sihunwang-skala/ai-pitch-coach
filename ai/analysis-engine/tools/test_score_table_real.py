"""배점표 읽기 보강 시험 — 실제 공개 RFP 4가지 표 모양을 흉내 낸 짧은 가짜 표 (구현기록 195)

왜: 실제 공개 RFP 4건에서 배점표를 쓸 수 있게 읽은 것이 0/4였다(06 docs/배점표읽기_실제RFP_1202.md). 규칙 보강(구역 읽기·칸 위치
    읽기)과 LLM 표 추출 + 코드 검증을 더했다. 실제 RFP 글은 저장소에 넣지 않고, 모양만 흉내 낸 가상 항목 이름·숫자로 시험한다
무엇을:
  ① 구역 꼴(세로 글자 구역 이름 + "(10)"·"(90)" 구역 배점 + Ÿ 줄 + 등급 구간 줄 + 감점 줄 + 끊긴 총점 "1 00점")
  ② 소계 꼴(띄어 뽑힌 머리글, 머리글 바로 아래 "계 100", 하위 구역 "전략 및 / 방안(30)", 여러 줄 설명 끝·따로 떨어진 배점,
     "소 계", 입찰가격 구역) → 항목 종류(정량·정성·가격)
  ③ 부문 배점 꼴(배점이 이름 앞·큰 부문에만, 표 앞 본문의 "입찰가격 20점·기술능력 80점"): 한 쪽 안이면 규칙으로 읽음,
     쪽을 넘고 부문 이름이 섞이면 규칙은 믿지 않음(fail-closed), 배점 앞 세부 항목이 여럿이면 믿지 않음
  ④ 칸 맞춘 두 열 꼴(머리글 "배점 / 평가항목 평가내용 / 서류 발표" 세 줄, 큰 항목 이름은 맨 왼쪽 칸, 배점은 설명 줄 사이)
  ⑤ 잘못 믿지 않기: 구역 소계가 틀린 표, 배점 줄이 이름과 멀리 떨어진 칸 맞춘 표
  ⑥ LLM 경로(가짜 call_llm): 맞는 답 → 믿음(source LLM) / 큰 항목 배점을 세부 항목에 옮겨 적은 답·원문에 없는 이름·원문에 없는
     숫자·본문의 "80+20"을 표로 읽은 답·합계 틀림 → 믿지 않음 / LLM 오류 → 오류 없이 규칙 결과
입력: 이 파일 안의 가짜 글(가상 항목 이름·숫자, 실제 기관 자료 아님). 실제 LLM 없음
사용: .venv/bin/python tools/test_score_table_real.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import llm, strategy  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


def pts(tab):
    return [(i["name"], i["points_doc"], i["points_pres"]) for i in tab["items"] if i.get("leaf", True)]


# ── ① 구역 꼴 ──────────────────────────────────────────────
print("① 구역 꼴 (세로 글자 + 구역 배점 + 끊긴 총점)")
SECTION = """[별표 2]
가상 평가항목 및 배점한도
평가 항목의 구분 세부 평가항목 및 평가 방법 배점 근거
기
술
평
가
정
량
평
가
(10)
납품실적
최근 2년간
유사 납품
실적
3건 이상 10점
10점 증빙서류
2건 이상 ~ 3건 미만 8점
1건 이상 ~ 2건 미만 6점
정
성
평
가
(90)
수행전략 Ÿ 목표 이해 및 추진 전략의 타당성 30점
기술
방안
Ÿ 핵심 기능 구현 방안의 구체성 25점
Ÿ 연계 구조의 적정성 20점
운영지원 Ÿ 교육 및 하자보수 계획 15점
감점부분
Ÿ 제안서에 상호 표기(상호를 알 수 있는 그
림 등) -2점
총 계 1 00점
※ 평균 85점 이상인 업체만 기술적격"""
tab = strategy.score_table(SECTION)
check("구역 꼴: 항목·배점", pts(tab), [("납품실적", 10.0, None), ("목표 이해 및 추진 전략의 타당성", 30.0, None),
                                ("핵심 기능 구현 방안의 구체성", 25.0, None), ("연계 구조의 적정성", 20.0, None),
                                ("교육 및 하자보수 계획", 15.0, None)])
check("구역 꼴: 끊긴 총점 1 00 → 100, 합계 맞음, 믿음, 구역 읽기",
      (tab["total_doc"], tab["sum_doc"], tab["sum_ok"], tab["trust"], tab["reader"]), (100.0, 100.0, True, True, "구역"))
check("구역 꼴: 종류(정량·정성)", [i["kind"] for i in tab["items"]], ["정량", "정성", "정성", "정성", "정성"])
check("구역 꼴: 구역 둘 다 합 맞음", [(s["name"], s["points"], s["ok"]) for s in tab["sections"]],
      [("정량평가", 10.0, True), ("정성평가", 90.0, True)])
check("구역 꼴: 감점(-2점)은 항목 아님", any("상호" in i["name"] for i in tab["items"]), False)
check("구역 꼴: 항목마다 verified", all(i["verified"] for i in tab["items"]), True)

# ── ② 소계 꼴 ──────────────────────────────────────────────
print("② 소계 꼴 (하위 구역 + 여러 줄 설명 + 입찰가격)")
SUBTOTAL = """< 가상 제안서 평가 항목 및 배점표 >
구   분 평    가    항    목 배점 비고
계 100
기
술
평
가
(85)
정량적
평  가
(15)
소   계 15
인력현황 보유 인력 현황 5
재무상태 신용 등급에 의한 재무상태 6
납품이력 최근 2년간 유사 납품 이력 4
정성적
평  가
(70)
소   계 70
전략 및
방안(30)
핵심전략
제시된 추진 전략의 타당성 12
목표 달성을 위한 단계별
실행 계획의 구체성 및 현실성
18
운영 및
지원(40)
장애대응
장애 발생 시 서비스 복구 절차와
- 예 : 목표 복구 시간 4시간 이내
25
교육 방안의 적정성 및 사용자 지원 계획 15
입찰가격(15)   가격 평점산식에 의한 평가 15

- -12
□ 정량적 평가항목 세부기준"""
tab = strategy.score_table(SUBTOTAL)
check("소계 꼴: 항목 배점", [i["points_doc"] for i in tab["items"]], [5.0, 6.0, 4.0, 12.0, 18.0, 25.0, 15.0, 15.0])
check("소계 꼴: 이름 칸 조각 이름·여러 줄 설명 첫 줄 이름", [tab["items"][k]["name"] for k in (3, 4, 5)],
      ["핵심전략", "목표 달성을 위한 단계별", "장애대응"])
check("소계 꼴: 종류", [i["kind"] for i in tab["items"]], ["정량"] * 3 + ["정성"] * 4 + ["가격"])
check("소계 꼴: 부모 = 가장 안쪽 구역", [i["parent"] for i in tab["items"]][2:6],
      ["정량적 평가", "전략 및 방안", "전략 및 방안", "운영 및 지원"])
check("소계 꼴: 총점 100(머리글 아래 계)·믿음", (tab["total_doc"], tab["sum_ok"], tab["trust"]), (100.0, True, True))
check("소계 꼴: 구역 6개 모두 맞음(소계 줄 포함)", [(s["name"], s["ok"]) for s in tab["sections"]],
      [("기술평가", True), ("정량적 평가", True), ("정성적 평가", True), ("전략 및 방안", True), ("운영 및 지원", True),
       ("입찰가격", True)])

# ── ③ 부문 배점 꼴: 규칙은 믿지 않음 ─────────────────────────────
print("③ 부문 배점 꼴 (이름 앞 배점·큰 부문에만 배점)")
SECTOR = """3. 제안서 평가
(1) 입찰가격평가 : 20점
(2) 기술능력평가 : 80점
< 가상 기술능력 평가기준 >
평가부문 배점 평가항목 평가요소
일반
부문
정량
지표
6 재무 건전성주1) ㆍ신용등급으로 평가
4 유사 실적주2) ㆍ최근 실적 합산금액
수행
전략
40
과업 이해 ㆍ과업 목표에 대한 이해도
수행 방안 ㆍ단계별 수행 방안의 타당성
품질
관리
30
품질 계획 ㆍ산출물 품질 관리 방안
일정 관리 ㆍ일정 산정의 적정성
보안
지원
20
정보 보호 ㆍ자료 보호 대책
합계 100
- 30 -"""
tab = strategy.score_table(SECTOR)
check("부문 꼴(한 쪽 안): 이름 앞 배점 + 부문 배점을 맞게 읽음", [(i["name"], i["points_doc"], i["kind"]) for i in tab["items"]],
      [("재무 건전성", 6.0, "정량"), ("유사 실적", 4.0, "정량"), ("수행 전략", 40.0, None), ("품질 관리", 30.0, None),
       ("보안 지원", 20.0, None)])
check("부문 꼴: 합계 100·믿음(본문의 입찰가격 20·기술능력 80은 항목 아님)",
      (tab["total_doc"], tab["trust"], any(i["name"].startswith(("입찰가격", "기술능력")) for i in tab["items"])), (100.0, True, False))
# 쪽을 넘는 부문 꼴: 부문 이름이 한 줄에 섞이고("지표 40 과업 이해 …") 표 가운데에 주석·다른 표가 끼어 있음 → 규칙은 믿지 않음
MESSY = """3. 제안서 평가
(1) 입찰가격평가 : 20점
(2) 기술능력평가 : 80점
< 가상 기술능력 평가기준 >
평가부문 배점 평가항목 평가요소
일반
부문
정량
지표
6 재무 건전성주1) ㆍ신용등급으로 평가
4 유사 실적주2) ㆍ최근 실적 합산금액
수행
및
정성
지표 40 과업 이해 ㆍ과업 목표에 대한 이해도수행 전략 ㆍ단계별 수행 방안의 타당성

- 25 -
※ 가상 평가 지침 참고
주1) 재무 건전성 평가방법
신용평가등급 평점
AAA 배점의 100%
평가부문 배점 평가항목 평가요소
품질
관리
30
품질 계획 ㆍ산출물 품질 관리 방안
일정 관리 ㆍ일정 산정의 적정성
보안
지원
20
정보 보호 ㆍ자료 보호 대책
합계 100
- 26 -"""
tab = strategy.score_table(MESSY)
check("쪽을 넘는 부문 꼴: 규칙으로는 믿지 않음(fail-closed)", tab["trust"], False)
DOUBT = """평가부문 배점 평가항목 평가요소
과업 이해 ㆍ과업 목표에 대한 이해도
수행 방안 ㆍ단계별 수행 방안의 타당성
40
품질 계획 ㆍ산출물 품질 관리 방안
일정 관리 ㆍ일정 산정의 적정성
35
정보 보호 ㆍ자료 보호 대책
자료 관리 ㆍ자료 반출 통제
25
합계 100"""
tab = strategy.score_table(DOUBT)
check("배점 줄 앞에 '이름 ㆍ설명' 줄이 여럿(어느 이름 배점인지 모름) → 합계가 맞아도 믿지 않음", tab["trust"], False)

# ── ④ 칸 맞춘 두 열 꼴 ──────────────────────────────────────
print("④ 칸 맞춘 두 열 꼴 (머리글 세 줄, 배점이 설명 줄 사이)")
LAYOUT = """참고 2      가상 선정 평가 기준
□ 평가 기준
                                                          배점
      평가항목                          평가내용
                                                         서류 발표
         조직 역량      · 전담 조직 구성의 적절성
                    · 유사 사업 수행 경험
수행
 역량                · 참여 인력의 전문성                     40   20
                    · 역할 분담의 명확성
         목표 정합성    · 사업 목표 설정의 명확성
추진                 · 목표와 내용 간 정합성
계획
                                                         25   30
                    · 단계별 추진 일정의 현실성
교육     과정 우수성   · 교육 내용의 체계성
과정                · 대상 특성을 반영한 차별성                20   35
                    · 교수 방식의 혁신성
                    · 성과 공유 체계
확산
         성과 확산      · 우수 사례 확산 계획             15   15
                    · 지속 운영 방안
                          합계                          100 100

                              - 31 -"""
tab = strategy.score_table(LAYOUT)
check("칸 맞춘 꼴: 큰 항목·서류·발표", pts(tab), [("수행 역량", 40.0, 20.0), ("추진 계획", 25.0, 30.0),
                                        ("교육 과정", 20.0, 35.0), ("확산", 15.0, 15.0)])
check("칸 맞춘 꼴: 두 열·총점 100/100·믿음·칸 위치 읽기",
      (tab["columns"], tab["total_doc"], tab["total_pres"], tab["trust"], tab["reader"]), (2, 100.0, 100.0, True, "칸 위치"))

# ── ⑤ 잘못 믿지 않기 ───────────────────────────────────────
print("⑤ 잘못 믿지 않기")
BAD_SUB = SUBTOTAL.replace("제시된 추진 전략의 타당성 12", "제시된 추진 전략의 타당성 13").replace(
    "교육 방안의 적정성 및 사용자 지원 계획 15", "교육 방안의 적정성 및 사용자 지원 계획 14")
tab = strategy.score_table(BAD_SUB)
check("구역 소계가 틀린 표(13+18≠30, 25+14≠40 — 전체 합은 100으로 맞음)는 믿지 않음", tab["trust"], False)
FAR = LAYOUT.replace("                    · 역할 분담의 명확성", "                    · 역할 분담의 명확성\n" +
                     "\n".join(f"                    · 가상 설명 {k}" for k in "가나다라마바"))
FAR = FAR.replace(" 역량                · 참여 인력의 전문성                     40   20",
                  " 역량                · 참여 인력의 전문성").replace(
    "                    · 가상 설명 바", "                    · 가상 설명 바                     40   20")
tab = strategy.score_table(FAR)
check("배점 줄이 이름 묶음과 멀리(4줄 넘게) 떨어진 칸 맞춘 표는 믿지 않음", tab["trust"], False)
SHORT2 = """가상 평가 항목 배점
구분 평가항목 배점
기술
평가
(80)
기술 방안 Ÿ 기능 구현 방안 80점
가격 Ÿ 입찰 가격 20점
총 계 100점"""
tab = strategy.score_table(SHORT2)
check("항목이 둘뿐인 표(80+20)는 규칙 보강으로 믿지 않음(MIN_LEAVES_EXTRA)", tab["reader"] != "구역" or not tab["trust"], True)

# ── ⑥ LLM 경로 (가짜 call_llm) ──────────────────────────────
print("⑥ LLM 표 추출 + 코드 검증 (가짜 call_llm)")
real_call = llm.call_llm
seen = []


def fake(answer):
    def f(system, user, schema, **kw):
        seen.append({"system": system, "user": user, "schema": schema, "kw": kw})
        if isinstance(answer, Exception):
            raise answer
        return answer
    return f


def it(name, d, parent="", kind="정성", p=0, quote=""):
    return {"name": name, "parent": parent, "kind": kind, "points_doc": d, "points_pres": p, "quote": quote or name}


GOOD = {"items": [it("재무 건전성", 6, "일반 부문 정량 지표", "정량"), it("유사 실적", 4, "일반 부문 정량 지표", "정량"),
                  it("수행 전략", 40, quote="지표 40 과업 이해"), it("품질 관리", 30), it("보안 지원", 20)],
        "total_doc": 100, "total_pres": 0}
try:
    llm.call_llm = fake(GOOD)
    warn = []
    tab = strategy.score_table(MESSY, llm_fallback=True, warn=warn)
    check("LLM 맞는 답 → 믿음, source LLM", (tab["trust"], tab["source"], tab["reader"], tab["sum_doc"], tab["total_doc"]),
          (True, "LLM", "LLM", 100.0, 100.0))
    check("LLM 맞는 답: 항목·종류", [(i["name"], i["points_doc"], i["kind"]) for i in tab["items"]],
          [("재무 건전성", 6.0, "정량"), ("유사 실적", 4.0, "정량"), ("수행 전략", 40.0, "정성"), ("품질 관리", 30.0, "정성"),
           ("보안 지원", 20.0, "정성")])
    check("LLM 호출: 온도 0·JSON 스키마·배점표 구역만(본문의 입찰가격평가 줄은 안 보냄)",
          (seen[-1]["kw"].get("temperature"), seen[-1]["schema"] is strategy.LLM_TABLE_SCHEMA,
           "평가부문 배점" in seen[-1]["user"], "입찰가격평가 : 20점" in seen[-1]["user"]), (0, True, True, False))
    check("LLM 기본 꺼짐: llm_fallback 없이 부르면 LLM 안 부름", (strategy.score_table(MESSY)["source"] != "LLM", len(seen)),
          (True, 1))

    COPY = {"items": [it("일반 부문", 10, "", "정량"), it("재무 건전성", 6, "일반 부문", "정량"), it("유사 실적", 4, "일반 부문", "정량"),
                      it("수행 전략", 40, quote="지표 40 과업 이해"), it("과업 이해", 40, "수행 전략"),
                      it("수행 전략 방안", 40, "수행 전략", quote="수행 전략 ㆍ단계별"),
                      it("품질 관리", 30), it("보안 지원", 20)], "total_doc": 100, "total_pres": 0}
    cases = [
        ("큰 항목 배점을 세부 항목에 옮겨 적음(40 → 과업 이해·수행 방안)", COPY),
        ("원문에 없는 이름", {**GOOD, "items": GOOD["items"][:4] + [it("고객 만족", 20)]}),
        ("원문에 없는 숫자(보안 지원 25, 총점 105)", {**GOOD, "items": GOOD["items"][:4] + [it("보안 지원", 25)], "total_doc": 105}),
        ("이름 근처에 없는 숫자(품질 관리 30 ↔ 보안 지원 20 바꿈)",
         {**GOOD, "items": GOOD["items"][:3] + [it("품질 관리", 20), it("보안 지원", 30)]}),
        ("합계 ≠ 총점", {**GOOD, "total_doc": 90}),
        ("본문의 입찰가격 20·기술능력 80을 표로 읽음", {"items": [it("입찰가격평가", 20, "", "가격"), it("기술능력평가", 80)],
                                            "total_doc": 100, "total_pres": 0}),
        ("항목 없음", {"items": [], "total_doc": 0, "total_pres": 0}),
    ]
    for label, ans in cases:
        llm.call_llm = fake(ans)
        tab = strategy.score_table(MESSY, llm_fallback=True)
        check(f"LLM 탈락: {label} → 믿지 않음 + 경고", (tab["trust"], tab["source"] == "LLM",
                                                any("LLM 표 읽기도" in w for w in tab["warnings"])), (False, False, True))
    llm.call_llm = fake(ConnectionError("LLM 꺼짐"))
    tab = strategy.score_table(MESSY, llm_fallback=True)
    check("LLM 꺼짐 → 오류 없이 규칙 결과(믿지 않음) + 경고", (tab["trust"], tab["reader"],
                                                 any("LLM 호출 실패" in w for w in tab["warnings"])), (False, "줄", True))
    seen.clear()
    llm.call_llm = fake(GOOD)
    tab = strategy.score_table(SECTION, llm_fallback=True)
    check("규칙이 믿으면 LLM을 부르지 않음", (tab["reader"], len(seen)), ("구역", 0))
    # 규칙(칸 위치 읽기)이 못 믿는 두 열 표: 배점 없는 맨 왼쪽 칸 줄("비고")이 끼어 이름 묶음이 남음 → LLM 경로로
    LAYOUT_X = LAYOUT.replace("                    · 지속 운영 방안", "                    · 지속 운영 방안\n비고       · 세부 기준은 별도 안내")
    check("두 열 표에 배점 없는 이름 칸이 끼면 규칙은 믿지 않음", strategy.score_table(LAYOUT_X)["trust"], False)
    LAYOUT_GOOD = {"items": [it("수행 역량", 40, p=20), it("추진 계획", 25, p=30), it("교육 과정", 20, p=35), it("확산", 15, p=15)],
                   "total_doc": 100, "total_pres": 100}
    llm.call_llm = fake(LAYOUT_GOOD)
    tab = strategy.score_table(LAYOUT_X, llm_fallback=True)
    check("LLM 두 열 답: 서류·발표 열 합계 모두 맞아야 믿음", (tab["trust"], tab["columns"], tab["total_pres"]), (True, 2, 100.0))
    llm.call_llm = fake({**LAYOUT_GOOD, "total_pres": 90})
    tab = strategy.score_table(LAYOUT_X, llm_fallback=True)
    check("LLM 두 열 답: 발표 합계 틀리면 믿지 않음", tab["trust"], False)
    # 지원 님 #216 리뷰 P1(구현기록 203): 서류·발표를 뒤바꾼 답 — 값은 줄에 있고 열 합계도 100/100으로 같지만 원문 순서와 다르면 믿지 않음
    FLIP = {"items": [it("수행 역량", 20, p=40), it("추진 계획", 30, p=25), it("교육 과정", 35, p=20), it("확산", 15, p=15)],
            "total_doc": 100, "total_pres": 100}
    llm.call_llm = fake(FLIP)
    tab = strategy.score_table(LAYOUT_X, llm_fallback=True)
    check("LLM 두 열 답: 서류·발표 열을 뒤바꾸면 믿지 않음", (tab["trust"], any("열이 원문 순서와 다름" in w for w in tab["warnings"])),
          (False, True))
    # 지원 님 재리뷰 P1(구현기록 204): 머리글이 "발표 → 서류"인 표 — 원문 순서에 맞는 답(서류 40/발표 20 …)은 믿고, 거꾸로 낸 답은 믿지 않음
    PRES_FIRST = """평가 항목 및 배점 (기술 100점)
비고 세부 기준 별도
평가항목        발표 배점   서류 배점
서비스 운영      20    40
품질 관리        30    10
정보 보안        50    50
합계            100   100"""
    # LLM 길만 보려고 규칙 읽기(줄·구역·칸 위치)를 이 시험 동안 "못 믿음"으로 막는다
    real_line, real_extra = strategy._line_table, strategy._extra_rules
    strategy._line_table = lambda text: {**real_line(text), "trust": False}
    strategy._extra_rules = lambda *a, **k: (None, real_extra(*a, **k)[1])
    try:
        for label, ans, want in (
                ("원문 순서에 맞는 답 → 믿음", {"items": [it("서비스 운영", 40, p=20), it("품질 관리", 10, p=30), it("정보 보안", 50, p=50)],
                                           "total_doc": 100, "total_pres": 100}, True),
                ("서류·발표를 거꾸로 낸 답 → 믿지 않음", {"items": [it("서비스 운영", 20, p=40), it("품질 관리", 30, p=10),
                                                         it("정보 보안", 50, p=50)], "total_doc": 100, "total_pres": 100}, False)):
            llm.call_llm = fake(ans)
            tab = strategy.score_table(PRES_FIRST, llm_fallback=True)
            check(f"발표가 앞인 머리글(LLM 길): {label}", tab["trust"], want)
        llm.call_llm = fake({"items": [it("서비스 운영", 40, p=20), it("품질 관리", 10, p=30), it("정보 보안", 50, p=50)],
                             "total_doc": 100, "total_pres": 100})
        tab = strategy.score_table(PRES_FIRST.replace("평가항목        발표 배점   서류 배점\n", "평가항목        배점\n"), llm_fallback=True)
        check("머리글에 서류·발표가 없으면 열 순서를 몰라 믿지 않음(LLM 길)", (tab["trust"], any("열 순서" in w for w in tab["warnings"])),
              (False, True))
    finally:
        strategy._line_table, strategy._extra_rules = real_line, real_extra
    rule = strategy.score_table(PRES_FIRST)
    check("발표가 앞인 머리글: 규칙 읽기도 열을 바꿔 읽음(서류 40·10·50)", [(i["points_doc"], i["points_pres"]) for i in rule["items"]],
          [(40.0, 20.0), (10.0, 30.0), (50.0, 50.0)])
finally:
    llm.call_llm = real_call

print()
print("실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
