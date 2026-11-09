"""회차 비교 재생 (검토 E1): 두 리허설에서 같은 대사를 말한 구간을 짝지어, 나란히 재생할 수 있게 한다.

과제 설명서의 데모 예시("첫 회에 짚인 빠른 말과 시선 문제가 두 번째에 나아진 항목으로 표시")를 화면 하나로 보여 주기 위한 것.
짝짓기: 문장 유사도(글자 2-gram Dice, 대본 정렬과 같은 방식)로, 순서를 지키며(앞 짝보다 뒤에서만) 가장 비슷한 문장을 고른다.
"""
from .script import _similarity


def _findings_in(rep, a, b):
    """리포트의 구간 지적 중 a~b초와 겹치는 것만 고른다.
    입력: rep 리포트, a·b 시작·끝(초) / 출력: 지적 목록(findings 원소 그대로)"""
    return [f for f in rep.get("findings", []) if f["start"] < b and a < f["end"]]


def align(ra, rb, min_sim=0.45):
    """두 회차 리포트에서 같은 대사를 말한 문장끼리 짝짓고, 메시지·항목 점수도 나란히 놓는다 (회차 비교 화면용).

    입력: ra 앞 회차 리포트, rb 뒤 회차 리포트 (둘 다 transcript·findings·messages·items가 있어야 함)
    출력: {"pairs": [{"a": {start, end, text, findings}, "b": {...}, "sim": 유사도, "change": 나아짐/나빠짐/같음}],
          "messages": [{id, text, a: 앞 회차 판정, b: 뒤 회차 판정}],
          "items": {항목: {label, a: 앞 점수, b: 뒤 점수}}, "a"/"b": {id, created, duration}}
    기준값:
    - min_sim 0.45: 이보다 덜 비슷하면 짝을 짓지 않는다. 근거 기록 없음
    - 앞 짝 다음 12문장 안에서만 찾는다(순서를 크게 건너뛰지 않게). 근거 기록 없음
    - change: 그 문장 구간의 "고칠 점" 지적 수가 줄면 나아짐, 늘면 나빠짐 (점수 아님, 지적 개수만 비교)
    관련 기록: 결정기록 9(간격을 바꾸면 회차 비교도 흔들린다)
    """
    # ── 1) 문장 짝짓기: 앞 회차 문장마다 뒤 회차에서 가장 비슷한 문장을 순서대로 찾는다
    A, B = ra.get("transcript", []), rb.get("transcript", [])
    pairs, j0 = [], 0
    for i, s in enumerate(A):
        best, bj = 0.0, None
        for j in range(j0, min(len(B), j0 + 12)):  # 순서를 크게 건너뛰지 않는다
            sim = _similarity(s["text"], B[j]["text"])
            if sim > best:
                best, bj = sim, j
        if bj is not None and best >= min_sim:
            t = B[bj]
            pairs.append({"a": {"start": s["start"], "end": s["end"], "text": s["text"],
                                "findings": _findings_in(ra, s["start"], s["end"])},
                          "b": {"start": t["start"], "end": t["end"], "text": t["text"],
                                "findings": _findings_in(rb, t["start"], t["end"])},
                          "sim": round(best, 2)})
            j0 = bj + 1
    # ── 2) 짝마다 "고칠 점" 개수를 비교해 나아짐/나빠짐/같음을 단다
    # 지적이 있던 짝을 위로 (1회차에서 고칠 점이 있던 곳이 2회차에 어떻게 됐나)
    for p in pairs:
        na = sum(f["type"] == "improve" for f in p["a"]["findings"])
        nb = sum(f["type"] == "improve" for f in p["b"]["findings"])
        p["change"] = "나아짐" if na > nb else "나빠짐" if nb > na else "같음"
    # ── 3) 꼭 전달할 메시지: 같은 id끼리 두 회차 판정을 나란히
    msgs = []
    ma = {c["id"]: c for c in (ra.get("messages") or {}).get("checks", [])}
    for c in (rb.get("messages") or {}).get("checks", []):
        if c["id"] in ma:
            msgs.append({"id": c["id"], "text": c["text"], "a": ma[c["id"]], "b": c})
    # ── 4) 항목 점수: 앞 회차 항목 기준으로 두 회차 점수를 나란히 (뒤 회차에 없으면 None)
    items = {k: {"label": v["label"], "a": v["score"], "b": rb["items"].get(k, {}).get("score")}
             for k, v in ra["items"].items()}
    return {"pairs": pairs, "messages": msgs, "items": items,
            "a": {"id": ra["id"], "created": ra["created"], "duration": ra["duration"]},
            "b": {"id": rb["id"], "created": rb["created"], "duration": rb["duration"]}}
