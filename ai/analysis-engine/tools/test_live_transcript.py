"""녹화 중 받아 적은 글 꺼내기 API 시험 (구현기록 186).

왜: 꼬리 질문(qa-lab)이 녹화 중 확정된 글(/api/talk/chunk)과 녹화 끝 최종 전사(/api/talk/end)를 받으려면
    GET /api/live/sessions/{id}/transcript가 ① 겹친 2.5초 안·마지막 문장은 아직 안 내고 ② since로 이어 받으면 새 문장만 주고
    ③ final이면 남은 문장을 다 주고 ④ 받지 못한 구간(missing)과 단어 없는 긴 구간(quiet)을 알려 주고 ⑤ 분석 접수 뒤에도 남아 있어야 한다.
판정: 받아 적기(A.transcribe)를 가짜로 바꿔 조각 3개(0~30, 27.5~57.5, 62~80초 — 57.5~62초 누락)를 보내고 위 다섯 가지와 ⑥ 0.01초 경계 이어 받기를 확인.
      데이터·모델 없이 돈다(CI).
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
import server  # noqa: E402
from analysis import audio as A  # noqa: E402

bad = []


def check(name, ok, got=""):
    print(("✓" if ok else "✗"), name, got)
    if not ok:
        bad.append(name)


# 조각마다 들어갈 문장(시작 초, 글). 조각 안의 문장만 그 조각 받아 적기가 돌려준다
# 문장 사이는 8초(LIVE_QUIET)보다 짧게, 66~78초만 12초 넘게 비움(단어 없는 긴 구간 하나)
SPEECH = [(1.0, "안녕하십니까 한빛시 제안입니다."), (6.0, "평일 오후 대기 시간을 3분 이내로 줄입니다."),
          (13.0, "정답률 90% 이상만 확대합니다."), (20.0, "상담사 두 명이 매일 검토합니다."),
          (28.5, "시범 운영은 한 곳에서 합니다."), (35.0, "하루 370통이 줄어듭니다."),
          (42.0, "개인정보는 밖으로 보내지 않습니다."), (50.0, "모든 답에 근거를 붙입니다."),
          (64.0, "여섯 달 안에 바꾸겠습니다."), (78.0, "감사합니다.")]


def fake_transcribe(audio, model, offset, **_):  # live=True 등 키워드는 무시(구현기록 220)
    end = offset + len(audio) / A.SR
    out = []
    for t, text in SPEECH:
        ws = text.split()
        if offset <= t and t + 0.4 * len(ws) <= end:
            out += [{"start": t + 0.4 * i, "end": t + 0.4 * i + 0.35, "word": w, "prob": 0.9} for i, w in enumerate(ws)]
    return out


A.transcribe = fake_transcribe
c = TestClient(server.app)
lid = c.post("/api/live/sessions").json()["live_id"]


def send(a, b):
    pcm = np.zeros(int((b - a) * A.SR), dtype="<i2").tobytes()
    return c.post(f"/api/live/transcribe?offset={a}&live_id={lid}", content=pcm,
                  headers={"Content-Type": "application/octet-stream"}).status_code


check("조각 1 받음", send(0.0, 30.0) == 200)
r1 = c.get(f"/api/live/sessions/{lid}/transcript").json()
texts1 = [x["text"] for x in r1["sentences"]]
check("① 겹침 안(27.5초~)·마지막 문장은 아직 안 냄", texts1 == ["안녕하십니까 한빛시 제안입니다.", "평일 오후 대기 시간을 3분 이내로 줄입니다.", "정답률 90% 이상만 확대합니다."], texts1)
check("받은 끝 30초, 확정 27.5초", (r1["received_until"], r1["confirmed_until"]) == (30.0, 27.5), (r1["received_until"], r1["confirmed_until"]))
send(27.5, 57.5)
r2 = c.get(f"/api/live/sessions/{lid}/transcript?since={r1['next_since']}").json()
texts2 = [x["text"] for x in r2["sentences"]]
check("② since로 이어 받으면 새 문장만", texts2 == ["상담사 두 명이 매일 검토합니다.", "시범 운영은 한 곳에서 합니다.", "하루 370통이 줄어듭니다.",
                      "개인정보는 밖으로 보내지 않습니다."], texts2)
send(62.0, 80.0)
r3 = c.get(f"/api/live/sessions/{lid}/transcript?since={r2['next_since']}&final=true").json()
texts3 = [x["text"] for x in r3["sentences"]]
check("③ final이면 남은 문장 모두", texts3 == ["모든 답에 근거를 붙입니다.", "여섯 달 안에 바꾸겠습니다.", "감사합니다."], texts3)
check("④ 받지 못한 구간 57.5~62초", r3["missing"] == [[57.5, 62.0]], r3["missing"])
check("④ 단어 없는 긴 구간(66.x~78초)", len(r3["quiet"]) == 1 and r3["quiet"][0][1] == 78.0, r3["quiet"])
check("조각 수 3, 마지막 조각 시간", r3["chunks"] == 3 and r3["last_chunk_ms"] is not None, (r3["chunks"], r3["last_chunk_ms"]))
full = c.get(f"/api/live/sessions/{lid}/transcript?final=true").json()
check("final + since 0이면 전체 10문장", len(full["sentences"]) == 10, len(full["sentences"]))
# ⑤ 분석 접수(_queue)에서 세션을 지우지 않음 — 코드 확인(접수까지 돌리면 영상이 필요해 글로 확인)
src = Path(server.__file__).read_text()
check("⑤ 분석 접수 뒤에도 세션 남김(pop 안 함)", "live_sessions.pop(str((timeline" not in src)
check("없는 세션 404", c.get("/api/live/sessions/nope/transcript").status_code == 404)

# ⑥ 문장 끝이 0.01초 사이에 걸려도 since 이어 받기에서 다음 문장이 안 빠짐 (구현기록 187)
# 앞 문장 끝 5.006초 = 다음 문장 시작. next_since를 올림(5.01)하면 '둘째 문장'이 since 앞이 되어 영영 안 나갔다
EDGE = [(1.0, 2.0, "첫"), (2.0, 5.006, "문장입니다."), (5.006, 6.0, "둘째"), (6.0, 7.0, "문장입니다."),
        (8.0, 9.0, "셋째"), (9.0, 10.0, "문장입니다."), (12.0, 13.0, "넷째입니다.")]
A.transcribe = lambda audio, model, offset, **_: [{"start": a, "end": b, "word": w, "prob": 0.9} for a, b, w in EDGE
                                             if a >= offset and b <= offset + len(audio) / A.SR]
lid = c.post("/api/live/sessions").json()["live_id"]
send(0.0, 8.6)  # 확정 경계 6.1초 → 첫 문장만
e1 = c.get(f"/api/live/sessions/{lid}/transcript").json()
send(6.1, 20.0)
e2 = c.get(f"/api/live/sessions/{lid}/transcript?since={e1['next_since']}").json()
got = [x["text"] for x in e1["sentences"] + e2["sentences"]]
check("⑥ 0.01초 경계에서도 문장 안 빠짐", got == ["첫 문장입니다.", "둘째 문장입니다.", "셋째 문장입니다."], (e1["next_since"], got))
print("실패:", bad or "없음")
sys.exit(1 if bad else 0)
