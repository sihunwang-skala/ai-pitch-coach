"""다음 리허설 목표 (검토 E2).

리포트 끝에 "다음 회차에서 볼 것" 2~3개를 정하고, 다음 회차 리포트 맨 위에서 달성 여부를 보여 준다.
멘토가 말한 "1차 리허설 → 피드백 → 2차 리허설" 흐름을 도구가 이어 준다. 전부 규칙 코드.
"""


def make(report, limit=3):
    goals = []
    msg = report.get("messages") or {}
    for c in msg.get("checks", []):
        if not c["pass"] and len(goals) < 1:
            goals.append({"id": f"msg-{c['id']}", "kind": "message", "mid": c["id"],
                          "text": f"메시지 {c['id']} 전달하기: {c['text']}"})
    tm = report.get("time") or {}
    if tm.get("limit_sec") and tm.get("over_sec", 0) > 0:
        goals.append({"id": "time", "kind": "time", "limit_sec": tm["limit_sec"],
                      "text": f"제한 시간 {tm['limit_sec'] / 60:g}분 안에 끝내기 (이번 {report['duration'] / 60:.1f}분, {tm['over_sec']:.0f}초 초과)"})
    parts = []
    for iid, it in report["items"].items():
        if it.get("in_total") is False:
            continue
        for p in it["parts"]:
            if p["score"] is not None and p["score"] < 3.5 and p["weight"] >= 0.15:
                parts.append((p["score"] - p["weight"], iid, it, p))
    used = set()
    for _, iid, it, p in sorted(parts, key=lambda x: x[0]):
        if len(goals) >= limit:
            break
        if iid in used:
            continue
        used.add(iid)
        goals.append({"id": f"metric-{p['metric']}", "kind": "metric", "item": iid, "metric": p["metric"],
                      "baseline": p["score"], "baseline_text": p["value_text"],
                      "text": f"{it['label']}: {p['label']} {p['value_text']} → {p['target']}"})
    return goals[:limit]


def evaluate(prev_goals, report):
    """지난 회차 목표를 이번 리포트로 판정한다: 달성 / 나아짐 / 그대로 / 확인 불가."""
    out = []
    parts = {p["metric"]: p for it in report["items"].values() for p in it["parts"]}
    msgs = {c["id"]: c for c in (report.get("messages") or {}).get("checks", [])}
    for g in prev_goals or []:
        r = {"goal": g, "status": "확인 불가", "now": ""}
        if g["kind"] == "metric" and g["metric"] in parts and parts[g["metric"]]["score"] is not None:
            p = parts[g["metric"]]
            r["now"] = f"{p['value_text']} ({p['score']:.1f}점, 지난번 {g['baseline_text']} {g['baseline']:.1f}점)"
            r["status"] = "달성" if p["score"] >= 4 else "나아짐" if p["score"] - g["baseline"] >= 1 else "그대로"
        elif g["kind"] == "message" and g["mid"] in msgs:
            c = msgs[g["mid"]]
            r["status"] = "달성" if c["pass"] else "그대로"
            r["now"] = f"\"{c['quote']}\"" if c["pass"] else "이번에도 빠뜨림"
        elif g["kind"] == "time":
            r["status"] = "달성" if report["duration"] <= g["limit_sec"] else "그대로"
            r["now"] = f"{report['duration'] / 60:.1f}분"
        out.append(r)
    return out
