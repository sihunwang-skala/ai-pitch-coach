"""다음 리허설 목표 (검토 E2).

리포트 끝에 "다음 회차에서 볼 것" 2~3개를 정하고, 다음 회차 리포트 맨 위에서 달성 여부를 보여 준다.
멘토가 말한 "1차 리허설 → 피드백 → 2차 리허설" 흐름을 도구가 이어 준다. 전부 규칙 코드.
"""


def make(report, limit=3):
    """이번 리포트를 보고 다음 리허설 목표를 최대 limit(기본 3)개 정한다. 전부 규칙 코드(LLM 안 씀).

    입력: report 이번 회차 리포트(messages·time·items·duration 사용), limit 최대 개수
    출력: [{"id", "kind": message/time/metric, "text": 화면에 보일 문장, ...}]
      - message: 빠뜨린 메시지 하나 (mid = 메시지 id). '부분'이면 level="부분", missing = 빠진 숫자 조각, 문장에 숫자를 넣음
      - time: 제한 시간을 넘겼을 때 (limit_sec)
      - metric: 점수가 낮은 지표 (item, metric, baseline = 이번 지표 점수, baseline_text = 이번 값)
    고르는 순서: ① 빠뜨린 메시지 첫 번째 1개 → ② 시간 초과 → ③ 남은 칸을 낮은 지표로 채움
    기준값:
    - 지표 후보 = 지표 점수 3.5 미만이고 비중 0.15 이상. 근거 기록 없음
    - 후보 정렬 = (점수 − 비중)이 작은 순(점수가 낮고 비중이 큰 것 먼저), 항목마다 1개만. 근거 기록 없음
    - 종합에서 뺀 항목(in_total False, 예: 구성)은 목표로 고르지 않는다
    관련 기록: 구현기록 12(2회차에 지난 회차 목표가 비어 있던 문제, 원인은 서버 처리 순서)
    """
    goals = []
    # ── 1) 빠뜨린 메시지: 첫 번째 것 하나만 목표로
    msg = report.get("messages") or {}
    for c in msg.get("checks", []):
        if not c["pass"] and len(goals) < 1:
            g = {"id": f"msg-{c['id']}", "kind": "message", "mid": c["id"],
                 "text": f"메시지 {c['id']} 전달하기: {c['text']}"}
            # '부분'(말은 했는데 메시지 숫자만 빠짐, 구현기록 157·핵심메시지 S10 ①): 빠진 숫자를 목표 문장과 칸으로 넘긴다.
            # 고르는 순서는 예전 그대로(빠뜨린 메시지 첫 번째) — 칸만 더함. level이 없는 예전 리포트는 예전 문장
            if c.get("level") == "부분" and c.get("missing_numbers"):
                g.update(level="부분", missing=list(c["missing_numbers"]),
                         text=f"메시지 {c['id']}의 숫자({', '.join(c['missing_numbers'])})까지 말하기: {c['text']}")
            goals.append(g)
    # ── 2) 제한 시간을 넘겼으면 시간 목표
    tm = report.get("time") or {}
    if tm.get("limit_sec") and tm.get("over_sec", 0) > 0:
        goals.append({"id": "time", "kind": "time", "limit_sec": tm["limit_sec"],
                      "text": f"제한 시간 {tm['limit_sec'] / 60:g}분 안에 끝내기 (이번 {_talk(report) / 60:.1f}분, {tm['over_sec']:.0f}초 초과)"})
    # ── 3) 점수가 낮고 비중이 큰 지표를 항목마다 하나씩, 남은 칸만큼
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
    """지난 회차 목표를 이번 리포트로 판정한다: 달성 / 나아짐 / 그대로 / 확인 불가.

    입력: prev_goals 지난 리포트의 goals, report 이번 리포트
    출력: [{"goal": 지난 목표, "status": 판정, "now": 이번 값 설명 문장}]
    기준값:
    - 지표 목표: 이번 지표 점수 4 이상이면 달성, 지난번보다 1점 이상 오르면 나아짐, 아니면 그대로. 근거 기록 없음
    - 메시지 목표: 이번에 전달함이면 달성(말한 문장을 보여 줌). 이번이 '부분'(숫자만 빠짐, 구현기록 157)이면 지난 목표가
      빠뜨림이었을 때 나아짐, 지난 목표도 '부분'이었으면 빠진 숫자가 줄었을 때만 나아짐(아니면 그대로)
    - 시간 목표: 이번 길이가 제한 시간 이하이면 달성
    - 이번 리포트에 그 지표·메시지가 없으면(예: 얼굴이 안 보여 측정 못 함) 확인 불가
    """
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
            # '부분' 판정 (구현기록 157): 지난번 빠뜨림 → 이번 '부분'이면 나아짐. 지난번도 '부분'이면 빠진 숫자가 줄었을 때만 나아짐
            now_miss = c.get("missing_numbers") or []
            if not c["pass"] and c.get("level") == "부분":
                before = g.get("missing")
                better = before is None or (set(now_miss) < set(before))
                r["status"] = "나아짐" if better else "그대로"
                r["now"] = f"숫자({', '.join(now_miss)})만 빠짐" + (f" — \"{c['quote']}\"" if c.get("quote") else "")
        elif g["kind"] == "time":
            r["status"] = "달성" if _talk(report) <= g["limit_sec"] else "그대로"
            r["now"] = f"{_talk(report) / 60:.1f}분"
        out.append(r)
    return out


def _talk(report):
    """시간 목표에 쓰는 발표 길이: 녹화 앞 점검 대화를 뺀 talk_duration, 없으면(예전 리포트) duration (#236 리뷰 P2, 구현기록 204)."""
    return report.get("talk_duration", report["duration"])
