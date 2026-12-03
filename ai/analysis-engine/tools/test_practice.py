"""이 문장 다시 말하기(부분 연습) 엔진 API 시험 (W-E3, 12/3 작업문서 C6·F5·F15·W8).

무엇 (작업문서 W-E3 완료 기준 + W8 '사전 계획과 재연습의 판정 사례')
  ① 정상: 받아 적기·원래 구간·쉼·속도, gesture NOT_MEASURED
  ② 60초 초과 400, 없는 리포트·메시지 404, 팀 버킷 practices/ 밖 주소 400
  ③ 같은 practice_id 다시 부르면 같은 결과·받아 적기 1번
  ④ "95% 달성"으로 말하면 content.ok false·changed에 조각 / 대사도 "95% 달성"이면 line_check.ok true
  ⑤ 숫자 없는 조치(미달 항목 확대 제외) 누락 → content.missing
  ⑥ 리포트 findings·total 안 바뀜
  ⑦ 메시지 t가 null → original null, 쉼 비교 UNAVAILABLE / 옛 회차(메시지 글 없음) → content.ok null
  ⑧ 1차 한 문장·2차 두 문장 → NO_COMMON_BOUNDARY, original_sec null, current_sec 0.6, delta null
     양쪽 같은 경계 0.2초 → 0.6초 → COMPARABLE, delta +0.4
  ⑨ 분석 중이면 503 + Retry-After 30
방법: 실제 Whisper·S3 없이 — 받기(_download)·소리 읽기(load_audio)·받아 적기(transcribe)를 가짜로, 리포트는 임시 폴더
실행: .venv/bin/python tools/test_practice.py
"""
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402
from analysis import audio as A  # noqa: E402

fails = []


def check(name, got, want):
    ok = got == want
    print(("✓" if ok else "✗"), name, "→", got, "" if ok else f"(기대 {want})")
    if not ok:
        fails.append(name)


def words_of(items, t0=0.0, step=0.4):
    """[(낱말, 뒤 간격)] → 단어 목록. 간격 기본 0.05초."""
    out, t = [], t0
    for w, gap in items:
        out.append({"start": round(t, 2), "end": round(t + step, 2), "word": w, "prob": 0.9})
        t += step + gap
    return out


def said(text, boundary_gap=0.05):
    """문장 글 → 단어(문장 끝 '다.' 뒤 간격 boundary_gap)."""
    items = []
    for sent in [s.strip() for s in text.split(". ") if s.strip()]:
        toks = sent.rstrip(".").split()
        items += [(w, 0.05) for w in toks[:-1]] + [(toks[-1] + ".", boundary_gap)]
    return words_of(items)


BASE = "https://skala-gj-finalproj-g3-1.s3.ap-northeast-2.amazonaws.com/practices/12/"
MSG = "정답률 기준은 95% 이상이고, 미달 항목은 확대하지 않는다"
ORIG = words_of([("시범", .05), ("기간의", .05), ("정답률이", .05), ("90", .05), ("%에", .05), ("미치지", .05), ("못하면", .05),
                 ("그", .05), ("항목은", .05), ("확대하지", .05), ("않습니다.", .8), ("다음은", .05), ("비용입니다.", .1)], t0=161.23)
REPORT = {"id": "20261202-044614-18f6", "total": 3.4, "findings": [{"code": "FAST", "start": 10}],
          "messages": {"checks": [
              {"id": "M1", "text": MSG, "pass": True, "quote": "정답률이 90 %에 미치지 못하면 그 항목은 확대하지 않습니다", "t": 161.23},
              {"id": "M2", "text": "반복 문의의 절반을 맡으면 하루 약 380통이 줄어든다", "pass": False, "quote": "", "t": None},
              {"id": "M3", "text": "", "pass": False, "quote": "", "t": None}]},
          "words": ORIG}

state = {"words": [], "sec": 20.0, "stt": 0}
real = (server.DATA, server._download, A.load_audio, A.transcribe, server._probe_audio)
try:
    with tempfile.TemporaryDirectory() as d:
        server.DATA = Path(d)
        (Path(d) / REPORT["id"]).mkdir()
        rp = Path(d) / REPORT["id"] / "report.json"
        rp.write_text(json.dumps(REPORT, ensure_ascii=False))
        # 그 회차에 백엔드가 고정한 원문 근거(W-B8 스냅샷) — content는 이것과 비교(#332 지원 님 리뷰 1)
        TL = {"coaching_plans": [{"message_id": "M1", "kind": None, "source_quote": MSG},
                                 {"message_id": "M2", "kind": None, "source_quote": "반복 문의의 절반을 맡으면 하루 약 380통이 줄어든다"}]}
        (Path(d) / REPORT["id"] / "timeline.json").write_text(json.dumps(TL, ensure_ascii=False))
        server._download = lambda url, dest: dest.write_bytes(b"x")
        server._probe_audio = lambda p: True  # 가짜 받기(b"x")는 실제 ffprobe가 못 읽음 — 해석 단계는 따로 시험
        A.load_audio = lambda p: np.zeros(int(state["sec"] * A.SR), dtype=np.float32)

        def fake_stt(audio, *a, **k):
            state["stt"] += 1
            return [dict(w) for w in state["words"]]
        A.transcribe = fake_stt
        c = TestClient(server.app)
        url = f"/api/reports/{REPORT['id']}/practice"

        def post(pid, mid="M1", line="", words=None, sec=20.0, audio=None):
            state["words"], state["sec"] = words or [], sec
            return c.post(url, json={"audio_url": audio or BASE + f"{pid}.webm?X-Amz-Expires=300", "message_id": mid,
                                     "line": line, "practice_id": str(pid), "idempotency_key": f"practice-{pid}"})

        # ① 정상 + ⑧ 1차 한 문장·2차 두 문장
        good = "시범 운영의 답변 정답률 기준은 95% 이상입니다. 이 기준에 미달한 항목은 확대 적용하지 않습니다."
        r = post(1, line=good, words=said(good, 0.6))
        j = r.json()
        check("① 200", r.status_code, 200)
        check("① content ok", j["content"]["ok"], True)
        check("① line_check ok", j["line_check"]["ok"], True)
        check("① gesture", j["gesture"], "NOT_MEASURED")
        check("① 원래 구간 161.23초부터", (j["original"]["t0"], j["original"]["quote"][:7]), (161.23, "정답률이 90"))
        check("① 쉼 목록(0.6초)", [p["sec"] for p in j["pauses"]], [0.6])
        check("① 속도 있음", j["rate_sps"] is not None, True)
        check("⑧ 1차 한 문장·2차 두 문장 → 같은 경계 없음", j["pause_comparison"],
              {"status": "NO_COMMON_BOUNDARY", "original_sec": None, "current_sec": 0.6, "delta_sec": None})
        check("① 결과 파일 저장", (Path(d) / REPORT["id"] / "practice" / "1.json").exists(), True)

        # ③ 같은 practice_id
        n = state["stt"]
        r2 = post(1, line=good, words=said("다른 말입니다."))
        check("③ 같은 practice_id → 같은 결과", r2.json(), j)
        check("③ 받아 적기 다시 안 함", state["stt"], n)

        # ④ 95% 달성
        bad = "시범 운영의 답변 정답률 95%를 달성했습니다. 미달 항목은 확대 적용하지 않습니다."
        j = post(2, line=good, words=said(bad)).json()
        check("④ 원문 대비 content false", j["content"]["ok"], False)
        check("④ changed에 기준→실적 조각", any("실적" in x for x in j["content"]["changed"]), True)
        check("④ 고른 대사(95% 이상) 대비 line false", j["line_check"]["ok"], False)
        j = post(3, line=bad, words=said(bad)).json()
        check("④ 대사도 '95% 달성'이고 그대로 읽으면 content false·line true", (j["content"]["ok"], j["line_check"]["ok"]), (False, True))

        # ⑤ 조치 누락
        j = post(4, words=said("시범 운영의 답변 정답률 기준은 95% 이상입니다.")).json()
        check("⑤ 숫자 없는 조치 누락 → missing", (j["content"]["ok"], bool(j["content"]["missing"])), (False, True))

        # ⑥ 리포트 그대로
        rep = json.loads(rp.read_text())
        check("⑥ findings·total 안 바뀜", (rep["findings"], rep["total"]), (REPORT["findings"], REPORT["total"]))

        # ⑦ t null → original null / 옛 회차 근거 없음
        j = post(5, mid="M2", words=said("하루 약 380통이 줄어듭니다. 그래서 상담이 빨라집니다.", 0.5)).json()
        check("⑦ 메시지 t null → original null", j["original"], None)
        check("⑦ 원래 구간 없음 → 쉼 비교 UNAVAILABLE(이번 쉼만)", (j["pause_comparison"]["status"], j["pause_comparison"]["current_sec"]),
              ("UNAVAILABLE", 0.5))
        j = post(6, mid="M3", words=said("정답률 95% 이상입니다.")).json()
        check("⑦ 원문 근거 스냅샷 없는 메시지 → content null", j["content"]["ok"], None)

        # #332 지원 님 리뷰 1: 원문 근거가 없는 옛 회차 — 메시지 글이 "달성"이고 그대로 읽어도 content는 보류
        REPORT["messages"]["checks"][2]["text"] = "정확도 95%를 달성했습니다."
        rp.write_text(json.dumps(REPORT, ensure_ascii=False))
        j = post(14, mid="M3", line="정확도 95%를 달성했습니다.", words=said("정확도 95%를 달성했습니다.")).json()
        check("리뷰1 원문 근거 없음 → content null, 대사 대조는 따로", (j["content"]["ok"], j["line_check"]["ok"]), (None, True))

        # #332 지원 님 리뷰 2: 어미만 같은 앞 문장을 열지 않음
        from analysis import practice as PR
        two = {"words": said("로그를 보존하지 않습니다. 미달 항목은 확대하지 않습니다.", 1.0),
               "messages": {"checks": [{"id": "M1", "t": 0.0, "quote": "미달 항목은 확대하지 않습니다"}]}}
        check("리뷰2 t의 문장과 인용이 어긋나면 원래 구간 보류", PR.original_span(two, "M1"), None)
        two["messages"]["checks"][0]["t"] = two["words"][3]["start"]
        span = PR.original_span(two, "M1")
        check("리뷰2 t가 인용 문장이면 그 문장만", (span["t0"], span["t1"]), (two["words"][3]["start"], two["words"][-1]["end"]))

        # #332 지원 님 리뷰 3: 다음 낱말이 같은('그') 두 경계 — 앞 낱말까지 보고, 겹치면 보류
        orig = words_of([("정답률은", .05), ("95%입니다.", .5), ("그", .05), ("기준을", .05), ("넘으면", .05), ("확대합니다.", 2.5),
                         ("그", .05), ("외에는", .05), ("유지합니다.", .05)])
        cur = words_of([("정답률은", .05), ("95%입니다.", .5), ("그", .05), ("기준을", .05), ("넘으면", .05), ("확대합니다.", .05)])
        pc = PR.pause_comparison(orig, cur)
        check("리뷰3 같은 낱말 '그'라도 앞 낱말로 같은 경계만 비교(0.5 → 0.5)", (pc["status"], pc["delta_sec"]), ("COMPARABLE", 0.0))
        dup = words_of([("네.", .5), ("그", .05), ("다음.", .05), ("네.", 2.5), ("그", .05), ("끝.", .05)])
        check("리뷰3 한 녹음에 같은 경계가 두 번이면 보류", PR.pause_comparison(dup, words_of([("네.", .5), ("그", .05)]))["status"],
              "NO_COMMON_BOUNDARY")

        # #379 지원 님 리뷰: 메시지 인용은 한 문장이지만 고른 쉼 목표의 두 대사를 그대로 다시 읽음 → 원래 구간을 두 대사까지 넓혀 비교
        orig = words_of([("인사드립니다.", 1.0), ("기존", .05), ("업무는", .05), ("멈추지", .05), ("않습니다.", .67),
                         ("다음은", .05), ("전환", .05), ("일정입니다.", 1.0), ("끝입니다.", .05)], t0=50.0)
        pause = {"kind": "PAUSE", "instruction": "쉬기",
                 "anchor_text": "기존 업무는 / 멈추지 않습니다.\n[손 들기] 다음은 전환 일정입니다."}
        rep = {"words": orig,
               "messages": {"checks": [{"id": "M1", "t": orig[1]["start"], "quote": "기존 업무는 멈추지 않습니다"}]},
               "coaching_outcomes": [{"message_id": "M1", "selected_plan": pause}]}
        cur = words_of([("기존", .05), ("업무는", .05), ("멈추지", .05), ("않습니다.", .83), ("다음은", .05), ("전환", .05),
                        ("일정입니다.", .05)])
        j = PR.analyze(rep, "M1", "기존 업무는 멈추지 않습니다.\n다음은 전환 일정입니다.", cur, 5.0)
        check("#379 쉼 목표 두 대사 → COMPARABLE +0.16", j["pause_comparison"],
              {"status": "COMPARABLE", "original_sec": 0.67, "current_sec": 0.83, "delta_sec": 0.16})
        check("#379 원래 구간은 두 대사 끝까지(인용은 메시지 그대로)",
              (j["original"]["t0"], j["original"]["t1"], j["original"]["quote"]),
              (orig[1]["start"], orig[7]["end"], "기존 업무는 멈추지 않습니다"))
        no_plan = {**rep, "coaching_outcomes": []}
        check("#379 쉼 목표 없으면 그대로 → NO_COMMON_BOUNDARY",
              PR.analyze(no_plan, "M1", "", cur, 5.0)["pause_comparison"]["status"], "NO_COMMON_BOUNDARY")
        volume = {**rep, "coaching_outcomes": [{"message_id": "M1", "selected_plan": {**pause, "kind": "VOLUME"}}]}
        check("#379 쉼이 아닌 목표면 넓히지 않음", PR.analyze(volume, "M1", "", cur, 5.0)["pause_comparison"]["status"],
              "NO_COMMON_BOUNDARY")
        twice = {**rep, "words": orig + words_of([("기존", .05), ("업무는", .05), ("멈추지", .05), ("않습니다.", .4),
                                                  ("다음은", .05), ("전환", .05), ("일정입니다.", .05)], t0=80.0)}
        check("#379 두 대사가 전사에 두 번 나오면 넓히지 않음",
              PR.analyze(twice, "M1", "", cur, 5.0)["pause_comparison"]["status"], "NO_COMMON_BOUNDARY")
        far = {**rep, "words": words_of([("기존", .05), ("업무는", .05), ("멈추지", .05), ("않습니다.", 1.0)], t0=10.0)
               + words_of([("인사드립니다.", 1.0), ("기존", .05), ("업무를", .05), ("멈추지", .05), ("않습니다.", .67),
                           ("다음은", .05), ("전환", .05), ("일정입니다.", .05)], t0=50.0)}
        far["messages"] = {"checks": [{"id": "M1", "t": far["words"][0]["start"], "quote": "기존 업무는 멈추지 않습니다"}]}
        far["coaching_outcomes"] = [{"message_id": "M1", "selected_plan": {**pause, "anchor_text": "인사드립니다.\n기존 업무를 멈추지 않습니다."}}]
        check("#379 메시지 구간과 떨어진 두 대사는 붙이지 않음",
              PR.with_plan(far, "M1", PR.original_span(far, "M1"))["t1"], far["words"][3]["end"])

        # ⑧ 양쪽 같은 경계 0.2 → 0.6
        REPORT["words"] = said("정답률 기준은 95% 이상입니다. 이 기준에 미달한 항목은 확대하지 않습니다.", 0.2)
        for w in REPORT["words"]:
            w["start"] += 100
            w["end"] += 100
        REPORT["messages"]["checks"][0].update(t=100.0, quote="정답률 기준은 95% 이상입니다 이 기준에 미달한 항목은 확대하지 않습니다")
        rp.write_text(json.dumps(REPORT, ensure_ascii=False))
        j = post(7, words=said("정답률 기준은 95% 이상입니다. 이 기준에 미달한 항목은 확대 적용하지 않습니다.", 0.6)).json()
        check("⑧ 같은 경계 0.2 → 0.6 → COMPARABLE +0.4", j["pause_comparison"],
              {"status": "COMPARABLE", "original_sec": 0.2, "current_sec": 0.6, "delta_sec": 0.4})

        # ② 오류
        check("② 60초 초과 400", post(8, words=said(good), sec=61.0).status_code, 400)
        check("② 없는 리포트 404", c.post("/api/reports/20990101-000000-abcd/practice",
                                          json={"audio_url": BASE + "9.webm", "message_id": "M1", "practice_id": "9"}).status_code, 404)
        check("② 없는 메시지 404", post(10, mid="M9").status_code, 404)
        check("② practices/ 밖 주소 400", post(11, audio="https://skala-gj-finalproj-g3-1.s3.ap-northeast-2.amazonaws.com/videos/1/a.mp4").status_code, 400)
        check("② 대사 300자 초과 400", post(12, line="가" * 301).status_code, 400)
        check("② practice_id 모양 400", post("../x").status_code, 400)

        # #350 연결: 받기 일시 실패·주소 만료는 503(다시), 녹음 자체 문제는 400(확정)
        def fail_with(exc):
            def f(url, dest):
                raise exc
            return f
        for i, (name, exc, code) in enumerate((("주소 만료", server.MediaUrlExpired("만료"), 503),
                                              ("네트워크·S3 오류", RuntimeError("영상 받기 실패: HTTP 500 (주소)"), 503),
                                              ("크기 초과", server.MediaRejected("영상이 3584MB를 넘음"), 400),
                                              ("빈 파일", server.MediaRejected("받은 영상이 비어 있음 (주소)"), 400),
                                              ("문구만 같은 일반 오류(형식으로 나눔)", RuntimeError("…넘음…"), 503),
                                              ("임시 파일 쓰기 실패", OSError(28, "No space left on device"), 503))):
            server._download = fail_with(exc)
            r = post(f"dl{i}", words=said(good))
            check(f"#350 받기 {name} → {code}", (r.status_code, r.headers.get("retry-after") if code == 503 else None),
                  (code, "5" if code == 503 else None))
        server._download = lambda url, dest: dest.write_bytes(b"x")
        real_load = A.load_audio
        server._probe_audio = lambda p: True  # 가짜 받기는 b"x"라 실제 ffprobe는 못 읽음 — 받기·읽기 단계 시험에서는 통과로
        import subprocess as _sp
        real_probe = real[4]
        server._probe_audio = lambda p: False
        check("#350 해석할 수 없는 음원(ffprobe 실패) → 400", post("bad-audio", words=said(good)).status_code, 400)
        server._probe_audio = lambda p: True
        # #353 2차: 정상 음원인데 ffmpeg가 임시 wav를 못 씀(CalledProcessError) → 서버 문제 503
        A.load_audio = lambda p: (_ for _ in ()).throw(_sp.CalledProcessError(1, ["ffmpeg"], stderr=b"No space left on device"))
        r = post("wavfail", words=said(good))
        check("#353 정상 음원인데 임시 wav 쓰기 실패 → 503·Retry-After 5", (r.status_code, r.headers.get("retry-after")), (503, "5"))
        A.load_audio = real_load
        # 실제 ffprobe: 소리 없는 아무 바이트 → 해석 불가, 진짜 wav → 해석 가능
        with tempfile.TemporaryDirectory() as dd:
            junk = Path(dd) / "junk.webm"; junk.write_bytes(b"not audio")
            wav = Path(dd) / "ok.wav"
            _sp.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=duration=1", str(wav)], check=True)
            check("#353 실제 ffprobe: 망가진 파일 False·정상 wav True", (real_probe(junk), real_probe(wav)), (False, True))
        # #353 지원 님 리뷰: 서버 디스크 부족은 사용자 파일 문제가 아님 → 503, 그 뒤 같은 practice_id 정상 처리
        A.load_audio = lambda p: (_ for _ in ()).throw(OSError(28, "No space left on device"))
        r = post("disk1", words=said(good))
        check("#353 읽는 중 디스크 부족 → 503·Retry-After 5", (r.status_code, r.headers.get("retry-after")), (503, "5"))
        A.load_audio = real_load
        r = post("disk1", line=good, words=said(good))
        check("#353 같은 practice_id 다시 → 정상 결과", (r.status_code, r.json().get("practice_id"), r.json()["content"]["ok"]), (200, "disk1", True))

        # ⑨ 분석 중
        assert server.lock.acquire(blocking=False)
        try:
            r = post(13, words=said(good))
            check("⑨ 분석 중 503", (r.status_code, r.headers.get("retry-after")), (503, "30"))
        finally:
            server.lock.release()
finally:
    server.DATA, server._download, A.load_audio, A.transcribe, server._probe_audio = real

print("\n실패:", fails if fails else "없음")
sys.exit(1 if fails else 0)
