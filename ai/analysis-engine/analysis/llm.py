"""LLM 단계: 측정값·규칙 점수·전사문을 함께 보고 근거 문장, 코칭, 예상 질문을 쓴다.

원칙
- 점수의 주인은 규칙 코드다. LLM은 항목마다 -1/0/+1만 조정할 수 있고 이유를 써야 한다.
- LLM이 쓴 문장 속 숫자는 실제 측정값과 대조해, 맞지 않으면 '확인 안 됨'으로 표시한다.
- LLM이 "말했다"고 답하면 반드시 인용을 내게 하고, 그 인용이 원문에 있는지 코드가 확인한다.
- 입력이 모델 한도를 넘으면 잘리지 않게 나눠서 묻는다. 나눌 수 없으면 경고를 남긴다
  (Ollama는 넘친 입력을 경고 없이 앞에서부터 잘라 버린다).

LLM 공급자 (환경 변수 LLM_PROVIDER)
- ollama (기본, 온프레미스 모드): 로컬 qwen3:8b. 발표 내용이 이 컴퓨터 밖으로 나가지 않는다.
- bedrock (클라우드 모드): AWS Bedrock의 Claude. 회사 환경(Bedrock 사설망)과 같다. anthropic 패키지와 AWS 자격 증명이 필요하다.
"""
import json
import os
import re
from functools import lru_cache

import httpx

PROVIDER = os.environ.get("LLM_PROVIDER", "ollama")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("LLM_MODEL", "qwen3:8b")
BEDROCK_MODEL = os.environ.get("BEDROCK_MODEL", "anthropic.claude-opus-5-5")
BEDROCK_REGION = os.environ.get("AWS_REGION", "us-east-1")
BEDROCK_EFFORT = os.environ.get("BEDROCK_EFFORT", "medium")
CTX_TOKENS = int(os.environ.get("LLM_CTX", "8192" if PROVIDER == "ollama" else "200000"))
# 판정형 질문(구성 체크·메시지 전달)을 몇 번 물어 다수결할지. 같은 입력에도 판정이 흔들려서(결정기록 4절) 3번이 기본
VOTES = max(1, int(os.environ.get("LLM_VOTES", "3")))
LLM_MODEL = OLLAMA_MODEL if PROVIDER == "ollama" else BEDROCK_MODEL


class InputTooLong(Exception):
    """나눠서 물어야 하는 입력 (호출하는 쪽이 잘라서 다시 묻는다)."""


def est_tokens(text):
    """토큰 수 어림값. 한글은 글자당 1토큰으로 넉넉히 잡는다 (qwen 토크나이저는 1~1.5자당 1토큰)."""
    hangul = len(re.findall(r"[가-힣]", text))
    return hangul + (len(text) - hangul) // 3 + 20


def budget(out_tokens=2048, system=""):
    """한 번에 넣을 수 있는 입력 토큰 수."""
    return CTX_TOKENS - out_tokens - est_tokens(system) - 200


def call_llm(system, user, schema, temperature=0.2, out_tokens=2048, warn=None):
    need = est_tokens(system) + est_tokens(user) + out_tokens
    if need > CTX_TOKENS:
        raise InputTooLong(f"입력 약 {need}토큰 > 한도 {CTX_TOKENS}토큰")
    if PROVIDER == "bedrock":
        return _bedrock(system, user, schema, out_tokens)
    r = httpx.post(f"{OLLAMA_URL}/api/chat", timeout=180, json={
        "model": OLLAMA_MODEL, "stream": False, "think": False, "format": schema,
        # num_predict: 출력 길이 상한. 없으면 작은 모델이 목록을 끝없이 늘어놓다 시간 초과가 난다 (구현기록 9)
        "options": {"temperature": temperature, "num_ctx": CTX_TOKENS, "num_predict": out_tokens},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
    r.raise_for_status()
    body = r.json()
    used = body.get("prompt_eval_count") or 0
    if warn is not None and used >= CTX_TOKENS - out_tokens - 50:
        warn.append(f"LLM 입력이 한도({CTX_TOKENS}토큰)에 닿아 앞부분이 잘렸을 수 있음 (입력 {used}토큰)")
    return json.loads(body["message"]["content"])


def _strict(schema):
    """구조화 출력용: 모든 객체에 additionalProperties: false, 모든 속성을 required로."""
    s = dict(schema)
    if s.get("type") == "object":
        props = {k: _strict(v) for k, v in s.get("properties", {}).items()}
        s.update(properties=props, required=list(props), additionalProperties=False)
    if s.get("type") == "array" and "items" in s:
        s["items"] = _strict(s["items"])
    return s


@lru_cache(maxsize=1)
def _bedrock_client():
    from anthropic import AnthropicBedrockMantle  # 클라우드 모드에서만 필요
    return AnthropicBedrockMantle(aws_region=BEDROCK_REGION)


def _bedrock(system, user, schema, out_tokens):
    resp = _bedrock_client().messages.create(
        model=BEDROCK_MODEL, max_tokens=max(16000, out_tokens * 2), system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": BEDROCK_EFFORT, "format": {"type": "json_schema", "schema": _strict(schema)}})
    if resp.stop_reason == "refusal":
        raise RuntimeError("Bedrock 모델이 응답을 거절함")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("Bedrock 응답이 max_tokens에서 끊김")
    return json.loads(next(b.text for b in resp.content if b.type == "text"))


# ── 공통 도구 ─────────────────────────────────────────────
def _numbers(text):
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)]


def norm(t):
    return re.sub(r"[^0-9A-Za-z가-힣]", "", t)


def locate(quote, sentences, min_len=4):
    """인용이 들어 있는 문장의 시작 시각. 없으면 None."""
    q = norm(quote)
    if len(q) < min_len:
        return None
    for s in sentences:
        if q in norm(s["text"]):
            return s["start"]
    whole = "".join(norm(s["text"]) for s in sentences)  # 문장 경계에 걸친 인용
    if q in whole:
        pos, acc = whole.index(q), 0
        for s in sentences:
            acc += len(norm(s["text"]))
            if acc > pos:
                return s["start"]
    return None


_locate = locate  # 이전 이름 (다른 모듈 호환)


def in_text(quote, text, min_len=4):
    q = norm(quote)
    return len(q) >= min_len and q in norm(text)


def fmt_sents(sentences, offset=0):
    return "\n".join(f"{offset + i + 1}. ({s['start']:.0f}초) {s['text']}" for i, s in enumerate(sentences))


def chunks(sentences, max_tokens):
    """전사문 문장을 입력 한도에 맞는 묶음으로 나눈다. 앞 묶음의 끝 2문장을 다음 묶음에 겹쳐 둔다."""
    out, cur, used = [], [], 0
    for s in sentences:
        t = est_tokens(s["text"]) + 8
        if cur and used + t > max_tokens:
            out.append(cur)
            cur = cur[-2:]
            used = sum(est_tokens(x["text"]) + 8 for x in cur)
        cur.append(s)
        used += t
    if cur:
        out.append(cur)
    return out


def _known_numbers(items, findings):
    known = set()
    for it in items.values():
        if it["rule_score"] is not None:
            known.add(round(it["rule_score"], 1))
        for p in it["parts"]:
            known.update(_numbers(p["value_text"]))
            known.update(_numbers(p["target"]))
    for f in findings:
        known.update(_numbers(f["text"]))
        known.update({round(f["start"]), round(f["end"])})  # "30~40초" 같은 구간 시각
    known.update({1, 2, 3, 4, 5})
    return known


def _verified(text, known):
    bad = [n for n in _numbers(text) if not any(abs(n - k) <= max(0.06 * abs(k), 0.1) for k in known)]
    return not bad, bad


# ── 코칭 ─────────────────────────────────────────────────
STANCES = ["우호", "중립", "공격"]
SCHEMA = {
    "type": "object",
    "properties": {
        "items": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "string", "enum": ["speech_rate", "delivery", "confidence", "tone_manner", "structure"]},
            "adjust": {"type": "integer", "enum": [-1, 0, 1]},
            "adjust_reason": {"type": "string"},
            "comment": {"type": "string"},
            "tip": {"type": "string"}},
            "required": ["id", "adjust", "adjust_reason", "comment", "tip"]}},
        "summary": {"type": "string"},
        "questions": {"type": "array", "items": {"type": "object", "properties": {
            "perspective": {"type": "string"}, "stance": {"type": "string", "enum": STANCES},
            "q": {"type": "string"}, "direction": {"type": "string"}, "basis": {"type": "string"}},
            "required": ["perspective", "stance", "q", "direction", "basis"]}},
        "expert_followup": {"type": "array", "items": {"type": "object", "properties": {
            "n": {"type": "integer"}, "status": {"type": "string", "enum": ["나아짐", "그대로", "확인 불가"]},
            "reason": {"type": "string"}}, "required": ["n", "status", "reason"]}},
    },
    "required": ["items", "summary", "questions", "expert_followup"],
}

SYSTEM = """너는 사내 발표 코치다. 측정값과 규칙 점수는 이미 계산되어 있다. 너의 일은 네 가지다.
1. 항목별로 측정값을 근거로 한 문장 평가(comment)와 다음 리허설에서 할 구체적 행동 하나(tip)를 쓴다.
2. 전사문을 읽고 측정값이 놓친 맥락이 있을 때만 점수를 -1 또는 +1 조정한다. 예: 멈춤이 머뭇거림이 아니라 강조를 위한 의도적 멈춤, 어투가 지나치게 가볍거나 단정하지 못함(톤앤매너). 근거가 없으면 0. 그 항목의 측정값(지표)은 이미 규칙 점수에 들어 있으므로 조정 이유가 될 수 없다(같은 이유로 두 번 깎는 것). 조정 이유는 측정값이 보지 못하는 전사문 내용만.
3. 예상 질문 3~5개를 쓴다. '질문 재료'가 주어지면 그것을 우선 쓴다: 발표 전략의 위험한 곳(RFP와 다르게 제안한 곳, 근거가 얇은 곳), 이번 발표에서 빠뜨린 메시지, RFP와 다르게 말한 숫자. 평가위원 관점(perspective)과 성향(stance: 우호/중립/공격)을 정하고, 공격적 질문을 1개 이상 넣는다. basis에는 질문의 근거(재료 번호 또는 전사문 구절)를 쓴다. q는 평가위원이 소리 내어 묻는 문장이므로 "재료1", "측정값" 같은 내부 표현을 쓰지 말고, 발표에서 말하지 않은 것을 말했다고 하지 마라. direction은 답변 방향이다.
4. '이전 회차 전문가 의견'(시점 메모)이 주어지면 번호(n)마다 이번 발표의 같은 내용 부분에서 나아졌는지(나아짐/그대로/확인 불가)와 이유를 쓴다. 근거는 전사문과 측정값이며, AI 점수가 높다는 것은 근거가 아니다. 전사문에서 같은 내용을 찾지 못하면 확인 불가. 없으면 빈 목록.
comment에는 점수가 가장 낮은 하위 지표의 이름과 값을 넣고, tip에는 규칙이 찾은 구간이 있으면 그 시각(예: 30~40초)을 넣어라.
규칙: 측정값에 없는 숫자를 지어내지 마라. 숫자를 쓰면 주어진 값을 그대로 쓴다. 한국어 존댓말로 짧게 쓴다."""


GENERIC_HEADS = {"평균", "빠른", "문장", "작게", "청중", "구성", "대본", "발음", "말끝"}


def _names_rule_metric(reason, item):
    """조정 이유가 그 항목의 규칙 지표(예: '손짓한 시간 비율 1%')를 가리키는가."""
    r = norm(reason or "")
    if not r:
        return False
    for p in item.get("parts", []):
        core = re.sub(r"\(.*?\)", "", p.get("label", "")).split()
        keys = {"".join(core), "".join(core[:2])} if core else set()
        if any(len(k) >= 3 and norm(k) in r for k in keys):
            return True
        # 지표의 핵심 명사(미소, 손짓, 군말, 제스처, 얼굴, 목소리…). 너무 일반적인 첫 낱말은 뺀다
        head = re.sub(r"(한|된|된다)$", "", core[0]) if core else ""
        if len(head) >= 2 and head not in GENERIC_HEADS and norm(head) in r:
            return True
        v = p.get("value_text")
        if v and norm(v) in r and len(norm(v)) >= 2 and any(norm(w) in r for w in core[:1]):
            return True
    return False


def _trim_transcript(sentences, findings, max_tokens):
    """코칭에 넣을 전사문. 길면 앞·뒤와 지적 구간 주변 문장만 남긴다."""
    full = "\n".join(f"  ({s['start']:.0f}초) {s['text']}" for s in sentences)
    if est_tokens(full) <= max_tokens:
        return full, False
    keep = set(range(min(25, len(sentences)))) | set(range(max(0, len(sentences) - 15), len(sentences)))
    for f in findings:
        keep |= {i for i, s in enumerate(sentences) if f["start"] - 5 <= s["start"] <= f["end"] + 5}
    lines, last, used = [], -1, 0
    for i in sorted(keep):
        line = f"  ({sentences[i]['start']:.0f}초) {sentences[i]['text']}"
        if used + est_tokens(line) > max_tokens:
            break
        if i != last + 1:
            lines.append("  (… 중략 …)")
        lines.append(line)
        used += est_tokens(line)
        last = i
    return "\n".join(lines), True


def coach(items, findings, sentences, title, extra=None, warn=None):
    """extra: {"materials": [질문 재료 문장], "expert": [이전 회차 전문가 의견 문장], "personas": [평가위원 관점]}"""
    extra = extra or {}
    lines = []
    for iid, it in items.items():
        lines.append(f"[{iid}] {it['label']} 규칙 점수 {it['rule_score']}/5")
        lines += [f"  - {e}" for e in it["evidence"]]
        if it["missing"]:
            lines.append(f"  - 측정 불가: {', '.join(it['missing'])}")
    seg = [f"  {f['start']:.0f}~{f['end']:.0f}초 [{f['item']}/{'좋음' if f['type'] == 'good' else '고칠 점'}] {f['text']}"
           for f in findings]
    head = (f"발표 제목: {title}\n\n측정값과 규칙 점수:\n" + "\n".join(lines)
            + "\n\n규칙이 찾은 구간:\n" + ("\n".join(seg) or "  없음"))
    if extra.get("personas"):
        head += "\n\n평가위원 관점: " + ", ".join(extra["personas"])
    if extra.get("materials"):
        head += "\n\n질문 재료:\n" + "\n".join(f"  재료{i + 1}. {m}" for i, m in enumerate(extra["materials"]))
    if extra.get("expert_items"):
        head += "\n\n지난 회차 전문가 의견 (코칭 문장에 참고하라. 전문가가 AI보다 낮게 본 항목은 AI 점수가 후할 수 있다):\n" + "\n".join(f"  - {e}" for e in extra["expert_items"])
    if extra.get("expert"):
        head += "\n\n이전 회차 전문가 의견:\n" + "\n".join(f"  {i + 1}. {e}" for i, e in enumerate(extra["expert"]))
    room = budget(3000, SYSTEM) - est_tokens(head)
    script, trimmed = _trim_transcript(sentences, findings, max(room, 500))
    if trimmed and warn is not None:
        warn.append("코칭: 전사문이 길어 앞·뒤와 지적 구간 주변 문장만 LLM에 넣음")
    user = head + "\n\n전사문(시각 포함):\n" + script
    schema = SCHEMA
    if extra.get("personas"):  # 관점을 평가위원 목록 안에서 고르게 한다 (목록에 없는 '기계공학 전문가'를 지어낸 적이 있음)
        import copy
        schema = copy.deepcopy(SCHEMA)
        schema["properties"]["questions"]["items"]["properties"]["perspective"] = {"type": "string", "enum": extra["personas"]}
    out = call_llm(SYSTEM, user, schema, out_tokens=3000, warn=warn)

    known = _known_numbers(items, findings)
    checks = []
    for x in out.get("items", []):
        it = items.get(x.get("id"))
        if not it or it["rule_score"] is None:
            continue
        # 구성·메시지는 이미 LLM 체크로 정한 점수라 다시 조정하지 않는다
        adj = 0 if x.get("id") == "structure" else max(-1, min(1, int(x.get("adjust", 0))))
        reason = x.get("adjust_reason", "")
        # 이중 감점 막기: 이유가 이미 규칙 점수에 들어간 지표를 대면 조정을 버린다 (구현기록 33)
        if adj and _names_rule_metric(reason, it):
            it["adjust_dropped"] = {"adjust": adj, "reason": reason}
            checks.append(f"{it['label']}: 규칙 지표를 이유로 한 조정 {adj:+d}을 버림 — {reason[:60]}")
            adj = 0
        it["llm_adjust"] = adj
        it["adjust_reason"] = reason if adj else ""
        it["score"] = round(max(1.0, min(5.0, it["rule_score"] + adj)), 1)
        for field in ("comment", "tip"):
            ok, bad = _verified(x.get(field, ""), known)
            it[field] = x.get(field, "")
            if not ok:
                it[field + "_unverified"] = bad
                checks.append(f"{it['label']} {field}: 측정값에 없는 숫자 {bad}")
    qs = []
    for q in out.get("questions", [])[:5]:
        q = {k: q.get(k, "") for k in ("perspective", "stance", "q", "direction", "basis")}
        if q["stance"] not in STANCES:
            q["stance"] = "중립"
        qs.append(q)
    follow = []
    for f in out.get("expert_followup", []):
        n = f.get("n")
        if isinstance(n, int) and 1 <= n <= len(extra.get("expert", [])):
            follow.append({"note": extra["expert"][n - 1], "status": f.get("status", "확인 불가"), "reason": f.get("reason", "")})
    return {"summary": out.get("summary", ""), "questions": qs, "number_check": checks,
            "expert_followup": follow, "model": LLM_MODEL}


# ── 판정형 질문 (나눠 묻기 + 다수결) ───────────────────────
def _ask_views(system, schema, build_user, views, warn, votes, temperature=0):
    """views: [(key, sentences)] 를 각각 votes번 묻는다. 반환 {key: [응답, ...]}.
    한 view가 한도를 넘으면 더 잘게 나눠 묻는다."""
    res = {}
    room = budget(2048, system) - est_tokens(build_user([])) - 50
    for key, sents in views:
        parts = chunks(sents, max(room, 300))
        if len(parts) > 1 and warn is not None:
            warn.append(f"전사문이 길어 {len(parts)}묶음으로 나눠 판단함 ({key})")
        for part in parts:
            for _ in range(votes):
                try:
                    res.setdefault(key, []).append((part, call_llm(system, build_user(part), schema,
                                                                   temperature=temperature if votes == 1 else 0.3, warn=warn)))
                except InputTooLong as e:
                    if warn is not None:
                        warn.append(f"LLM 입력이 너무 김, 이 묶음은 판단하지 않음: {e}")
    return res


STRUCTURE_SCHEMA = {
    "type": "object",
    "properties": {"checks": {"type": "array", "items": {"type": "object", "properties": {
        "id": {"type": "string"}, "pass": {"type": "boolean"},
        "quote": {"type": "string"}, "reason": {"type": "string"}},
        "required": ["id", "pass", "quote", "reason"]}}},
    "required": ["checks"],
}

STRUCTURE_SYSTEM = """너는 발표 구성을 확인하는 채점자다. 전사문(문장 번호와 시각 포함)을 읽고 체크 항목마다 답한다.
- pass: 기준을 분명히 만족하면 true, 애매하거나 짐작만 가능하면 false.
- quote: pass가 true면 근거가 되는 전사문 구절을 고치지 말고 그대로 복사한다(10~40자). false면 빈 문자열.
- reason: 한 문장 이유. 반드시 한국어(한글)로만 쓴다. 일본어·중국어·영어 문장 금지.
전사문은 음성 인식 결과라 오타가 있을 수 있다. 오타는 감점하지 말고 내용만 본다.
전사문이 발표의 일부만 담고 있으면 그 부분만 보고 답한다."""


def _clean_reason(reason):
    return "" if re.search(r"[぀-ヿ一-鿿]", reason or "") else reason  # 작은 모델이 가끔 일본어·한자로 답함


def _marker_check(c, sentences):
    """단어 목록으로 세는 체크 (차례·전환 표지). 문장 앞머리에 나온 것만, 문장당 한 번 센다."""
    def head(t):  # 문장 앞머리만 본다 ("두 팀에서 먼저 시범 운영"의 '먼저'는 차례 표지가 아님)
        t = re.sub(r"^(?:\s*(?:음|어|아|그|저기|자)[,.\s]+)+", "", t.strip())
        return t[:10]
    hits = [(s, m) for s in sentences for m in c["markers"] if m.strip() in head(s["text"])]
    seen, uniq = set(), []
    for s, m in hits:
        if s["start"] not in seen:
            seen.add(s["start"])
            uniq.append((s, m))
    ok = len(uniq) >= c["min_count"]
    return {"id": c["id"], "label": c["label"], "llm_pass": None, "pass": ok,
            "quote": uniq[0][0]["text"][:40] if ok else "", "t": uniq[0][0]["start"] if ok else None,
            "reason": f"표지 {len(uniq)}곳: " + ", ".join(f"'{m}'({s['start']:.0f}초)" for s, m in uniq[:4]) if uniq else "표지 없음",
            "rejected": "", "method": "rule"}


def _views_for(checks, sentences, room=None):
    """체크별로 볼 전사문 범위. 전사문 전체가 한도 안이면 모든 체크를 한 번에 묻는다 (위치는 코드가 인용 시각으로 확인).
    넘으면 start=앞 30%, end=끝 25%, any=전체(묶음으로 나눔)로 따로 묻는다."""
    if room is None or est_tokens(fmt_sents(sentences)) <= room:
        return [("all", sentences, checks)]
    first, last = sentences[0]["start"], sentences[-1]["end"]
    span = max(last - first, 1e-6)
    sl = {"start": [s for s in sentences if (s["start"] - first) / span <= 0.3],
          "end": [s for s in sentences if (s["start"] - first) / span >= 0.75],
          "any": sentences}
    groups = {}
    for c in checks:
        groups.setdefault(c["where"], []).append(c)
    return [(w, sl[w] or sentences, cs) for w, cs in groups.items()]


def judge_structure(sentences, checks, duration, title, warn=None, votes=None):
    votes = votes or VOTES
    rule_res = {c["id"]: _marker_check(c, sentences) for c in checks if c.get("method") == "rule"}
    llm_checks = [c for c in checks if c.get("method") != "rule"]
    first, last = sentences[0]["start"], sentences[-1]["end"]
    span = max(last - first, 1e-6)
    answers = {c["id"]: [] for c in llm_checks}  # 체크마다 [(묶음 번호, 판단 번호, 응답)]
    room = budget(2048, STRUCTURE_SYSTEM) - 600
    for where, view, cs in _views_for(llm_checks, sentences, room):
        rules = "\n".join(f"{c['id']}. {c['label']}: {c['rule']}" for c in cs)
        build = lambda part, rules=rules: (f"발표 제목: {title}\n발표 길이: {duration:.0f}초\n\n체크 항목:\n{rules}\n\n전사문:\n"
                                           + fmt_sents(part))
        got = _ask_views(STRUCTURE_SYSTEM, STRUCTURE_SCHEMA, build, [(where, view)], warn, votes)
        for i, (part, out) in enumerate(got.get(where, [])):
            for x in out.get("checks", []):
                if x.get("id") in answers:
                    answers[x["id"]].append((i // votes, i % votes, x))
    res = []
    for c in checks:
        if c["id"] in rule_res:
            res.append(rule_res[c["id"]])
            continue
        per_vote = {}
        best = None
        for _, v, x in answers[c["id"]]:
            said = bool(x.get("pass"))
            t = locate(x.get("quote", ""), sentences) if said else None
            rel = (t - first) / span if t is not None else None
            why = ""
            if said and t is None:
                why = "인용이 전사문에 없음"
            elif said and c["where"] == "start" and rel > 0.3:
                why = f"앞 30%가 아님 ({t:.0f}초)"
            elif said and c["where"] == "end" and rel < 0.75:
                why = f"끝 25%가 아님 ({t:.0f}초)"
            ok = said and not why
            per_vote[v] = per_vote.get(v, False) or ok  # 한 번의 판단에서 어느 묶음이든 통과하면 통과
            cand = {"llm_pass": said, "pass": ok, "quote": x.get("quote", "") if said else "", "t": t,
                    "reason": _clean_reason(x.get("reason", "")), "rejected": why}
            if best is None or (ok and not best["pass"]) or (said and not best["llm_pass"] and not best["pass"]):
                best = cand
        vs = [per_vote.get(v, False) for v in range(votes)] if answers[c["id"]] else []
        passed = bool(vs) and sum(vs) * 2 > len(vs)
        best = best or {"llm_pass": False, "pass": False, "quote": "", "t": None, "reason": "응답 없음", "rejected": ""}
        if not passed and best["pass"]:  # 다수결에서 졌으면 통과 인용을 내리지 않는다
            best = {**best, "pass": False, "rejected": f"다수결 {sum(vs)}/{len(vs)}"}
        res.append({"id": c["id"], "label": c["label"], **best, "pass": passed, "votes": vs,
                    "unstable": 0 < sum(vs) < len(vs), "method": "llm"})
    rate = sum(r["pass"] for r in res) / len(res)
    return {"checks": res, "rate": rate, "model": LLM_MODEL}


# ── 꼭 전달할 메시지 ────────────────────────────────────────
MESSAGE_SCHEMA = STRUCTURE_SCHEMA
MESSAGE_SYSTEM = """너는 발표자가 꼭 전달해야 할 메시지를 실제로 말했는지 확인하는 채점자다.
메시지마다 답한다.
- pass: 그 메시지의 핵심 내용(주장과 핵심 숫자·대상)을 발표자가 분명히 말했으면 true. 표현이 달라도 뜻이 같으면 true.
  일부만 말했거나, 비슷한 주제를 언급만 했거나, 짐작만 가능하면 false.
- quote: pass가 true면 그 내용을 말한 전사문 구절을 고치지 말고 그대로 복사한다(10~60자). false면 빈 문자열.
  메시지 문장을 quote에 베끼지 않는다. 반드시 아래 '전사문:'에 있는 발표자의 말에서 복사한다.
- reason: 한 문장 이유. 반드시 한국어로만 쓴다.
전사문은 음성 인식 결과라 오타가 있을 수 있다. 숫자는 '여섯 달'과 '6개월'처럼 표기가 달라도 같은 값이면 같다고 본다.
전사문이 발표의 일부만 담고 있으면 그 부분만 보고 답한다."""


def _overlap(message, quote, sentences, t):
    """메시지의 낱말 중 인용(과 그 문장·다음 문장)에 나온 비율. 다른 내용을 인용하는 오판을 거른다 (구현기록 8)."""
    from .crosscheck import stems
    ms = stems(message)
    if not ms:
        return 1.0
    i = next((k for k, s in enumerate(sentences) if s["start"] == t), None)
    ctx = quote + " " + " ".join(s["text"] for s in sentences[i:i + 2]) if i is not None else quote
    return len(ms & stems(ctx)) / len(ms)


MIN_OVERLAP = 0.3


def judge_messages(sentences, messages, title, warn=None, votes=None, _retry=False):
    """messages: [{"id": "M1", "text": ...}] → 메시지마다 전달함/빠뜨림, 인용, 시각."""
    votes = votes or VOTES
    if not messages or not sentences:
        return None
    lst = "\n".join(f"{m['id']}. {m['text']}" for m in messages)
    hint = ("\n\n주의: 앞선 답에서 quote에 메시지 문장을 베껴 썼다. quote는 반드시 위 전사문에서 발표자가 한 말을 그대로 복사한다."
            if _retry else "")
    build = lambda part: f"발표 제목: {title}\n\n꼭 전달할 메시지:\n{lst}\n\n전사문:\n" + fmt_sents(part) + hint
    got = _ask_views(MESSAGE_SYSTEM, MESSAGE_SCHEMA, build, [("메시지", sentences)], warn, votes)
    answers = {m["id"]: [] for m in messages}
    for i, (part, out) in enumerate(got.get("메시지", [])):
        for x in out.get("checks", []):
            if x.get("id") in answers:
                answers[x["id"]].append((i % votes, x))
    res = []
    for m in messages:
        per_vote, best = {}, None
        for v, x in answers[m["id"]]:
            said = bool(x.get("pass"))
            t = locate(x.get("quote", ""), sentences, min_len=6) if said else None
            why = "인용이 전사문에 없음" if said and t is None else ""
            ov = _overlap(m["text"], x.get("quote", ""), sentences, t) if said and t is not None else None
            if ov is not None and ov < MIN_OVERLAP:
                why = f"인용한 문장이 메시지와 낱말이 거의 겹치지 않음 ({ov:.0%}, 다른 내용일 수 있음)"
            ok = said and not why
            per_vote[v] = per_vote.get(v, False) or ok
            cand = {"llm_pass": said, "pass": ok, "quote": x.get("quote", "") if said else "", "t": t,
                    "reason": _clean_reason(x.get("reason", "")), "rejected": why, "overlap": ov}
            if best is None or (ok and not best["pass"]):
                best = cand
        vs = [per_vote.get(v, False) for v in range(votes)] if answers[m["id"]] else []
        passed = bool(vs) and sum(vs) * 2 > len(vs)
        best = best or {"llm_pass": False, "pass": False, "quote": "", "t": None, "reason": "응답 없음", "rejected": ""}
        if not passed and best["pass"]:
            best = {**best, "pass": False, "rejected": f"다수결 {sum(vs)}/{len(vs)}"}
        res.append({"id": m["id"], "text": m["text"], **best, "pass": passed, "votes": vs,
                    "unstable": 0 < sum(vs) < len(vs)})
    # 메시지 절반 이상이 "인용이 전사문에 없음"이면 모델이 형식을 어긴 것(메시지 문장을 인용으로 베낌) → 한 번 더 묻는다 (구현기록 33)
    bad = sum(1 for r in res if r.get("rejected") == "인용이 전사문에 없음")
    if not _retry and bad * 2 >= len(res):
        if warn is not None:
            warn.append(f"메시지 판정: 인용이 전사문에 없는 답이 {bad}/{len(res)}개라 다시 물음")
        again = judge_messages(sentences, messages, title, warn, votes, _retry=True)
        again["retried"] = f"첫 답에서 {bad}/{len(res)}개가 전사문에 없는 인용이라 다시 물음"
        return again
    return {"checks": res, "delivered": sum(r["pass"] for r in res), "total": len(res), "model": LLM_MODEL}
