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
  AWS 계정이 없어 Bedrock 호출은 아직 실제로 시험하지 못했다 (구현기록 6).
  11/18 최종 LLM 후보에서 뺐다(결정기록 14 추가, 구현기록 81): 계정이 없어 측정·시연 불가, 클라우드 쪽은 OpenAI로.
  분기는 회사 환경(Bedrock 사설망)에 붙일 때를 위해 남긴다. 쓰려면 먼저 실제 계정으로 시험할 것.
- openai (클라우드 모드): OpenAI Chat Completions API. 키는 환경 변수 OPENAI_API_KEY로만 받는다(코드·리포트·로그에 남기지 않음).
  모델은 OPENAI_MODEL, 주소는 OPENAI_BASE_URL(같은 형식의 다른 서버도 됨). 발표 내용이 OpenAI로 나간다 (구현기록 61).

이 파일의 큰 덩어리
1. 호출 도구: call_llm(공통 입구), 토큰 어림(est_tokens·budget), Bedrock 스키마 변환(_strict)
2. 공통 도구: 인용 찾기(locate·in_text), 전사문 묶음 나누기(chunks), 숫자 대조(_known_numbers·_verified)
3. 코칭(coach): 항목 설명·다음 할 일·종합 평가·예상 질문, 점수 ±1 조정
4. 판정형 질문(_ask_views + judge_structure·judge_messages): 3번 물어 다수결, 인용은 코드가 확인

기준값 한눈에
- CTX_TOKENS 8192 (Ollama 기본 입력 한도, 구현기록 2) / Bedrock 200000
- VOTES 3 (같은 입력에도 판정이 흔들림, 결정기록 4·구현기록 3)
- MIN_OVERLAP 0.0 (메시지 전달 낱말 겹침으로 거르지 않음. 예전 0.3이 바꿔 말한 메시지를 빠뜨림으로 만들어 없앰, 구현기록 104·114)
- 메시지 속 숫자 확인: 메시지에 숫자가 있으면 인용 앞뒤에 같은 숫자가 있어야 전달 (구현기록 114)
- 호출 시간 제한 180초 (구현기록 9)
"""
import json
import math
import os
import re
import threading
import time
from functools import lru_cache
from unicodedata import normalize

from . import abstain  # [E2] T2 확신 등급 (abstain.py)

import httpx

PROVIDER = os.environ.get("LLM_PROVIDER", "ollama")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("LLM_MODEL", "qwen3:8b")
BEDROCK_MODEL = os.environ.get("BEDROCK_MODEL", "anthropic.claude-opus-5-5")
BEDROCK_REGION = os.environ.get("AWS_REGION", "us-east-1")
BEDROCK_EFFORT = os.environ.get("BEDROCK_EFFORT", "medium")
OPENAI_URL = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
CTX_TOKENS = int(os.environ.get("LLM_CTX", {"ollama": "8192", "openai": "128000"}.get(PROVIDER, "200000")))
# 판정형 질문(구성 체크·메시지 전달)을 몇 번 물어 다수결할지. 같은 입력에도 판정이 흔들려서(결정기록 4절) 3번이 기본
VOTES = max(1, int(os.environ.get("LLM_VOTES", "3")))
# 동시에 묻기 (구현기록 82, 속도측정_계획_GPU기간 B). 기본 off = 예전처럼 한 번에 하나씩.
#   votes : 다수결 몇 번·나눈 묶음들을 동시에 (_ask_views 안)
#   stages: 메시지·구성·용어 단계를 서로 동시에 (pipeline.judge_all), 단계 안은 차례
#   all   : 둘 다
# 왜 기본 off: Ollama 한 대(팀원 Mac)는 동시에 보내도 하나씩 처리해 오히려 느렸다(53.7 vs 72.5초).
#   API(OpenAI)는 서버가 나눠 처리하므로 동시에 보내면 빨라질 것으로 예상 → 측정 도구(tools/measure_llm.py)로 확인 뒤 정한다
PARALLEL = os.environ.get("LLM_PARALLEL", "off").strip().lower()
# 한 번에 보낼 최대 요청 수. API 분당 한도(RPM)에 걸리지 않게 막는 값. 8 = 판정 질문 최대 7개(메시지 3·구성 3·용어 1)+여유
MAX_CONCURRENCY = max(1, int(os.environ.get("LLM_MAX_CONCURRENCY", "8")))
# 엔진 전체가 함께 쓰는 요청 자리 MAX_CONCURRENCY개 (구현기록 89, #71 리뷰).
# 예전엔 한도가 _ask_views의 풀마다 따로라, LLM_PARALLEL=all이면 판정 3단계가 각자 8개씩 → 최대 24개가 한꺼번에 나갔다.
# 이제 모든 LLM 요청(_post·Bedrock)이 이 하나를 지나서 전체 동시 요청이 MAX_CONCURRENCY를 넘지 않는다.
# 자리는 요청을 보내는 동안만 잡는다(다시 보내기 전 기다리는 동안엔 놓아서 다른 요청이 쓴다).
_SLOTS = threading.BoundedSemaphore(MAX_CONCURRENCY)
# 다시 보낼 응답: 429(분당 한도 초과)·5xx(서버 일시 오류)만. 4xx(요청이 틀림)는 다시 보내도 같아서 안 보낸다 (구현기록 89)
RETRY_STATUS = {429, 500, 502, 503, 504}
# 기다리는 시간(초): 첫 실패 뒤 1초, 두 번째 뒤 2초 → 최대 3번 보냄. 서버가 Retry-After를 주면 그 값(10초까지)
# 왜 짧게: 분석 하나에 LLM 호출이 10번 안팎이라 길게 기다리면 분석 전체가 늘어난다. 2번이면 순간 몰림은 대개 넘긴다
RETRY_WAITS = (1, 2)
RETRY_AFTER_MAX = 10
# temperature를 안 받는 모델(추론형)이면 첫 400 뒤로 기억해 처음부터 뺀다 (구현기록 89).
# 예전엔 매 호출이 "보냄 → 400 → 빼고 다시"로 요청 2번이었다. 프로세스가 살아 있는 동안만 기억(모델은 환경 변수로 고정)
_no_temperature = False
# 추론형 OpenAI 모델(gpt-5 계열 등)의 생각 분량. 비우면 보내지 않는다(모델 기본값). 예: none·minimal·low (구현기록 82)
OPENAI_REASONING = os.environ.get("OPENAI_REASONING_EFFORT", "").strip()
LLM_MODEL = {"ollama": OLLAMA_MODEL, "openai": OPENAI_MODEL}.get(PROVIDER, BEDROCK_MODEL)
# 판정·코칭의 고정 시드 (구현기록 98). 같은 입력이면 같은 답 → 같은 영상을 다시 채점해도 같은 점수(재평가 안정성).
# 왜: 다수결은 temperature 0.3으로 세 번 묻는데(0이면 세 번 다 같아 다수결 의미가 없음, 구현기록 3), 시드가 없어
#     다시 돌릴 때마다 경계에 있는 체크가 2:1 ↔ 1:2로 뒤집혔다(재평가: 90초 영상 구성 1.8 vs 3.4, 5분 영상 5.0·5.0·4.3, 구현기록 97).
# 방법: 다수결 i번째 판단은 시드 LLM_SEED+i → 세 판단은 서로 다르고(다수결 의미 유지), 다시 돌리면 세 판단이 그대로.
#       표가 갈리면 지금처럼 unstable("판단 흔들림")로 남아 '경계에 있는 판단'이라는 정보는 사라지지 않는다.
# off면 예전처럼 시드 없이. 질문 만들기(qa·strategy·메시지 추출)는 다양해야 해서 시드를 안 준다.
# 한계: Ollama는 같은 기계·모델·설정에서만 같다. OpenAI seed는 "최대한 같게"라 완전히 같다고 보장하지 않는다.
_seed_env = os.environ.get("LLM_SEED", "7").strip().lower()
SEED = None if _seed_env in ("", "off", "none") else int(_seed_env)


class InputTooLong(Exception):
    """나눠서 물어야 하는 입력 (호출하는 쪽이 잘라서 다시 묻는다).

    call_llm이 보내기 전에 어림한 토큰 수가 CTX_TOKENS를 넘으면 낸다.
    Ollama는 넘친 입력을 말없이 잘라 버려서, 보내기 전에 막는 것이 안전하다 (구현기록 2).
    """


def est_tokens(text):
    """토큰 수 어림값. 한글은 글자당 1토큰으로 넉넉히 잡는다 (qwen 토크나이저는 1~1.5자당 1토큰).

    입력: 글자열 / 출력: 정수(토큰 수). 한글이 아닌 글자는 3자당 1토큰, 여유로 20을 더한다.
    실제보다 크게 잡는 쪽이라 한도를 넘기지 않는다. 틀릴 때를 위해 call_llm이 받은 뒤에도 한 번 더 확인한다 (구현기록 2).
    """
    hangul = len(re.findall(r"[가-힣]", text))
    return hangul + (len(text) - hangul) // 3 + 20


def budget(out_tokens=2048, system=""):
    """한 번에 넣을 수 있는 입력 토큰 수.

    입력: 출력에 남길 토큰 수, 시스템 프롬프트 / 출력: 사용자 입력에 쓸 수 있는 토큰 수.
    = 모델 한도 − 출력 몫 − 시스템 프롬프트 − 여유 200. 각 기능이 문서·전사문을 얼마나 넣을지 정할 때 쓴다.
    """
    return CTX_TOKENS - out_tokens - est_tokens(system) - 200


def call_llm(system, user, schema, temperature=0.2, out_tokens=2048, warn=None, seed=None):
    """LLM을 한 번 부르고 JSON 답을 돌려준다. 모든 LLM 호출이 이 함수 하나를 지난다.

    입력
    - system: 역할·규칙 프롬프트 / user: 이번에 볼 내용(전사문·문서 등)
    - schema: 답의 JSON 형식. 모델이 이 형식으로만 답하게 고정한다(Ollama format, Bedrock json_schema)
    - temperature: 답의 흔들림. 판정은 0~0.3, 질문 만들기는 0.5
    - out_tokens: 출력 길이 상한 / warn: 경고를 쌓을 리스트(리포트에 보임)
    - seed: 고정 시드(정수)면 같은 입력에 같은 답. None이면 안 보냄. Bedrock은 시드가 없어 무시 (구현기록 98)
    출력: schema 모양의 딕셔너리

    안전장치
    - 보내기 전: 어림 토큰이 CTX_TOKENS를 넘으면 InputTooLong (호출하는 쪽이 나눠서 다시 묻는다)
    - 받은 뒤: Ollama가 알려 준 실제 입력 토큰(prompt_eval_count)이 한도에 닿았으면 "잘렸을 수 있음" 경고 (구현기록 2)
    - num_predict(출력 상한)와 시간 제한 180초: 작은 모델이 목록을 끝없이 늘어놓아 시간 초과가 났다 (구현기록 9)
    - think=False: qwen3의 생각 과정 출력을 끈다(시간 절약)
    실패하면: 연결 오류·시간 초과·HTTP 오류는 예외가 그대로 올라간다. 부르는 쪽(pipeline)이 그 카드만 "측정 불가"로 둔다.
    """
    need = est_tokens(system) + est_tokens(user) + out_tokens
    if need > CTX_TOKENS:
        raise InputTooLong(f"입력 약 {need}토큰 > 한도 {CTX_TOKENS}토큰")
    if PROVIDER == "bedrock":
        return _bedrock(system, user, schema, out_tokens)
    if PROVIDER == "openai":
        return _openai(system, user, schema, temperature, out_tokens, warn, seed)
    token = os.environ.get("OLLAMA_API_TOKEN", "").strip()
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    # num_predict: 출력 길이 상한. 없으면 작은 모델이 목록을 끝없이 늘어놓다 시간 초과가 난다 (구현기록 9)
    opts = {"temperature": temperature, "num_ctx": CTX_TOKENS, "num_predict": out_tokens}
    if seed is not None:
        opts["seed"] = seed  # 같은 시드·입력·모델이면 같은 답 (구현기록 98)
    r = _post(f"{OLLAMA_URL}/api/chat", timeout=180, headers=headers, json={
        "model": OLLAMA_MODEL, "stream": False, "think": False, "format": schema,
        "options": opts,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
    r.raise_for_status()
    body = r.json()
    used = body.get("prompt_eval_count") or 0
    if warn is not None and used >= CTX_TOKENS - out_tokens - 50:
        warn.append(f"LLM 입력이 한도({CTX_TOKENS}토큰)에 닿아 앞부분이 잘렸을 수 있음 (입력 {used}토큰)")
    return json.loads(body["message"]["content"])


def _post(url, **kw):
    """LLM 서버로 POST 한 번. 엔진 전체 요청 자리(_SLOTS)를 하나 잡고 보낸다 (구현기록 89).

    httpx.post를 그대로 부르므로 측정 도구(tools/measure_llm.py)가 httpx.post를 감싸 토큰을 세는 방식도 그대로 된다.
    """
    with _SLOTS:
        return httpx.post(url, **kw)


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
    """Bedrock 클라이언트를 한 번만 만든다(lru_cache). anthropic 패키지는 클라우드 모드에서만 불러온다."""
    from anthropic import AnthropicBedrockMantle  # 클라우드 모드에서만 필요
    return AnthropicBedrockMantle(aws_region=BEDROCK_REGION)


def _bedrock(system, user, schema, out_tokens):
    """Bedrock(Claude)으로 한 번 묻는다. call_llm이 LLM_PROVIDER=bedrock일 때 부른다.

    스키마는 _strict로 엄격하게 바꿔 보낸다 (구현기록 6). 거절(refusal)이나 길이 끊김(max_tokens)이면 예외.
    아직 실제 계정으로 시험하지 못했다 (구현기록 6).
    """
    with _SLOTS:  # 엔진 전체 요청 자리 (구현기록 89)
        resp = _bedrock_client().messages.create(
            model=BEDROCK_MODEL, max_tokens=max(16000, out_tokens * 2), system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": BEDROCK_EFFORT, "format": {"type": "json_schema", "schema": _strict(schema)}})
    if resp.stop_reason == "refusal":
        raise RuntimeError("Bedrock 모델이 응답을 거절함")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("Bedrock 응답이 max_tokens에서 끊김")
    return json.loads(next(b.text for b in resp.content if b.type == "text"))


def _openai_post(url, headers, body):
    """OpenAI로 POST. 429·5xx면 쉬었다가 두 번까지 다시 보낸다 (구현기록 89, #71 리뷰).

    왜: 동시에 묻기(LLM_PARALLEL)를 켜면 분당 한도(429)에 걸리기 쉽고, 예전엔 한 번 실패하면
        그 판정 단계(메시지 판정 등)가 통째로 "측정 불가"가 됐다.
    기다림: Retry-After 헤더(초)가 있으면 그 값(RETRY_AFTER_MAX까지), 없으면 RETRY_WAITS(1초, 2초).
    시간 초과·연결 오류는 다시 보내지 않는다(이미 180초를 기다렸고, 예외는 부르는 쪽이 "측정 불가"로 처리).
    돌려주는 값: 마지막 응답(다 실패하면 마지막 429·5xx 응답 그대로 → _openai가 오류로 바꿈)
    """
    for wait in (*RETRY_WAITS, None):
        r = _post(url, timeout=180, headers=headers, json=body)
        if r.status_code not in RETRY_STATUS or wait is None:
            return r
        time.sleep(_retry_after(r, wait))
    return r


def _retry_after(r, default):
    """응답의 Retry-After(초)를 0~RETRY_AFTER_MAX로, 없거나 숫자가 아니면 default."""
    try:
        return min(RETRY_AFTER_MAX, max(0.0, float((getattr(r, "headers", None) or {}).get("retry-after"))))
    except (TypeError, ValueError):
        return default


def _error_kind(r):
    """OpenAI 오류 본문에서 종류·코드·칸 이름만 꺼낸다. 예: " (invalid_request_error, param=response_format)"

    message는 넣지 않는다: 429 message엔 조직 번호(org-…), 401 message엔 키 조각이 들어 있다 (구현기록 88·89).
    본문이 JSON이 아니면 빈 글자.
    """
    try:
        e = r.json().get("error") or {}
    except Exception:
        return ""
    parts = [str(e[k])[:60] for k in ("type", "code") if e.get(k)]
    if e.get("param"):
        parts.append(f"param={str(e['param'])[:60]}")
    return f" ({', '.join(parts)})" if parts else ""


def _openai(system, user, schema, temperature, out_tokens, warn=None, seed=None):
    """OpenAI(같은 형식 서버 포함)로 한 번 묻는다. call_llm이 LLM_PROVIDER=openai일 때 부른다.

    스키마는 _strict로 엄격하게 바꿔 json_schema(strict)로 보낸다. 거절·길이 끊김이면 예외.
    temperature를 받지 않는 모델(추론형)이면 400이 오므로 temperature 없이 한 번 더 보내고, 그 뒤로는 처음부터 뺀다.
    429·5xx는 _openai_post가 쉬었다가 두 번까지 다시 보낸다.
    오류 문구에는 응답 본문을 넣지 않는다(_error_kind, 구현기록 88·89).
    """
    global _no_temperature
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("OPENAI_API_KEY가 없음 (LLM_PROVIDER=openai)")
    body = {"model": OPENAI_MODEL, "max_completion_tokens": max(4096, out_tokens * 2),
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": _strict(schema)}}}
    if not _no_temperature:
        body["temperature"] = temperature
    if seed is not None:
        body["seed"] = seed  # OpenAI는 "최대한 같게"(보장 아님) (구현기록 98)
    if OPENAI_REASONING:  # 추론형 모델만. 생각 토큰도 max_completion_tokens 안에 들어가 길면 답이 끊긴다
        body["reasoning_effort"] = OPENAI_REASONING
    headers = {"Authorization": f"Bearer {key}"}
    url = f"{OPENAI_URL}/chat/completions"
    r = _openai_post(url, headers, body)
    if r.status_code == 400 and "temperature" in body and "temperature" in r.text:
        _no_temperature = True  # 다음 호출부터는 처음부터 뺀다 (구현기록 89)
        body.pop("temperature")
        r = _openai_post(url, headers, body)
    if r.status_code != 200:
        # 401·403(키 틀림·권한 없음): OpenAI가 본문에 키 앞부분·끝 4자리("sk-proj-****abcd")를 되돌려 준다(구현기록 88, 11/23 키 노출 공지)
        if r.status_code in (401, 403):
            raise RuntimeError(f"OpenAI 오류 HTTP {r.status_code}: 키가 틀렸거나 권한 없음 (OPENAI_API_KEY 확인)")
        # 그 밖의 오류도 본문(message)은 넣지 않는다: 429 본문엔 조직 번호(org-…)가 들어가고, 이 문구는
        # 리포트 warnings로 남는다(구현기록 89, #71 리뷰). 원인을 알 수 있게 오류 종류·코드·칸 이름만 꺼낸다
        raise RuntimeError(f"OpenAI 오류 HTTP {r.status_code}{_error_kind(r)}")
    res = r.json()
    ch = res["choices"][0]
    if ch["message"].get("refusal"):
        raise RuntimeError("OpenAI 모델이 응답을 거절함")
    if ch.get("finish_reason") == "length":
        raise RuntimeError("OpenAI 응답이 길이 한도에서 끊김")
    used = (res.get("usage") or {}).get("prompt_tokens") or 0
    if warn is not None and used >= CTX_TOKENS - out_tokens - 50:
        warn.append(f"LLM 입력이 한도({CTX_TOKENS}토큰)에 닿음 (입력 {used}토큰)")
    return json.loads(ch["message"]["content"])


# ── 공통 도구 ─────────────────────────────────────────────
def _numbers(text):
    """글 속 아라비아 숫자를 모두 꺼낸다. 예: "평균 336음절, 97%" → [336.0, 97.0]"""
    return [float(x) for x in re.findall(r"\d+(?:\.\d+)?", text)]


def norm(t):
    """비교용으로 한글·영문·숫자만 남긴다(띄어쓰기·문장부호 제거). 인용 확인을 띄어쓰기 차이에 흔들리지 않게 한다."""
    return re.sub(r"[^0-9A-Za-z가-힣]", "", normalize("NFC", t))


def locate(quote, sentences, min_len=4):
    """인용이 들어 있는 문장의 시작 시각. 없으면 None.

    LLM이 "말했다"며 낸 인용이 전사문에 정말 있는지 확인하는 핵심 장치다(지어낸 인용 방지).
    입력: 인용, 전사문 문장 [{start, text}], 최소 길이(norm 뒤 글자 수, 너무 짧은 인용은 우연히 맞으므로 거부)
    출력: 그 문장의 시작 초 / None
    한 문장 안에서 먼저 찾고, 없으면 문장 경계에 걸친 인용도 찾는다(이어 붙인 전사문에서 위치를 거꾸로 계산).
    """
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
    """인용이 글(문서·슬라이드·대답) 안에 그대로 있는가. 띄어쓰기·문장부호는 무시한다.

    입력: 인용, 찾을 글, 최소 길이 / 출력: True·False. 시각이 필요 없는 문서용 locate.
    """
    q = norm(quote)
    return len(q) >= min_len and q in norm(text)


def fmt_sents(sentences, offset=0):
    """전사문을 LLM에 넣을 모양으로: "1. (12초) 문장" 줄들. 시각을 같이 보여 줘야 위치 판단을 할 수 있다."""
    return "\n".join(f"{offset + i + 1}. ({s['start']:.0f}초) {s['text']}" for i, s in enumerate(sentences))


def chunks(sentences, max_tokens):
    """전사문 문장을 입력 한도에 맞는 묶음으로 나눈다. 앞 묶음의 끝 2문장을 다음 묶음에 겹쳐 둔다.

    입력: 문장 목록, 묶음당 토큰 한도 / 출력: [[문장, ...], ...]
    겹쳐 두는 이유: 묶음 경계에 걸친 말을 놓치지 않으려고 (구현기록 2). 문장마다 번호·시각 몫으로 8토큰을 더 잡는다.
    """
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
    """코칭 문장에 써도 되는 숫자 모음: 규칙 점수, 지표 값·기준, 구간 지적의 숫자와 시각, 1~5점.

    입력: 항목(score_items 결과), 구간 지적 / 출력: 숫자 집합. _verified가 이 집합과 대조한다.
    """
    known = set()
    for it in items.values():
        if it["rule_score"] is not None:
            known.add(round(it["rule_score"], 1))
        for p in it["parts"]:
            known.update(_numbers(p["value_text"]))
            known.update(_numbers(p["target"]))
            # 지표 이름 속 숫자도 측정 정의라 써도 된다. 예: "문장 중간 긴 멈춤(1.5초+)"의 1.5.
            # 예전엔 빠져서 이름을 그대로 옮긴 맞는 문장까지 "측정값에 없는 숫자"로 표시됐다(구현기록 83, 모델 4개 모두에서 나옴)
            known.update(_numbers(p.get("label", "")))
    for f in findings:
        known.update(_numbers(f["text"]))
        known.update({round(f["start"]), round(f["end"])})  # "30~40초" 같은 구간 시각
    known.update({1, 2, 3, 4, 5})
    return known


def _verified(text, known):
    """글 속 숫자가 모두 실제 측정값인가. LLM이 숫자를 지어내지 않았는지 본다.

    입력: 코칭 문장, _known_numbers 집합 / 출력: (모두 맞나, 맞지 않은 숫자 목록)
    허용 오차: 값의 6% 또는 0.1 중 큰 쪽(반올림 차이 허용). 근거 기록 없음(설계값).
    맞지 않으면 리포트에 "확인 안 됨"으로 표시한다(문장은 지우지 않음).
    """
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
comment와 tip은 그 항목의 '집중 지표'(코드가 고른 가장 약한 지표)만 말한다. comment에는 집중 지표의 이름과 값을, tip에는 그 지표를 고치는 행동 하나와, 같은 항목의 구간이 있으면 그 시각(예: 30~40초)을 넣어라. 다른 항목의 지표는 쓰지 않는다(예: 전달력 tip에서 말 속도 이야기 금지).
종합 평가(summary)는 점수가 있는 항목만 평가한다. '점수 없음(측정 불가)' 항목을 잘했다·만점이라고 쓰지 마라. 언급하려면 측정하지 못했다고만 쓴다.
규칙: 측정값에 없는 숫자를 지어내지 마라. 숫자를 쓰면 주어진 값을 그대로 쓴다. 한국어 존댓말로 짧게 쓴다."""


# 지표 이름의 첫 낱말 중 너무 일반적이라 "그 지표를 가리킨다"고 보기 어려운 것 (예: '평균 발화 속도'의 '평균').
# _names_rule_metric이 이 낱말만으로는 이중 감점이라고 보지 않는다 (구현기록 33)
GENERIC_HEADS = {"평균", "빠른", "문장", "작게", "청중", "구성", "대본", "발음", "말끝"}


def _names_rule_metric(reason, item):
    """조정 이유가 그 항목의 규칙 지표(예: '손짓한 시간 비율 1%')를 가리키는가.

    왜: 지표 값은 이미 규칙 점수에 들어 있다. AI가 같은 값을 이유로 ±1을 더 하면 같은 이유로 두 번 깎는 것이다
    (영상 5 "손짓 1%"로 톤앤매너 −1, 영상 4 "미소 1%"로 −1 — 구현기록 33).
    입력: AI가 쓴 조정 이유, 항목(parts: 지표 목록) / 출력: True면 조정을 버린다.
    판단 방법(셋 중 하나라도 맞으면 True)
    1. 지표 이름(괄호 뺀 전체 또는 앞 두 낱말, 3글자 이상)이 이유에 나온다
    2. 지표 이름 첫 낱말의 어간(예: '손짓한' → '손짓')이 나온다. 단 GENERIC_HEADS는 빼고
    3. 지표 값(예: '1%')과 지표 첫 낱말이 함께 나온다
    시험: "손짓한 시간 비율이 1%로…", "미소가 거의 없어…" → True / "어투가 지나치게 가볍고…", "강조를 위한 의도적 멈춤…" → False
    """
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


# 조정 이유가 구간을 가리키는 표현: "20~30초", "0:20", "1분 10초", "구간"
SEGMENT_REF = re.compile(r"\d+\s*[~∼\-–]\s*\d+\s*초|\d+:\d{2}|\d+\s*분\s*\d+\s*초|구간")


def _names_finding(reason, findings):
    """조정 이유가 10초 구간 지적을 가리키는가.

    왜: 구간 지적은 점수에 넣지 않기로 했다(본인 평소 대비 순간이라 항목 점수와 기준이 다름, 진행기록 79).
    그런데 AI가 "20~30초 구간에서 아래쪽을 8초 봤어요"처럼 구간 지적을 이유로 −1을 하면 같은 근거로 두 번 깎는다
    (영상 9 실제 재분석에서 시선·안정감 4.9 → 3.9, 진행기록 109 → 구현기록 47).
    입력: AI가 쓴 조정 이유, 구간 지적 목록 / 출력: True면 조정을 버린다.
    판단(둘 중 하나): ① 구간을 가리키는 표현(SEGMENT_REF) ② 구간 지적 문장의 괄호 앞부분(띄어쓰기 빼고 5글자 이상, 예: "말이빨라요")이 그대로 나옴
    """
    r = reason or ""
    if not r:
        return False
    if SEGMENT_REF.search(r):
        return True
    nr = norm(r)
    for f in findings or []:
        head = norm(re.sub(r"\(.*", "", f.get("text", "")))
        if len(head) >= 5 and head in nr:
            return True
    return False


def _trim_transcript(sentences, findings, max_tokens):
    """코칭에 넣을 전사문. 길면 앞·뒤와 지적 구간 주변 문장만 남긴다.

    입력: 전사문 문장, 구간 지적, 넣을 수 있는 토큰 수 / 출력: (글, 잘랐는지)
    남기는 것: 앞 25문장, 뒤 15문장, 구간 지적 시각 ±5초 문장. 빠진 곳은 "(… 중략 …)" (구현기록 2).
    25·15·5초는 근거 기록 없음(설계값).
    """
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


def _other_item_metric(text, iid, items):
    """문장이 다른 항목의 지표 이름(괄호 뺀 앞 두 낱말, 3글자 이상)을 말하는가. 출력: 걸린 지표 이름 목록.

    예: 전달력 tip "말 속도를 줄이세요"는 발화 속도의 '평균 발화 속도'와 겹치지 않지만 '빠른 구간 비율' 같은 이름이 나오면 걸린다.
    자기 항목에도 같은 이름이 있으면 빼서, 같은 말을 쓰는 지표가 두 항목에 있을 때 잘못 걸지 않는다.
    """
    t = norm(text or "")
    own = {norm("".join(re.sub(r"\(.*?\)", "", p["label"]).split()[:2])) for p in items.get(iid, {}).get("parts", [])}
    hit = []
    for k, it in items.items():
        if k == iid:
            continue
        for p in it.get("parts", []):
            key = norm("".join(re.sub(r"\(.*?\)", "", p["label"]).split()[:2]))
            if len(key) >= 3 and key not in own and key in t:
                hit.append(p["label"])
    return hit


# 칭찬·점수 표현: 점수 없는 항목과 한 문장에 함께 나오면 "측정 안 한 항목을 평가했다"고 본다 (구현기록 94)
PRAISE = re.compile(r"만점|5(\.0)?\s*점|훌륭|완벽|우수|뛰어|좋|잘\s*(하|했|되|됐|유지)|안정적|자연스럽")


def _unscored_keys(it):
    """점수 없는 항목을 가리키는 말: 항목 이름 전체와 '·'로 나눈 조각(2글자 이상). 예: '시선·안정감' → 시선안정감·시선·안정감"""
    label = it.get("label", "")
    keys = {norm(label)} | {norm(x) for x in label.split("·")}
    return {k for k in keys if len(k) >= 2}


def _guard_unscored_summary(summary, items, checks):
    """종합 평가에서 점수 없는 항목을 칭찬·만점으로 쓴 문장을 지우고, 그 항목은 측정하지 못했다는 문장을 코드가 붙인다.

    왜(구현기록 94): 프롬프트에서 근거 줄을 뺐어도 AI가 다시 쓸 수 있다. 측정하지 않은 것을 잘했다고 하면 사용자가 그대로 믿는다.
    판단: 문장(. ! ? 로 나눔)에 점수 없는 항목 이름(_unscored_keys)과 PRAISE가 함께 있고, '측정'이라는 말이 없으면 지운다.
    한계: 지운 문장에 점수 있는 항목 이야기가 섞여 있으면 그것도 같이 빠진다. 지운 문장은 number_check에 남겨 확인할 수 있게 한다.
    출력: 고친 종합 평가 글. checks(목록)에 지운 문장을 더한다.
    """
    unscored = [it for it in items.values() if it.get("rule_score") is None]
    if not summary or not unscored:
        return summary
    sents = [x for x in re.split(r"(?<=[.!?。])\s+", summary.strip()) if x]
    kept, dropped = [], []
    for x in sents:
        nx = norm(x)
        names = any(k in nx for it in unscored for k in _unscored_keys(it))
        if names and PRAISE.search(x) and "측정" not in x:
            dropped.append(x)
        else:
            kept.append(x)
    if not dropped:
        return summary
    for x in dropped:
        checks.append(f"종합 평가: 점수 없는 항목을 평가한 문장을 지움 — {x[:80]}")
    names = ", ".join(it["label"] for it in unscored)
    josa = "은" if (ord(names[-1]) - 0xAC00) % 28 else "는"  # 마지막 글자 받침 여부(한글 음절이 아니면 '는'으로 읽힘)
    kept.append(f"{names}{josa} 이번에 측정하지 못해 점수에 넣지 않았어요.")
    return " ".join(kept)


def coach(items, findings, sentences, title, extra=None, warn=None):
    """코칭: 항목별 설명(comment)·다음 리허설에 할 일(tip)·종합 평가·예상 질문을 쓰고, 항목 점수를 ±1까지 조정한다.

    입력
    - items: 규칙으로 낸 항목 점수 {id: {label, rule_score, evidence, parts, missing}} (scoring.score_items)
    - findings: 10초 구간 지적 / sentences: 전사문 문장 / title: 발표 제목
    - extra: {"materials": [질문 재료 문장], "expert": [이전 회차 전문가 의견 문장], "personas": [평가위원 관점],
              "expert_items": [항목별 전문가 의견]}
    - warn: 경고 리스트
    출력: {summary, questions(최대 5개), number_check(확인 목록), expert_followup, model}
          그리고 items를 그 자리에서 고친다: score, llm_adjust, adjust_reason, comment, tip, (있으면) adjust_dropped·*_unverified

    AI는 한 번만 묻는다(다수결 아님, temperature 0.2). 코드가 확인·막는 것
    - 조정은 −1/0/+1만(스키마 enum + 코드로 한 번 더 자름). 구성(structure)은 조정 금지(이미 LLM 체크로 낸 점수)
    - 조정 이유가 규칙 지표면 조정을 버림(_names_rule_metric, 구현기록 33), 구간 지적이면 버림(_names_finding, 구현기록 47)
    - comment·tip 속 숫자가 측정값에 없으면 "확인 안 됨"(_verified)
    - 평가위원 관점은 목록 안에서만 고르게 스키마를 바꿈(지어낸 '기계공학 전문가' 방지, 구현기록 11)
    - "나아졌나" 판정 결과(expert_followup)는 번호가 맞는 것만 남긴다. 회차 비교의 최종 판단은 코드가 한다(구현기록 20)
    실패하면: call_llm 예외가 그대로 올라간다(pipeline이 처리).
    """
    extra = extra or {}
    # ── 1) 프롬프트 머리: 항목별 규칙 점수와 근거 지표, 규칙이 찾은 구간, 질문 재료·전문가 의견
    lines = []
    for iid, it in items.items():
        if it["rule_score"] is None:
            # 점수가 없는 항목(구현기록 94): 예전엔 "규칙 점수 None/5"와 함께 잰 지표 한두 개의 "→ 5.0점" 근거를 넣었다.
            # AI가 이를 '만점'으로 읽어 총평에 "시선·안정감, 톤앤매너는 모두 만점"이라고 썼다(11/24 영상 9 A 조건,
            # 동작 감지 없음). 이제 점수 없음만 알리고 근거 줄은 넣지 않는다.
            lines.append(f"[{iid}] {it['label']} 점수 없음(측정 불가: {', '.join(it['missing']) or '재료 없음'}) — 평가하지 마라")
            continue
        lines.append(f"[{iid}] {it['label']} 규칙 점수 {it['rule_score']}/5")
        lines += [f"  - {e}" for e in it["evidence"]]
        # 집중 지표: 코드가 점수를 낼 때 고른 것(scoring.pick_focus). AI는 이 지표로 문장만 쓴다 (팀 요청 4절 9번, 구현기록 35·86)
        # 항목 점수가 없거나 가장 낮은 지표도 만점이면 focus가 없다 → 프롬프트에도 안 넣는다
        w = it.get("focus")
        if w:
            lines.append(f"  * 집중 지표: {w['label']} {w['value_text']} ({w['target']})")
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
    # ── 2) 남은 한도만큼 전사문 넣기(길면 앞·뒤·지적 구간 주변만)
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
    # ── 3) AI에 한 번 묻기
    out = call_llm(SYSTEM, user, schema, out_tokens=3000, warn=warn, seed=SEED)  # 같은 리포트면 같은 ±1·문장 (구현기록 98)

    # ── 4) 항목마다 조정 확인(±1, 구성 금지, 이중 감점 버림) → 점수 확정, 문장 속 숫자 대조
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
        # 구간 지적을 이유로 한 조정도 버린다 (구간은 점수에 넣지 않음, 구현기록 47)
        elif adj and _names_finding(reason, findings):
            it["adjust_dropped"] = {"adjust": adj, "reason": reason}
            checks.append(f"{it['label']}: 구간 지적을 이유로 한 조정 {adj:+d}을 버림 — {reason[:60]}")
            adj = 0
        it["llm_adjust"] = adj
        it["adjust_reason"] = reason if adj else ""
        it["score"] = max(1.0, min(5.0, math.floor((it["rule_score"] + adj) * 10 + 0.5 + 1e-9) / 10))  # scoring.round1과 같은 사사오입
        for field in ("comment", "tip"):
            ok, bad = _verified(x.get(field, ""), known)
            it[field] = x.get(field, "")
            if not ok:
                it[field + "_unverified"] = bad
                checks.append(f"{it['label']} {field}: 측정값에 없는 숫자 {bad}")
            other = _other_item_metric(it[field], x.get("id"), items)
            if other:  # 다른 항목 지표 이야기가 섞임: 지우지는 않고 표시만 (화면·백엔드가 고를 수 있게)
                it[field + "_offtopic"] = other
                checks.append(f"{it['label']} {field}: 다른 항목 지표({', '.join(other)}) 언급")
    # ── 5) 예상 질문(최대 5개, 성향은 우호/중립/공격만)과 전문가 의견 후속(번호가 맞는 것만)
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
    summary = _guard_unscored_summary(out.get("summary", ""), items, checks)
    return {"summary": summary, "questions": qs, "number_check": checks,
            "expert_followup": follow, "model": LLM_MODEL}


# ── 판정형 질문 (나눠 묻기 + 다수결) ───────────────────────
def _ask_views(system, schema, build_user, views, warn, votes, temperature=0, seed_offset=0):
    """views: [(key, sentences)] 를 각각 votes번 묻는다. 반환 {key: [응답, ...]}.
    한 view가 한도를 넘으면 더 잘게 나눠 묻는다.

    판정형 질문(구성 체크·메시지 전달)의 공통 묻기 장치.
    입력: system·schema, build_user(문장 묶음 → 사용자 입력 글을 만드는 함수), views, warn, votes(묻는 횟수), temperature
    출력: {key: [(묶음 문장, 응답), ...]} — 묶음 순서대로, 묶음마다 votes개씩 (그래서 i // votes = 묶음 번호, i % votes = 몇 번째 판단)
    다수결(votes>1)이면 temperature 0.3: 0이면 같은 답만 세 번 나와 다수결의 의미가 없다 (구현기록 3).
    한 묶음이 그래도 너무 길면(InputTooLong) 그 묶음은 건너뛰고 경고만 남긴다.
    seed_offset: 표가 갈려 더 물을 때(judge_structure) 앞의 판단과 다른 시드를 쓰려고. 3표 뒤 2표 더 → 시드 +3·+4 (구현기록 99)
    """
    res = {}
    room = budget(2048, system) - est_tokens(build_user([])) - 50
    # 물을 것을 먼저 다 모은다: (key, 묶음) × votes, 순서 = 묶음 순서대로 묶음마다 votes개 (예전 이중 반복과 같은 순서)
    jobs = []
    for key, sents in views:
        parts = chunks(sents, max(room, 300))
        if len(parts) > 1 and warn is not None:
            warn.append(f"전사문이 길어 {len(parts)}묶음으로 나눠 판단함 ({key})")
        # 세 번째 값 = 몇 번째 판단인지(v). 시드를 SEED+v로 줘서 판단끼리는 다르고 다시 돌리면 같게 (구현기록 98)
        jobs += [(key, part, v) for part in parts for v in range(votes)]
    temp = temperature if votes == 1 else 0.3

    def ask(job):
        key, part, v = job
        try:
            return call_llm(system, build_user(part), schema, temperature=temp, warn=warn,
                            seed=None if SEED is None else SEED + seed_offset + v)
        except InputTooLong as e:
            if warn is not None:
                warn.append(f"LLM 입력이 너무 김, 이 묶음은 판단하지 않음: {e}")
            return None

    if PARALLEL in ("votes", "all") and len(jobs) > 1:
        # 동시에 보내도 결과는 jobs 순서대로 받는다(map) → i // votes 규칙이 그대로. 다른 예외는 예전처럼 위로 올라간다
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(MAX_CONCURRENCY, len(jobs))) as ex:
            answers = list(ex.map(ask, jobs))
    else:
        answers = [ask(j) for j in jobs]
    for (key, part, _), a in zip(jobs, answers):
        if a is not None:
            res.setdefault(key, []).append((part, a))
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
    """이유 문장에 일본어·한자가 섞이면 비운다(작은 모델이 가끔 그렇게 답함, 결정기록 4). 판정 결과는 그대로 둔다."""
    return "" if re.search(r"[぀-ヿ一-鿿]", reason or "") else reason  # 작은 모델이 가끔 일본어·한자로 답함


def _marker_check(c, sentences):
    """단어 목록으로 세는 체크 (차례·전환 표지). 문장 앞머리에 나온 것만, 문장당 한 번 센다.

    LLM을 쓰지 않는 구성 체크(S3 근거를 차례로, S4 전환 알림). AI가 전사문에 없는 "첫째/둘째"를 있다고 답해서 규칙으로 바꿨다(결정기록 4).
    표지를 문장 어디서나 세면 "두 팀에서 먼저 시범 운영"의 '먼저'도 잡혀서 앞머리만 본다(결정기록 4).
    입력: 체크 {id, label, markers(표지 단어), min_count(최소 몇 곳)}, 전사문 문장
    출력: judge_structure와 같은 모양의 결과 (method="rule", 표지가 나온 곳과 시각)
    문장 앞 10글자만 본다. 앞의 "음·어·그" 같은 군말은 떼고 본다.
    """
    def head(t):  # 문장 앞머리만 본다 ("두 팀에서 먼저 시범 운영"의 '먼저'는 차례 표지가 아님)
        """문장 앞의 군말(음·어·그·저기·자)을 떼고 앞 10글자를 돌려준다."""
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
    넘으면 start=앞 30%, end=끝 25%, any=전체(묶음으로 나눔)로 따로 묻는다.

    입력: 체크 목록(where: start/end/any), 전사문, 입력 한도 / 출력: [(범위 이름, 문장들, 그 범위의 체크들)]
    한 번에 묻게 한 이유: 세 묶음 × 3표 = LLM 9번이라 분석이 15분 걸렸다 (구현기록 9).
    앞 30%·끝 25%는 구성 체크 규칙(결정기록 4)에서 온 값. 근거 수준은 설계값.
    """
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


# 인사·맺음말 — 이것만 있는 인용은 구성 체크의 근거로 안 친다 (구현기록 99).
# 왜: 재평가 진단에서 S5(마무리에서 핵심·요청 반복)를 "Thank you for listening." 인용으로 9번 중 6번 통과시킴.
#     인용 확인(locate·위치)은 "그 말이 그 자리에 있다"만 보장해서, 내용이 기준과 안 맞는 인사를 못 걸렀다.
# "감사"는 인사 꼴(감사합니다·드립니다·했습니다)만 — "보안 감사·감사 결과"(audit)의 감사는 지우지 않게 (PR #95 리뷰)
# 방법: 인용에서 아래 표현을 지우고 남은 글자(norm 뒤)가 CLOSING_MIN_LEFT 미만이면 "인사·맺음말만 있음"으로 거절.
#       남은 글자가 있으면("감사합니다. 승인을 부탁드립니다") 그대로 둔다 — 인사와 요청이 같이 있는 인용은 통과 가능.
# 기준값 6글자: 한국어 짧은 요청("승인부탁드립니다" 8자)은 남고, "여러분"(3자) 같은 부스러기는 걸리는 정도. 근거 기록 없음(설계값)
CLOSING_PHRASES = re.compile(
    r"(감사(합니다|드립니다|했습니다)|고맙습니다|들어\s*주셔서|경청(해\s*주셔서)?|발표를?\s*(마치겠습니다|마칩니다|시작하겠습니다)"
    r"|이상입니다|질문\s*(있으시면|받겠습니다)|안녕하세요|반갑습니다|여러분"
    r"|thank\s*you(\s*(so|very)\s*much)?|thanks|for\s*(listening|your\s*attention)|that'?s\s*all|hello|good\s*(morning|afternoon))",
    re.I)
CLOSING_MIN_LEFT = 6
# 표가 갈렸을 때(2:1) 더 물을 표 수. 3표 다수결은 한 표만 바뀌어도 결과가 뒤집혀 재평가 때 흔들렸다(구현기록 97·98).
# 갈린 경우에만 2표 더 → 5표 다수결. 안 갈리면 추가 호출 0. 0이면 예전과 같음 (구현기록 99)
EXTRA_VOTES = max(0, int(os.environ.get("LLM_EXTRA_VOTES", "2")))


def closing_only(quote):
    """인용이 인사·맺음말뿐이면 True (구현기록 99). 예: "Thank you for listening." → True, "감사합니다. 예산 승인을 부탁드립니다" → False"""
    return len(norm(CLOSING_PHRASES.sub("", quote))) < CLOSING_MIN_LEFT


def judge_structure(sentences, checks, duration, title, warn=None, votes=None):
    """구성 체크(결론 먼저·근거 차례·전환 알림·끝에서 반복 등)를 판정한다. 결과는 구성 점수가 되지만 종합 점수에는 넣지 않는다.

    입력: 전사문 문장, 체크 목록(rubric.json의 구성 항목: id, label, rule, where, method), 발표 길이(초), 제목, warn, votes
    출력: {checks: [{id, label, pass, quote, t, reason, rejected, votes, unstable, method}], rate(통과 비율), model}

    AI 체크: votes번(기본 3) 물어 다수결. 한 번의 판단마다 코드가 확인한다
    - 인용이 전사문에 있나(locate) → 없으면 "인용이 전사문에 없음"
    - 위치: where=start면 인용 시각이 앞 30% 안, where=end면 끝 25% 안 (결정기록 4)
    - 인용이 인사·맺음말뿐이면("Thank you for listening.") → "인사·맺음말만 있음" (closing_only, 구현기록 99)
    - 확인을 통과한 판단만 "통과 1표". 과반이면 통과. 표가 갈리면 unstable(리포트에 "판단 흔들림")
    - 갈린 체크가 있으면 EXTRA_VOTES표(기본 2) 더 물어 5표 다수결 (구현기록 99)
    - 다수결에서 졌으면 통과 인용을 보여 주지 않고 "다수결 n/m"으로 적는다
    규칙 체크(method="rule"): _marker_check로 센다(AI 안 씀).
    응답이 없으면 그 체크는 "응답 없음"으로 불통과.
    """
    votes = votes or VOTES
    if not sentences or not checks:  # 전사문이 비거나 체크가 없으면 판정할 수 없다(예전엔 IndexError·0으로 나누기, 구현기록 45)
        return {"checks": [{"id": c["id"], "label": c["label"], "pass": False, "quote": "", "t": None,
                            "reason": "", "rejected": "전사문 없음", "votes": [], "unstable": False,
                            "method": c.get("method", "llm")} for c in checks],
                "rate": 0.0 if checks else None, "model": LLM_MODEL}
    rule_res = {c["id"]: _marker_check(c, sentences) for c in checks if c.get("method") == "rule"}
    llm_checks = [c for c in checks if c.get("method") != "rule"]
    first, last = sentences[0]["start"], sentences[-1]["end"]
    span = max(last - first, 1e-6)
    answers = {c["id"]: [] for c in llm_checks}  # 체크마다 [(묶음 번호, 판단 번호, 응답)]
    asked = {c["id"]: 0 for c in llm_checks}  # 체크마다 물은 판단 수. 모델이 그 체크를 빠뜨린 판단은 예전처럼 불통과 1표
    room = budget(2048, STRUCTURE_SYSTEM) - 600

    def ask(cs_all, n, offset):
        """cs_all 체크를 범위별로 n번 묻고 answers에 판단 번호 offset부터 붙인다(더 묻기도 같은 함수)."""
        for where, view, cs in _views_for(cs_all, sentences, room):
            rules = "\n".join(f"{c['id']}. {c['label']}: {c['rule']}" for c in cs)
            build = lambda part, rules=rules: (f"발표 제목: {title}\n발표 길이: {duration:.0f}초\n\n체크 항목:\n{rules}\n\n전사문:\n"
                                               + fmt_sents(part))
            got = _ask_views(STRUCTURE_SYSTEM, STRUCTURE_SCHEMA, build, [(where, view)], warn, n, seed_offset=offset)
            want = {c["id"] for c in cs}
            for cid in want:
                asked[cid] = max(asked[cid], offset + n)
            for i, (part, out) in enumerate(got.get(where, [])):
                for x in out.get("checks", []):
                    if x.get("id") in want:
                        answers[x["id"]].append((i // n, offset + i % n, x))

    def tally(c):
        """체크 하나의 판단들을 코드로 확인(인용 있나, 위치 맞나, 인사뿐인가) → (표 목록, 대표 판단)."""
        per_vote = {}
        best = None
        for _, v, x in answers[c["id"]]:
            said = bool(x.get("pass"))
            t = locate(x.get("quote", ""), sentences) if said else None
            rel = (t - first) / span if t is not None else None
            why = ""
            if said and t is None:
                why = "인용이 전사문에 없음"
            elif said and closing_only(x.get("quote", "")):
                why = "인사·맺음말만 있음"  # 구현기록 99
            elif said and c.get("quote_must") and not re.search(c["quote_must"], x.get("quote", "")):
                # 기준표가 정한 표현이 인용에 없으면 거절 (구현기록 99). 예: R1 요청 — 8B가 "제가 상주하고 공유합니다" 같은
                # 발표자 약속을 요청으로 통과시켜, 요청 표현(요청·부탁·승인·주시기 바랍니다 등)이 인용에 있어야 하게 함
                why = c.get("quote_must_why", "기준 표현이 인용에 없음")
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
        vs = [per_vote.get(v, False) for v in range(asked[c["id"]])] if answers[c["id"]] else []
        return vs, best

    # ── 1) 범위별로 votes번 묻기 (전체가 한도 안이면 한 번에)
    ask(llm_checks, votes, 0)
    # ── 2) 표가 갈린 체크만 EXTRA_VOTES번 더 (구현기록 99). 다시 물을 때 갈린 체크만 넣어 프롬프트를 줄인다
    def is_split(c):
        vs = tally(c)[0]  # 한 번만 세기 (PR #95 리뷰)
        return 0 < sum(vs) < len(vs)
    split = [c for c in llm_checks if is_split(c)]
    if split and EXTRA_VOTES:
        ask(split, EXTRA_VOTES, votes)
    # ── 3) 다수결
    res = []
    for c in checks:
        if c["id"] in rule_res:
            res.append(rule_res[c["id"]])
            continue
        vs, best = tally(c)
        passed = bool(vs) and sum(vs) * 2 > len(vs)
        best = best or {"llm_pass": False, "pass": False, "quote": "", "t": None, "reason": "응답 없음", "rejected": ""}
        if not passed and best["pass"]:  # 다수결에서 졌으면 통과 인용을 내리지 않는다
            best = {**best, "pass": False, "rejected": f"다수결 {sum(vs)}/{len(vs)}"}
        res.append({"id": c["id"], "label": c["label"], **best, "pass": passed, "votes": vs,
                    "unstable": 0 < sum(vs) < len(vs), "method": "llm"})
    # 앞 체크가 불통과면 판단하지 않는 체크 (rubric requires, 구현기록 99). 예: R2 "요청이 구체적임"은 R1 "요청을 분명히 말함"이
    # 불통과인데 같은 약속 문장으로 통과한 일이 있어(재평가 진단, 영상9), 요청이 없으면 구체성도 불통과로 둔다
    by_id = {r["id"]: r for r in res}
    for c in checks:
        need = c.get("requires")
        # R2가 통과였든 1:2로 진(불통과지만 갈린) 경우든 같게 — 판단 자체를 안 한 것으로 (PR #99 리뷰)
        if need and need in by_id and not by_id[need]["pass"]:
            # 판단 자체를 안 한 것이라 "판단 흔들림"(unstable)도 끈다 — 원래 2:1이었어도 리포트에 흔들림이 남지 않게 (PR #95 리뷰)
            by_id[c["id"]].update({"pass": False, "rejected": f"{need} 불통과라 판단하지 않음", "quote": "", "unstable": False})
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
    """메시지의 낱말 중 인용(과 그 문장·다음 문장)에 나온 비율. 다른 내용을 인용하는 오판을 거른다 (구현기록 8).

    왜: 인용 확인은 "그 문장이 있다"만 보장한다. 8B 모델이 '개인정보'라는 같은 주제만 보고 다른 문장을 인용해 "전달함"이라고 한 적이 있다.
    입력: 메시지, 인용, 전사문, 인용 시각 / 출력: 0~1 비율. 낱말은 앞 2글자 기준(crosscheck.stems).
    """
    from .crosscheck import stems
    from .phonetic import read_english
    # 양쪽 영어 낱말을 한글 소리로 바꿔 센다: 메시지 "AI Agent" ↔ 전사문 "AI 에이전트"가 다른 낱말로 세지지 않게 (구현기록 40)
    ms = stems(read_english(message))
    if not ms:
        return 1.0
    i = next((k for k, s in enumerate(sentences) if s["start"] == t), None)
    ctx = quote + " " + " ".join(s["text"] for s in sentences[i:i + 2]) if i is not None else quote
    return len(ms & stems(read_english(ctx))) / len(ms)


# 메시지 전달로 인정하는 최소 낱말 겹침. 예전 0.3(예시 하나로 정한 값, 구현기록 8)은 바꿔 말하거나 나눠 말한 메시지를
# 빠뜨림으로 만들었다(11/27 녹화01 M2·M3, 시험 세트 배포 모델 34/50 → 0이면 41/50). 06에서 먼저 없앤 결정(구현기록 104)을
# 팀 저장소에 옮김(구현기록 114). 겹침 값(overlap)은 계속 계산해 리포트에 참고로 남기고, 지어낸 인용은 계속 막는다
MIN_OVERLAP = 0.0


# 메시지 숫자 확인에서 빼는 단위: 하나씩 들어 말하는 것을 세는 단위 (_missing_numbers 설명)
ENUM_UNITS = ("곳", "개")


# 발표 전체에서 메시지 숫자를 찾을 때 "같은 내용을 말한 문장"으로 볼 증거: 메시지에서 그 숫자 앞뒤 낱말 몇 개까지 볼지 [설계값].
# 3이면 "최소 목표 4,200명 대비"의 4,200명 → 최소·목표·대비, "8시간 기본연수 뒤 현장에" → 기본연수·현장… 처럼 그 숫자를 꾸미는
# 낱말이 들어온다. 더 넓히면 메시지의 다른 숫자 쪽 낱말까지 섞여 다른 맥락의 같은 숫자를 받아 줄 위험이 커진다 (구현기록 197)
NEAR_WORDS = 3
# 먼 길의 대상 확인에서 "바로 앞 낱말"로 치지 않는 사과·정정 말 (구현기록 203)
SAY_SORRY = re.compile(r"죄송|미안|정정|아니|다시|잘못")

# 고쳐 말함 사이말(메시지 숫자 확인 전용): "5,000명, 아 죄송합니다 6,000명"처럼 사과·정정 말이 끼면 앞 값은 철회한 값이다.
# crosscheck.CORRECTION_GAP(숫자 대조용)은 빈칸·쉼표·"아니"만 받아 이 꼴을 못 잡는다. 숫자 대조 규칙은 그대로 두고 여기서만 더한다.
# 정정 말이 하나 이상 있어야 한다(쉼표만 있는 "3개월, 6개월" 나열은 crosscheck 규칙대로만 본다) [설계값, 구현기록 197]
SAY_AGAIN_GAP = re.compile(r"^[\s,.…·]*(?:(?:아|어|음|아니|아니요|아니고|아니라|말고|죄송합니다|죄송해요|미안합니다|정정합니다|"
                           r"정정하겠습니다|정정|다시\s*말씀드리면|잘못\s*말씀드렸습니다|잘못\s*말했습니다)[\s,.…·]*)+$")

# 낱말 끝 서술어("교육한다"·"관리하겠습니다"·"보장합니다")를 떼서 "교육"·"관리"·"보장"으로 맞춘다. crosscheck.JOSA는 "합니다"만 뗀다 [설계값]
_VERB_END = re.compile(r"(하겠습니다|했습니다|합니다|한다|하는|하고|하며|하여|해서|하기|하면|할)$")


def _content_words(text, spans):
    """글의 내용 낱말 [(시작 자리, 낱말)]. spans = 숫자 자리 [(시작, 끝)] — 그 자리는 빈칸으로 가려 숫자를 낱말로 세지 않는다.

    낱말 다듬기: 한글·영문 2글자 이상 → 끝 조사(crosscheck.JOSA)·서술어 끝(_VERB_END) 떼기 → 흔한 말(crosscheck.STOP·
    search.STOP — "이상"·"모든"·"있습니다" 등)·단위 낱말(crosscheck.UNITS)·한 글자 빼기.
    앞 2글자(crosscheck.stems)나 두 글자 묶음(search.tokens)이 아니라 다듬은 낱말 전체로 비교한다: 10분 전사의
    "참여·협업 20%"(성과 평가 비율)가 메시지 "사각지대 참여자 비율 20%"와 앞 2글자 "참여"로 겹쳐 잘못 전달이 되는 것을 막으려고 (구현기록 197)
    """
    from . import crosscheck, search
    chars = list(text or "")
    for a, b in spans:
        chars[a:b] = " " * (b - a)
    out = []
    for m in re.finditer(r"[가-힣A-Za-z]{2,}", "".join(chars)):
        w = crosscheck.JOSA.sub("", m.group(0)) if len(m.group(0)) > 2 else m.group(0)
        w = _VERB_END.sub("", w) if len(w) > 3 else w
        w = w.lower()
        if len(w) < 2 or w in crosscheck.STOP or w in search.STOP or w in crosscheck.UNITS:
            continue
        out.append((m.start(), w))
    return out


def _final_numbers(text):
    """문장에서 말한 '숫자 + 단위' 중 고쳐 말해 철회한 앞 값을 뺀 것 [(값, 단위)].

    철회 판단: crosscheck._correction(숫자 대조와 같은 규칙: "200통, 아니 300통", "2분이 2시간씩") 또는 같은 단위 두 숫자 사이가
    사과·정정 말뿐(SAY_AGAIN_GAP: "5,000명, 아 죄송합니다 6,000명"). 고친 뒤 값(6,000명)은 남는다 (구현기록 167·197)
    """
    from . import crosscheck
    nums = crosscheck._said_numbers(text)
    out = []
    for i, x in enumerate(nums):
        nxt = nums[i + 1] if i + 1 < len(nums) else None
        if crosscheck._correction(text, nums, i):
            continue
        if nxt and nxt["unit"] == x["unit"] and SAY_AGAIN_GAP.match(text[x["b"]:nxt["a"]]):
            continue
        out.append((x["v"], x["unit"]))
    return out


def _missing_numbers(message, quote, sentences, t, found=None):
    """메시지에 든 '숫자 + 단위' 중 발표에서 말했다고 볼 수 없는 것의 원문 조각 목록. 메시지에 숫자가 없으면 [].

    왜: 낱말 겹침을 끈 뒤 "일부만·주제만" 말한 것을 거를 장치가 AI 판단뿐이었다. 11/27 녹화01에서 M5 "정답률 90%에
        못 미치는 항목은 확대하지 않는다"를 '90%' 없이 말했고(인용 "기대에 못 미치는 항목은 확대하지 않습니다"),
        M6 "대기 시간을 7분에서 3분 안쪽으로"를 주제만 말했는데(인용 "대기 시간이 길다는 불만") AI는 둘 다 전달로 봄
        (구현기록 105 끝·114). 제안 발표의 메시지는 숫자가 약속의 핵심이라, 숫자를 빼면 전달이 아니다
    방법: crosscheck.numbers_in으로 메시지·문맥의 숫자를 읽어(한글 숫자 "여섯 달" = 6개월, "구십 퍼센트" = 90%,
        "일 년" = 1년) 값과 단위가 같은 것을 아래 두 길 중 하나로 찾으면 "말함"이다.
        ① 창 안: 인용 + 인용 문장 앞 3문장·뒤 3문장. 처음엔 앞뒤 1문장이었는데 시험 세트(tools/message_testset.py)에서
          나눠 말한 메시지(두 문장 사이에 다른 문장 2개)의 숫자를 놓쳐 맞게 전달한 것을 빠뜨림으로 만듦(2건, 구현기록 114)
        ② 발표 전체 + 공유 낱말 (구현기록 197): 창 밖이라도 발표 어느 문장이든 같은 값·같은 단위가 있고(고쳐 말해 철회한 앞 값은
          빼고 최종 값만 — _final_numbers), 그 문장이 메시지에서 그 숫자 앞뒤 NEAR_WORDS개 내용 낱말(_content_words) 중
          하나 이상을 그대로 가지고 있으면 인정한다.
          왜: 12/2 재시험(디지털새싹 확장 15칸, docs/LLM후보_재시험_1202.md)에서 "최소 목표 4,200명"은 발표 앞부분,
          "6,000명·143%"는 뒷부분에 흩어져 있어, AI가 "전달"이라 답하고 인용도 맞는데 세 모델 모두 4~6칸을 '부분'으로 깎음.
          왜 그냥 발표 전체가 아닌가: 같은 숫자가 다른 맥락에 나오면(10분 전사의 성과 배점 "참여·협업 20%" ↔ 메시지 "사각지대
          참여자 비율 20%") 말하지 않은 메시지를 "전달"로 만든다. 잘못 전달이 가장 해로운 오류라 같은 내용이라는 증거(공유 낱말)를 함께 요구
        - 값 1("한 곳", "1개")과 100%는 보지 않는다. "하나의 저장소로", "모든 통화를"처럼 숫자 없이 말하는 게 보통이라
          (시험 세트 2건 잘못 빠뜨림). 약속의 핵심인 숫자(90%, 7분→3분, 370통)는 이런 말로 바꾸기 어렵다
        - 곳·개(ENUM_UNITS)는 보지 않는다. "세 곳에서 같은 답"을 "전화든 누리집이든 메신저든"처럼 하나씩 들어 말하면
          숫자가 없다(11/27 녹화01 M2 — 정답 전달인데 빠뜨림으로 나옴, 구현기록 114)
        - "백 개 중 아흔다섯 개" = 95% 같은 비율 바꿔 말하기는 못 읽는다(시험 세트 1건 잘못 빠뜨림, 남은 한계)
    found: dict를 넘기면 찾은 숫자마다 어느 길로 찾았는지 적는다(디버그용) —
        {원문 조각: {"how": "창 안"}} 또는 {원문 조각: {"how": "발표 전체", "t": 문장 시각, "shared": [공유 낱말]}}
    """
    from .crosscheck import _said_numbers, _scan, numbers_in
    scanned = [(v, u, f, a, b) for v, u, f, a, b in _scan(message)
               if v != 1 and not (u == "%" and v == 100) and u not in ENUM_UNITS]
    if not scanned:
        return []
    i = next((k for k, s in enumerate(sentences) if s["start"] == t), None)
    # 인용 위치를 찾았으면 인용 글은 따로 넣지 않는다: 인용은 그 문장의 일부라, 정정 앞에서 잘린 인용("취약계층 교육은 6000명")을
    #   별도 발화처럼 넣으면 철회한 6000이 최종 값으로 되살아났다(지원 님 #220 재리뷰, 구현기록 204). 원래 전사 문장으로 판단한다
    pieces = [s["text"] for s in sentences[max(0, i - 3):i + 4]] if i is not None else [quote]
    ctx = " ".join(pieces)
    have = numbers_in(ctx)
    # 창 안에서도 고쳐 말해 철회한 앞 값은 뺀다(지원 님 #220 리뷰: "6000명, 아 죄송합니다 4200명으로 정정"의 6000을 인정하던 길).
    #   철회된 값이 창 안 다른 곳에서 최종 값으로 또 나오면 그대로 둔다 (구현기록 203)
    final = {(v, u) for p_ in pieces for v, u in _final_numbers(p_)}
    dropped = {(x["v"], x["unit"]) for p_ in pieces for x in _said_numbers(p_)} - final
    have = [h for h in have if not any(abs(h[0] - dv) < 1e-6 and h[1] == du for dv, du in dropped)]
    # 메시지 낱말(숫자 자리는 가림) — 숫자마다 앞뒤 NEAR_WORDS개를 그 숫자의 "주변 낱말"로 쓴다
    mwords = _content_words(message, [(a, b) for _, _, _, a, b in _scan(message)])
    # 발표 문장마다 (철회 뺀 숫자, 내용 낱말 집합)은 숫자가 창 밖일 때만 한 번 만든다
    whole = None
    miss = []
    for v, u, frag, a, b in scanned:
        if any(abs(v - hv) < 1e-6 and u == hu for hv, hu, _ in have):
            if found is not None:
                found[frag] = {"how": "창 안"}
            continue
        near = {w for _, w in [x for x in mwords if x[0] < a][-NEAR_WORDS:] + [x for x in mwords if x[0] >= b][:NEAR_WORDS]}
        if whole is None:
            whole = []
            for s in sentences:
                fin = _final_numbers(s["text"])
                if fin:
                    spans = [(x, y, vv, uu) for vv, uu, _, x, y in _scan(s["text"])]
                    cw = _content_words(s["text"], [(x, y) for x, y, *_ in spans])
                    whole.append((s, fin, {w for _, w in cw}, cw, spans))
        mall = {w for _, w in mwords}

        def same_target(cw, spans):
            """[E1 #220 리뷰, 구현기록 203] 먼 문장에서 그 숫자 바로 앞 내용 낱말(숫자가 세는 대상·지표)이 메시지에 없는 말이면 다른 대상.
            "내부 직원 교육 참가자는 6000명" ↔ 메시지 "취약계층 디지털 교육을 6000명에게": 공유 낱말 '교육'은 있지만 대상 '참가자'가 다름.
            바로 앞이 사과·정정 말("아 죄송합니다 6,000명")이거나 앞 낱말이 없으면 막지 않는다(공유 낱말 조건은 그대로)"""
            for x, y, vv, uu in spans:
                if abs(vv - v) < 1e-6 and uu == u:
                    prev = [w for k, w in cw if k < x]
                    w = prev[-1] if prev else ""
                    # 조사가 덜 떨어진 꼴("목표인" ↔ 메시지 "목표")도 같은 말로: 한쪽이 다른 쪽으로 시작하면(2글자 이상) 같음
                    if not w or SAY_SORRY.search(w) or any(w.startswith(m) or m.startswith(w) for m in mall if len(m) >= 2):
                        return True
            return False
        hit = next(((s, sorted(near & words)) for s, fin, words, cw, spans in whole
                    if near & words and any(abs(v - hv) < 1e-6 and u == hu for hv, hu in fin) and same_target(cw, spans)), None)
        if hit:
            if found is not None:
                found[frag] = {"how": "발표 전체", "t": hit[0]["start"], "shared": hit[1]}
            continue
        miss.append(frag)
    return miss


def judge_messages(sentences, messages, title, warn=None, votes=None, _retry=False):
    """messages: [{"id": "M1", "text": ...}] → 메시지마다 전달함/빠뜨림, 인용, 시각.

    입력: 전사문 문장, 꼭 전달할 메시지, 제목, warn, votes(기본 3), _retry(안에서만 씀)
    출력: {checks: [{id, text, pass, llm_pass, quote, t, reason, rejected, overlap, votes, unstable, level, missing_numbers,
                     numbers_found}],
           delivered, total, partial, model} (다시 물었으면 retried도). 메시지나 전사문이 없으면 None.
          level = "전달"/"부분"/"미전달", missing_numbers = '부분'일 때 빠진 숫자 조각, partial = '부분' 수 (구현기록 157, S10 ①)
          numbers_found = 보여 주는 판단(인용)에서 찾은 메시지 숫자마다 찾은 길 {조각: {how: "창 안"|"발표 전체", t, shared}}
          (디버그용, 화면은 안 씀. 구현기록 197)

    AI는 votes번(기본 3) 묻는다. 한 번의 판단마다 코드가 확인한다
    1. 인용이 전사문에 있나(locate, norm 뒤 6글자 이상) → 없으면 "인용이 전사문에 없음"
    2. 메시지와 인용(+다음 문장)의 낱말 겹침이 MIN_OVERLAP 이상인가 → 아니면 "낱말이 거의 겹치지 않음"
       (지금 0이라 거르지 않음, 겹침 값은 참고로 남김)
    3. 메시지에 숫자가 있으면 인용 앞뒤 3문장에, 또는 발표 전체에서 메시지의 그 숫자 주변 낱말을 공유하는 문장에 같은 숫자가 있나
       (_missing_numbers, 구현기록 197) → 없으면 "메시지의 숫자 … 를 말하지 않음(일부만)"
    모두 통과한 판단만 "전달함 1표". 과반이면 전달함. 표가 갈리면 unstable.
    다시 묻기: 메시지 절반 이상이 "인용이 전사문에 없음"이면 모델이 메시지 문장을 인용으로 베낀 것으로 보고
    주의 문구를 붙여 한 번만 더 묻는다(영상 2·3·7이 0/4로 나온 일, 구현기록 33).
    """
    votes = votes or VOTES
    if not messages or not sentences:
        return None
    lst = "\n".join(f"{m['id']}. {m['text']}" for m in messages)
    hint = ("\n\n주의: 앞선 답에서 quote에 메시지 문장을 베껴 썼다. quote는 반드시 위 전사문에서 발표자가 한 말을 그대로 복사한다."
            if _retry else "")
    build = lambda part: f"발표 제목: {title}\n\n꼭 전달할 메시지:\n{lst}\n\n전사문:\n" + fmt_sents(part) + hint
    got = _ask_views(MESSAGE_SYSTEM, MESSAGE_SCHEMA, build, [("메시지", sentences)], warn, votes)
    # ── 1) 판단 모으기: i % votes = 몇 번째 판단(묶음이 여럿이면 같은 판단 번호끼리 묶임)
    answers = {m["id"]: [] for m in messages}
    for i, (part, out) in enumerate(got.get("메시지", [])):
        for x in out.get("checks", []):
            if x.get("id") in answers:
                answers[x["id"]].append((i % votes, x))
    # ── 2) 메시지마다 판단을 코드로 확인(인용 있나, 낱말 겹침) → 다수결
    res = []
    llm_yes, answered = {}, {}  # [E2] 메시지마다 LLM이 "전달"이라 답한 표 수(코드 확인 전) — 확신 등급이 "코드가 뒤집음"을 보려고 (abstain.py)
    for m in messages:
        llm_yes[m["id"]] = len({v for v, x in answers[m["id"]] if x.get("pass")})
        # [E2 #228 리뷰] 이 메시지 ID를 실제로 돌려준 표 수 — 답을 빠뜨린 표는 vs에서 "미전달"로 채워지므로 확신 계산에서 따로 센다
        answered[m["id"]] = len({v for v, _ in answers[m["id"]]})
        # partial_vote[v]: 그 판단이 "인용은 맞는데 메시지 숫자만 빠짐"이었나 ('부분' 칸, 핵심메시지 S10 ①, 구현기록 157)
        per_vote, partial_vote, best, part = {}, {}, None, None
        for v, x in answers[m["id"]]:
            said = bool(x.get("pass"))
            t = locate(x.get("quote", ""), sentences, min_len=6) if said else None
            why = "인용이 전사문에 없음" if said and t is None else ""
            ov = _overlap(m["text"], x.get("quote", ""), sentences, t) if said and t is not None else None
            if ov is not None and ov < MIN_OVERLAP:
                why = f"인용한 문장이 메시지와 낱말이 거의 겹치지 않음 ({ov:.0%}, 다른 내용일 수 있음)"
            miss, how = [], {}
            if said and t is not None and not why:
                # how: 찾은 숫자마다 창 안/발표 전체(+공유 낱말) 중 어느 길로 찾았나 — 디버그용 칸 numbers_found (구현기록 197)
                miss = _missing_numbers(m["text"], x.get("quote", ""), sentences, t, found=how)
                if miss:  # 숫자가 약속의 핵심 — 빼고 말했으면 일부만 전달 (구현기록 114)
                    why = f"메시지의 숫자({', '.join(miss)})를 말하지 않음 — 일부만 전달"
            ok = said and not why
            per_vote[v] = per_vote.get(v, False) or ok
            partial_vote[v] = partial_vote.get(v, False) or bool(miss)
            cand = {"llm_pass": said, "pass": ok, "quote": x.get("quote", "") if said else "", "t": t,
                    "reason": _clean_reason(x.get("reason", "")), "rejected": why, "overlap": ov, "numbers_found": how}
            if miss and part is None:
                part = {"quote": cand["quote"], "t": t, "missing": miss}
            if best is None or (ok and not best["pass"]) or (miss and not best["pass"] and not best.get("_miss")):
                best = {**cand, "_miss": bool(miss)}  # 전달 표가 없으면 '숫자만 빠짐' 판단의 인용을 먼저 보여 준다
        vs = [per_vote.get(v, False) for v in range(votes)] if answers[m["id"]] else []
        passed = bool(vs) and sum(vs) * 2 > len(vs)
        best = best or {"llm_pass": False, "pass": False, "quote": "", "t": None, "reason": "응답 없음", "rejected": "",
                        "numbers_found": {}}
        best.pop("_miss", None)
        if not passed and best["pass"]:
            best = {**best, "pass": False, "rejected": f"다수결 {sum(vs)}/{len(vs)}"}
        # level(전달/부분/미전달): 전달이 과반이 아니어도, "전달 + 숫자만 빠짐" 표가 과반이고 숫자만 빠진 표가 하나라도 있으면 '부분'.
        # 말은 했는데 약속의 숫자만 빠진 것이라 다음 회차에 숫자만 더하면 되는 메시지 → goals가 빠진 숫자를 목표로 넘긴다
        # (예전 칸 pass는 그대로 False — 점수·판정은 바뀌지 않고 칸만 더함). missing_numbers = '부분'일 때 빠진 숫자 조각
        near = sum(1 for v in range(votes) if per_vote.get(v) or partial_vote.get(v)) if vs else 0
        level = "전달" if passed else "부분" if part and near * 2 > len(vs) else "미전달"
        res.append({"id": m["id"], "text": m["text"], **best, "pass": passed, "votes": vs,
                    "unstable": 0 < sum(vs) < len(vs), "level": level,
                    "missing_numbers": part["missing"] if level == "부분" else []})
    # 메시지 절반 이상이 "인용이 전사문에 없음"이면 모델이 형식을 어긴 것(메시지 문장을 인용으로 베낌) → 한 번 더 묻는다 (구현기록 33)
    bad = sum(1 for r in res if r.get("rejected") == "인용이 전사문에 없음")
    if not _retry and bad * 2 >= len(res):
        if warn is not None:
            warn.append(f"메시지 판정: 인용이 전사문에 없는 답이 {bad}/{len(res)}개라 다시 물음")
        again = judge_messages(sentences, messages, title, warn, votes, _retry=True)
        again["retried"] = f"첫 답에서 {bad}/{len(res)}개가 전사문에 없는 인용이라 다시 물음"
        return abstain.apply_messages(again, again.pop("_llm_yes", {}), retried=True, answered=again.pop("_answered", {}))  # [E2]
    out = {"checks": res, "delivered": sum(r["pass"] for r in res), "total": len(res), "model": LLM_MODEL,
            "partial": sum(r["level"] == "부분" for r in res)}  # '부분' 메시지 수 (구현기록 157)
    # [E2] T2 확신 등급: 칸마다 confidence 더하기(기존 칸 그대로), ABSTAIN=1이면 하 칸 abstain 표시 (abstain.py)
    # 다시 묻는 안쪽 호출(_retry)은 바깥이 retried=True로 붙이도록 LLM 표 수만 넘긴다
    if _retry:
        out["_llm_yes"], out["_answered"] = llm_yes, answered
        return out
    return abstain.apply_messages(out, llm_yes, answered=answered)
