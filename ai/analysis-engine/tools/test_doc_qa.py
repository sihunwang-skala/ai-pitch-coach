"""발표 전 문서끼리 질문 재료 API 시험 (구현기록 184).

왜: 꼬리 질문(qa-lab)이 리포트를 기다리지 않고 시작하려면 GET /api/projects/{pid}/qa_materials가 ① 문서 재료만, 발화 칸은 null로
    ② 리포트 qa_materials와 같은 key로(리포트가 오면 key로 합침) ③ 없는 발표 건은 404로 와야 한다.
판정: 한빛시 가상 자료를 줄인 발표 건(아래 PROJECT, data 폴더 없이 — CI에서도 돈다)으로 — 문서 재료가 있고 type은 문서 종류만,
      speech_ref·said_at·qa_cards[].speech가 모두 null, 같은 발표 건에 발화를 넣어 만든 리포트(QM.build)의 key 안에 모두 있음,
      없는/이상한 pid는 404.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient  # noqa: E402
from analysis import qa_materials as Q  # noqa: E402
import server  # noqa: E402

bad = []


def check(name, ok, got=""):
    print(("✓" if ok else "✗"), name, got)
    if not ok:
        bad.append(name)


PID = "abcdef12"
PROJECT = {
    "id": PID, "title": "한빛시 AI 민원 안내(시험)", "bid_type": "모름", "domain": "공공", "messages": [],
    "rfp_text": "평일 오후 평균 대기 시간을 3분 이내로 낮춘다.\n"
                "PER-001 | 시범 운영 | 1개 부서에서 시범 운영하고, 정답률 90% 이상인 항목만 전체 부서로 확대할 것\n",
    "proposal_text": "평일 오후 평균 대기 | 7분 이상 | 3분 이내\n"
                     "시범 운영에서 정답률 90%에 못 미치는 항목은 확대하지 않습니다.\n",
    "slides_text": "", "script_text": "",
}
real_load = server.load_project
server.load_project = lambda pid: dict(PROJECT) if pid == PID else real_load(pid)

c = TestClient(server.app)
r = c.get(f"/api/projects/{PID}/qa_materials")
doc = r.json() if r.status_code == 200 else {}
check("200 + stage documents", r.status_code == 200 and doc.get("stage") == "documents", r.status_code)
rows = doc.get("qa_materials") or []
check("문서 재료가 있음(요건 경계 3분·90%)", len(rows) >= 2, [x["question"][:30] for x in rows])
check("type은 문서 종류만", all(x["type"] in (Q.T_BOUND, Q.T_ALT, Q.T_ARITH, Q.T_RISK) for x in rows), {x["type"] for x in rows})
check("speech_ref·said_at null", all(x["speech_ref"] is None and x["said_at"] is None for x in rows))
check("qa_cards speech null", all(x.get("speech") is None for x in doc.get("qa_cards") or []))

sents = [{"start": 10.0, "end": 14.0, "text": "평일 오후 대기 시간은 3분 안쪽으로 줄이겠습니다."},
         {"start": 20.0, "end": 25.0, "text": "시범 기간에 정답률이 90%가 넘지 못하는 항목은 넓히지 않겠습니다."}]
full = Q.build(dict(PROJECT), {"transcript": sents}, msgs_in=[])
full_keys = {x["key"] for x in full.get("qa_materials") or []}
miss = [x["key"] for x in rows if x["key"] not in full_keys]
check("문서 재료 key가 리포트에도 있음(key로 합칠 수 있음)", not miss, miss)
check("리포트 쪽은 발화가 붙음", any(x.get("speech_ref") for x in full.get("qa_materials") or []))

check("없는 발표 건 404", c.get("/api/projects/deadbeef/qa_materials").status_code == 404)
check("이상한 pid 404", c.get("/api/projects/ZZZ/qa_materials").status_code == 404)
print("실패:", bad or "없음")
sys.exit(1 if bad else 0)
