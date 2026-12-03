"""메시지 ID 고정 시험 (W-E1, 12/3 작업문서 F4).

무엇
  ① [A,B] 저장 → M1,M2  ② [B,C] 저장 → B=M2, C=M3  ③ [A] 다시 → A=M4(지운 번호 M1을 다시 쓰지 않음)
  ④ 같은 글 두 개 → 서로 다른 ID  ⑤ 300자 자르기·10개 제한 유지(잘려 나간 메시지는 번호를 쓰지 않음)
  ⑥ 띄어쓰기·문장부호만 다른 글은 같은 메시지  ⑦ 보낸 id는 무시  ⑧ 예전 발표 건(message_id_seq 없음) → 기존 최대 번호 다음
  ⑨ 자동 추출 저장(auto_messages save=True)도 같은 규칙
방법: server._apply_project를 발표 건 dict에 바로 부름. ⑨는 LLM 추출을 가짜로 바꾸고 발표 건 폴더를 임시 폴더로
실행: .venv/bin/python tools/test_message_ids.py
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import server  # noqa: E402
from analysis import messages as M  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


def save(pr, texts):
    server._apply_project(pr, {"messages": [{"text": t} for t in texts]})
    return [(m["id"], m["text"]) for m in pr["messages"]]


A, B, C = "응답 시간을 3초 안으로 줄입니다", "정답률 기준은 95% 이상입니다", "상담사 2명이 매주 검토합니다"

pr = {"messages": []}
check("① [A,B] → M1,M2", save(pr, [A, B]), [("M1", A), ("M2", B)])
check("② [B,C] → B는 M2 그대로, C는 M3", save(pr, [B, C]), [("M2", B), ("M3", C)])
check("③ 지운 A를 다시 넣으면 새 번호 M4", save(pr, [A]), [("M4", A)])
check("③ seq는 4", pr["message_id_seq"], 4)
check("③ 다시 저장해도 A는 M4", save(pr, [A]), [("M4", A)])

pr = {"messages": []}
check("④ 같은 글 두 개 → 서로 다른 ID", [i for i, _ in save(pr, [A, A])], ["M1", "M2"])
check("④ 다시 저장해도 그대로", [i for i, _ in save(pr, [A, A])], ["M1", "M2"])

pr = {"messages": []}
got = save(pr, ["가" * 400] + [f"메시지 {i}" for i in range(12)])
check("⑤ 10개까지만", len(got), 10)
check("⑤ 300자로 자름", len(got[0][1]), 300)
check("⑤ 잘려 나간 메시지는 번호를 안 씀", pr["message_id_seq"], 10)
check("⑤ 빈 글은 빼고 번호도 안 씀", save({"messages": []}, ["  ", A]), [("M1", A)])

pr = {"messages": [{"id": "M1", "text": B}], "message_id_seq": 1}
check("⑥ 띄어쓰기·문장부호만 달라도 같은 메시지", save(pr, ["정답률 기준은 95%이상입니다."])[0][0], "M1")

# ⑥-2 숫자·소수점·범위가 다르면 다른 메시지(#325 지원 님 리뷰 1) — 띄어쓰기·문장 끝 부호 허용은 그대로
pr = {"messages": [{"id": "M1", "text": "정답률 기준은 9.5%입니다"}, {"id": "M2", "text": "하루 10~20건을 줄입니다"}],
      "message_id_seq": 2}
got = dict((t, i) for i, t in save(pr, ["정답률 기준은 95%입니다", "하루 1020건을 줄입니다"]))
check("⑥-2 9.5% → 95%는 새 ID", got["정답률 기준은 95%입니다"], "M3")
check("⑥-2 10~20건 → 1020건은 새 ID", got["하루 1020건을 줄입니다"], "M4")
pr = {"messages": [{"id": "M1", "text": "비용은 -5%입니다"}, {"id": "M2", "text": "기준은 95%입니다"}], "message_id_seq": 2}
got = dict((t, i) for i, t in save(pr, ["비용은 5%입니다", "기준은 95입니다"]))
check("⑥-2 부호(-5% → 5%)가 바뀌면 새 ID(재리뷰)", got["비용은 5%입니다"], "M3")
check("⑥-2 %가 빠지면(95% → 95) 새 ID(재리뷰)", got["기준은 95입니다"], "M4")
pr = {"messages": [{"id": "M1", "text": "비용은 -5%입니다"}, {"id": "M2", "text": "정답률은 95퍼센트입니다"}], "message_id_seq": 2}
check("⑥-2 부호·% 그대로 문장부호만 다름, 퍼센트=%는 같은 메시지",
      [i for i, _ in save(pr, ["비용은 -5% 입니다.", "정답률은 95%입니다!"])], ["M1", "M2"])
pr = {"messages": [{"id": "M1", "text": "하루 10~20건을 줄입니다"}, {"id": "M2", "text": "평균 1,200통입니다"}], "message_id_seq": 2}
check("⑥-2 범위 띄어쓰기·물결/붙임표 차이, 천 단위 쉼표는 같은 메시지",
      [i for i, _ in save(pr, ["하루 10 - 20건을 줄입니다.", "평균 1200통입니다"])], ["M1", "M2"])

pr = {"messages": []}
server._apply_project(pr, {"messages": [{"id": "M9", "text": A}]})
check("⑦ 보낸 id는 무시", pr["messages"][0]["id"], "M1")

pr = {"messages": [{"id": "M1", "text": A}, {"id": "M2", "text": B}]}  # 예전 저장본: seq 칸 없음
check("⑧ 예전 발표 건: 기존 ID 유지 + 새 글은 M3", save(pr, [B, C]), [("M2", B), ("M3", C)])
check("⑧ 다른 칸(source·why)은 그대로", {k: pr["messages"][0][k] for k in ("source", "why")}, {"source": "직접 입력", "why": ""})
check("⑧ assign_ids는 다른 칸을 지우지 않음",
      M.assign_ids([], [{"text": A, "slide": 3, "quote": "q"}])[0][0], {"text": A, "slide": 3, "quote": "q", "id": "M1"})

# ⑨ 자동 추출 저장 — LLM 대신 정해진 결과
real = (server.PROJECTS, M.extract)
try:
    with tempfile.TemporaryDirectory() as d:
        server.PROJECTS = Path(d)
        pr = {"id": "abcd1234", "created": "2026-12-03T00:00:00", "title": "시험", "bid_type": "모름", "messages": [],
              "slides_text": "[슬라이드 1]\n" + A + "\n" + B, "script_text": ""}
        server._apply_project(pr, {"messages": [{"text": A}, {"text": B}]})
        server.save_project(pr)
        M.extract = lambda *a, **k: {"messages": [{"id": "M1", "text": B, "slide": 1}, {"text": C, "slide": 1}],
                                     "dropped": [], "model": "가짜", "warn": []}
        resp = server.auto_messages("abcd1234", save=True)
        got = [(m["id"], m["text"]) for m in server.load_project("abcd1234")["messages"]]
        check("⑨ 응답의 ID = 저장된 ID(#325 지원 님 리뷰 2)", [(m["id"], m["text"]) for m in resp["messages"]], got)
        check("⑨ 자동 추출 저장: B는 M2 유지, C는 M3(추출이 붙인 id 무시)", got, [("M2", B), ("M3", C)])
        check("⑨ 다른 칸(slide) 보존", server.load_project("abcd1234")["messages"][0].get("slide"), 1)
        # 지운 뒤 다시 추출: B를 지우고(C만 남김) 다시 추출하면 B는 새 번호, 응답과 조회가 같음
        server._apply_project(pr2 := server.load_project("abcd1234"), {"messages": [{"text": C}]})
        server.save_project(pr2)
        resp = server.auto_messages("abcd1234", save=True)
        got = [(m["id"], m["text"]) for m in server.load_project("abcd1234")["messages"]]
        check("⑨ 지운 뒤 재추출: B는 새 번호 M4, C는 M3 그대로", got, [("M4", B), ("M3", C)])
        check("⑨ 지운 뒤 재추출: 응답 ID = 조회 ID", [(m["id"], m["text"]) for m in resp["messages"]], got)
finally:
    server.PROJECTS, M.extract = real

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
