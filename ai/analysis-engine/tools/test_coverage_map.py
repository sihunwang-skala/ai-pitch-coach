"""배점 지도 시험 — 리허설 전 API(POST /api/projects/{pid}/coverage)와 리포트 coverage.map (구현기록 196)

무엇을:
  ① API 응답 모양: {trust, basis, time_basis, items[], evidence_points, warnings}, 항목 칸 이름, 칸 상태 값(충족·부분·누락·null), ref 위치
  ② 리허설 전(발화 없음): cells.speech·spoken_sec null, evidence_points null
  ③ 예상 시간 = 항목에 이어진 스크립트 글자(공백 뺌) ÷ 5 올림 — 백엔드 ScriptAssembler와 같은 식(결정기록 42), 장 표시 스크립트로 정확한 값
  ④ 자료 하나가 빠지면 그 칸만 null(스크립트 없음 → script null·expected_sec null, 제안서 없음 → proposal null)
  ⑤ 발표 건 저장 안 함(파일 그대로), LLM 안 부름(call_llm을 터지는 대역으로 바꿔도 200)
  ⑥ 404(없는 발표 건)·400(RFP·배점표 없음)
  ⑦ 리포트 경로(coverage.build에 전사 문장): map이 API와 같은 칸 + speech 칸 채워짐 + evidence_points
  ⑧ evidence_points 계산: 정성 가중(부분 ½), 유형 없거나 배점표 못 믿으면 가중 없음(항목 수), 발화 없으면 null
  ⑨ 배점표를 못 믿으면(trust False) 배점·배점 비율·시간 플래그 null + 경고(fail-closed)
  ⑩ 한빛시 제안서 맨 위에 "예시 세트 전용" 같은 줄이 붙어도 칸 상태 그대로(다른 PR에서 추가 중인 줄)
입력: 가상 한빛시 예시(web/samples/hanbit_rfp·proposal·script.txt — 실제 기관 자료 아님). LLM은 막는다(닫힌 포트 + 터지는 대역)
사용: .venv/bin/python tools/test_coverage_map.py
"""
import math
import os
import sys
import tempfile
from pathlib import Path

# LLM 주소를 닫힌 포트로 — 혹시 진짜로 부르면 실패하게 (run_tests.sh와 같은 이유)
os.environ.setdefault("LLM_BASE_URL", "http://127.0.0.1:9")
os.environ.setdefault("OPENAI_BASE_URL", "http://127.0.0.1:9")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
import server  # noqa: E402
from analysis import coverage, llm  # noqa: E402

c = TestClient(server.app)
fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


rd = lambda f: (ROOT / "web" / "samples" / f).read_text()  # noqa: E731
RFP, PROPOSAL, SCRIPT = rd("hanbit_rfp.txt"), rd("hanbit_proposal.txt"), rd("hanbit_script.txt")
TOP = {"trust", "basis", "time_basis", "items", "evidence_points", "warnings"}
ITEM = {"id", "name", "kind", "points", "points_share", "cells", "expected_sec", "spoken_sec", "time_share", "time_flag", "text"}
COLS = {"proposal", "slides", "script", "speech"}
called = []


def boom(*a, **k):
    called.append(1)
    raise RuntimeError("LLM을 부르면 안 됨")


orig = server.PROJECTS, server.ENGINE_TOKEN, llm.call_llm
try:
    with tempfile.TemporaryDirectory() as d:
        server.PROJECTS = Path(d)
        server.ENGINE_TOKEN = ""
        llm.call_llm = boom

        # ── ① ② ⑤ API 응답 모양 · 발화 없음 · 저장 안 함 · LLM 안 부름 ─────────────
        print("① API 응답 모양")
        pid = c.post("/api/projects", json={"title": "한빛시", "rfp_text": RFP, "proposal_text": PROPOSAL,
                                            "script_text": SCRIPT}).json()["id"]
        before = (Path(d) / f"{pid}.json").read_bytes()
        r = c.post(f"/api/projects/{pid}/coverage")
        check("200", r.status_code, 200)
        m = r.json()
        check("맨 위 칸", set(m), TOP)
        check("배점표 믿음(한빛시 줄 안 배점 7개)", (m["trust"], len(m["items"])), (True, 7))
        check("항목 칸", all(set(i) == ITEM for i in m["items"]), True)
        check("칸 4개", all(set(i["cells"]) == COLS for i in m["items"]), True)
        sts = {(i["cells"][k] or {}).get("status") for i in m["items"] for k in COLS}
        check("칸 상태 값은 충족·부분·누락·null만", sts <= {"충족", "부분", "누락", None}, True)
        check("슬라이드 없음 → slides 칸 모두 null", {i["cells"]["slides"] is None for i in m["items"]}, {True})
        refs_ok = all((cell["ref"] is None) == (cell["status"] == "누락") for i in m["items"] for cell in i["cells"].values() if cell)
        check("충족·부분은 ref 있음, 누락은 ref null", refs_ok, True)
        prop_ref = next(i["cells"]["proposal"]["ref"] for i in m["items"] if i["cells"]["proposal"]["status"] == "충족")
        check("제안서 ref에 줄 번호·인용", (isinstance(prop_ref.get("line"), int), bool(prop_ref["quote"])), (True, True))
        check("배점 비율 합 1", round(sum(i["points_share"] for i in m["items"]), 2), 1.0)
        check("text: 항목 이름·배점으로 시작", m["items"][0]["text"].startswith("서비스 채널(15점) — "), True)
        print("② 발화 없음")
        check("speech 칸 모두 null", {i["cells"]["speech"] is None for i in m["items"]}, {True})
        check("spoken_sec 모두 null", {i["spoken_sec"] for i in m["items"]}, {None})
        check("evidence_points null", m["evidence_points"], None)
        check("시간 근거 = 스크립트 예상", m["time_basis"], "스크립트 예상")
        print("⑤ 저장 안 함 · LLM 안 부름")
        check("발표 건 파일 그대로", (Path(d) / f"{pid}.json").read_bytes() == before, True)
        check("LLM 호출 0번", len(called), 0)
        e5 = next(i for i in m["items"] if i["name"] == "운영 시간")
        check("빠진 항목 text(운영 시간: 제안서·스크립트에 없음)", e5["text"].split(",")[0], "운영 시간(10점) — 제안서·스크립트에 없음")

        # ── ③ 예상 시간 = 글자 ÷ 5 올림 ───────────────────────────────
        print("③ 예상 시간")
        check("공백 뺀 글자 수", coverage._nchars("가나 다\n라마 바"), 6)
        pr = server.load_project(pid)
        basis = coverage._core(pr, None, None, None, False, [], None)
        chars, _, total = coverage.script_items(basis["leaf"], basis["rows"], pr, basis["ctx"])
        check("expected_sec = ceil(항목 글자 ÷ 5)", [i["expected_sec"] for i in m["items"]],
              [math.ceil(chars.get(i["id"], 0) / 5) for i in m["items"]])
        check("이어진 글자 ≤ 전체 스크립트 글자", sum(chars.values()) <= total, True)
        # 장 표시 스크립트: 장 제목에 항목 이름이 있으면 그 장 대사 전체가 그 항목 — 글자 수를 정확히 안다
        slides = "[슬라이드 1]\n01 개인정보 보호\n전산실 안에서만 처리\n[슬라이드 2]\n02 운영 시간\n24시간 365일 운영"
        scr = "[슬라이드 1]\n개인정보는 전산실 밖으로 보내지 않습니다.\n[슬라이드 2]\n밤에도 주말에도 / 답합니다."
        pid3 = c.post("/api/projects", json={"title": "장 표시", "rfp_text": RFP, "slides_text": slides,
                                             "script_text": scr}).json()["id"]
        m3 = {i["name"]: i for i in c.post(f"/api/projects/{pid3}/coverage").json()["items"]}
        # 1장 대사 "개인정보는전산실밖으로보내지않습니다." 19자 → 4초, 2장 "밤에도주말에도답합니다."("/" 지움) 12자 → 3초
        check("장 표시 스크립트 예상 시간(개인정보 19자 → 4초, 운영 시간 12자 → 3초)",
              (m3["개인정보 보호"]["expected_sec"], m3["운영 시간"]["expected_sec"]), (4, 3))
        check("장 표시: 슬라이드 칸이 생기고 ref에 장 번호", (m3["개인정보 보호"]["cells"]["slides"] or {}).get("ref", {}).get("slide"), 1)

        # ── ④ 자료 하나 빠지면 그 칸 null ───────────────────────────────
        print("④ 자료 빠짐")
        p_ns = c.post("/api/projects", json={"title": "스크립트 없음", "rfp_text": RFP, "proposal_text": PROPOSAL}).json()["id"]
        m_ns = c.post(f"/api/projects/{p_ns}/coverage").json()
        check("스크립트 없음 → script 칸·expected_sec·time_basis null",
              ({i["cells"]["script"] is None for i in m_ns["items"]}, {i["expected_sec"] for i in m_ns["items"]}, m_ns["time_basis"]),
              ({True}, {None}, None))
        check("스크립트 없음 → 제안서 칸은 그대로 있음", all(i["cells"]["proposal"] for i in m_ns["items"]), True)
        p_np = c.post("/api/projects", json={"title": "제안서 없음", "rfp_text": RFP, "script_text": SCRIPT}).json()["id"]
        m_np = c.post(f"/api/projects/{p_np}/coverage").json()
        check("제안서 없음 → proposal 칸 null, script 칸 있음",
              ({i["cells"]["proposal"] is None for i in m_np["items"]}, all(i["cells"]["script"] for i in m_np["items"])),
              ({True}, True))

        # ── ⑥ 404 · 400 ──────────────────────────────────────────
        print("⑥ 404 · 400")
        check("없는 발표 건 404", c.post("/api/projects/zzzz0000/coverage").status_code, 404)
        p_nr = c.post("/api/projects", json={"title": "RFP 없음", "proposal_text": PROPOSAL}).json()["id"]
        r400 = c.post(f"/api/projects/{p_nr}/coverage")
        check("RFP·배점표 없음 400", (r400.status_code, r400.json()["detail"]), (400, "RFP(또는 배점표)를 먼저 넣으세요"))
        p_si = c.post("/api/projects", json={"title": "배점표만", "proposal_text": PROPOSAL,
                                             "score_items": "개인정보 보호 | 20\n운영 시간 | 10"}).json()["id"]
        check("RFP 없어도 사람이 넣은 배점표가 있으면 200", c.post(f"/api/projects/{p_si}/coverage").status_code, 200)

        # ── ⑦ 리포트 경로: 발화 칸 채워짐 ──────────────────────────────
        print("⑦ 리포트 경로")
        # 전사 문장 대역: 스크립트 문장을 10초씩 말한 것으로(가상 한빛시 대본 그대로 읽음)
        sents = [{"text": s["text"], "start": 10.0 * k, "end": 10.0 * k + 9} for k, s in
                 enumerate(coverage._columns(pr, None)["스크립트"])]
        cov = coverage.build(pr, sents, None, None, None, sents[-1]["end"], use_llm=False)
        rm = cov["map"]
        check("리포트 map 맨 위 칸 = API", set(rm), set(m))
        check("리포트 map 항목 칸 = API", all(set(i) == ITEM for i in rm["items"]), True)
        check("항목 순서·이름 = API", [i["name"] for i in rm["items"]], [i["name"] for i in m["items"]])
        check("speech 칸 채워짐", all(i["cells"]["speech"] for i in rm["items"]), True)
        sp_ref = [i["cells"]["speech"]["ref"] for i in rm["items"] if i["cells"]["speech"]["status"] != "누락"]
        check("발화 ref에 시각 t", bool(sp_ref) and all(isinstance(x.get("t"), float) for x in sp_ref), True)
        ep = rm["evidence_points"]
        check("evidence_points 칸", set(ep or {}), {"covered", "partial", "total", "pct", "basis", "display"})
        check("유형(kind) 없음 → 가중 없음, total = 항목 수", (ep["basis"], ep["total"]), ("가중 없음", 7))
        check("pct = (충족 + 부분 ½) ÷ 전체", ep["pct"], round(100 * (ep["covered"] + ep["partial"] / 2) / ep["total"], 1))
        check("발화 시간 근거(슬라이드 시간표 없음 → 문장 어림)", rm["time_basis"], "발화(문장 어림)")
        check("spoken_sec 숫자", all(isinstance(i["spoken_sec"], (int, float)) for i in rm["items"]), True)
        check("기존 coverage 칸은 그대로", {"rows", "items", "weighted", "alerts", "time"} <= set(cov), True)
        check("리포트 경로도 LLM 안 부름(use_llm False)", len(called), 0)

        # ── ⑧ evidence_points 계산 ──────────────────────────────────
        print("⑧ evidence_points")
        cell = lambda s: {"status": s, "cover": 1.0, "ref": None}  # noqa: E731
        its = [{"kind": "정성", "points": 30, "cells": {"speech": cell("충족")}},
               {"kind": "정성", "points": 20, "cells": {"speech": cell("부분")}},
               {"kind": "정성", "points": 10, "cells": {"speech": cell("누락")}},
               {"kind": "정량", "points": 40, "cells": {"speech": cell("누락")}}]
        check("정성만 배점 가중, 부분 ½: (30 + 20/2) ÷ 60", coverage.evidence_points(its, True),
              {"covered": 30, "partial": 20, "total": 60, "pct": 66.7, "basis": "정성",
               "display": "정성 배점 60점 중 40점어치를 근거 있게 다룸 (66.7%)"})
        check("배점표 못 믿음 → 가중 없음(4개 중 충족 1·부분 1)", coverage.evidence_points(its, False),
              {"covered": 1, "partial": 1, "total": 4, "pct": 37.5, "basis": "가중 없음",
               "display": "4개 중 충족 1·부분 1 (항목 기준·가중 없음)"})
        check("유형 없음 → 가중 없음", coverage.evidence_points([dict(i, kind=None) for i in its], True)["basis"], "가중 없음")
        check("발화 칸 없음 → null", coverage.evidence_points([{"kind": "정성", "points": 5, "cells": {"speech": None}}], True), None)

        # ── ⑨ 배점표를 못 믿으면 가중 없음 ───────────────────────────
        print("⑨ fail-closed")
        tab = dict(basis["tab"], trust=False, warnings=[])
        um = coverage.coverage_map(tab, basis["rows"], pr, basis["items"], basis["time"], "같은 무게(배점표를 확실히 읽지 못함)",
                                   basis["ctx"])
        check("trust False → points·points_share·time_flag 모두 null",
              ({i["points"] for i in um["items"]}, {i["points_share"] for i in um["items"]}, {i["time_flag"] for i in um["items"]}),
              ({None}, {None}, {None}))
        check("trust False → 경고", any("가중 없음" in w for w in um["warnings"]), True)
        check("trust False → text에 배점 없음", any("점)" in i["text"] for i in um["items"]), False)

        # OCR로 장을 확인하지 못하면 구간 순서를 장 번호로 쓸 수 없다.
        deck = {"slides_text": "[슬라이드 1]\n정보 보안 계획\n\n[슬라이드 2]\n운영 지원 전략",
                "slide_titles": "보안 계획\n운영 전략"}
        items = [{"id": "S", "name": "보안 계획"}, {"id": "O", "name": "운영 전략"}]
        visits = [{"n": 1, "dur": 5, "source": "video"}, {"n": 2, "dur": 60, "source": "video"},
                  {"n": 3, "dur": 7, "source": "video"}]
        check("미확인 구간만 있으면 배점별 시간 보류", coverage.item_time(items, [], deck, [], visits),
              ({}, 0, 0, None))
        speech = [{"text": "정보 보안 계획", "start": 1, "end": 6}]
        check("미확인 구간은 실제 전사가 있으면 문장으로 추정", coverage.item_time(items, [], deck, speech, visits),
              ({"S": 5}, 5, 5, "문장"))
        visits[0]["page"] = visits[2]["page"] = 2
        check("재방문 2회 합산, 미확인 60초는 연결률 분모에 포함", coverage.item_time(items, [], deck, [], visits),
              ({"O": 12}, 12, 72, "슬라이드"))
        manual = [{"n": 1, "dur": 60}, {"n": 2, "dur": 25}]
        check("사용자가 넘긴 장 번호 유지", coverage.item_time(items, [], deck, [], manual),
              ({"S": 60, "O": 25}, 85, 85, "슬라이드"))

        # ── ⑩ 제안서 맨 위 안내 줄이 붙어도 칸 상태 그대로 ─────────────────
        print("⑩ 예시 세트 안내 줄")
        p_h = c.post("/api/projects", json={"title": "안내 줄", "rfp_text": RFP, "script_text": SCRIPT,
                                            "proposal_text": "※ 예시 세트 전용 — 실제 사업 아님\n" + PROPOSAL}).json()["id"]
        mh = c.post(f"/api/projects/{p_h}/coverage").json()
        st = lambda mm: [{k: (v or {}).get("status") for k, v in i["cells"].items()} for i in mm["items"]]  # noqa: E731
        check("칸 상태 같음", st(mh), st(m))
finally:
    server.PROJECTS, server.ENGINE_TOKEN, llm.call_llm = orig

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)


# --- 12/2 보탬: evidence_points.display (가중 없음이면 % 대신 개수 문장) ---
def _check_display():
    from analysis.coverage import evidence_points
    mk = lambda st, k=None, p=None: {"kind": k, "points": p, "cells": {"speech": {"status": st}}}  # noqa: E731
    e = evidence_points([mk("충족"), mk("충족"), mk("부분"), mk("부분")], trust=False)
    assert e["basis"] == "가중 없음" and e["display"] == "4개 중 충족 2·부분 2 (항목 기준·가중 없음)", e
    e = evidence_points([mk("충족", "정성", 30), mk("부분", "정성", 10), mk("누락", "정량", 5)], trust=True)
    assert e["basis"] == "정성" and e["display"].startswith("정성 배점 40점 중 35점어치"), e
    print("display 확인 통과")


_check_display()
