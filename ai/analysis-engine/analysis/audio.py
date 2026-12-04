"""음성 쪽 감지와 측정: 전사(STT) + 음량·높낮이 + 전사문 기반 지표.

순서: load_audio(영상 → 16kHz 소리) → transcribe(Whisper로 받아 적기, 단어마다 시각)
      → analyze_audio(말 속도·빠른 구간·군말·머뭇거림·명료도·작은 목소리·말끝·억양 + 1초 그래프)
모델: Whisper large-v3-turbo(faster-whisper, CPU int8) + Silero VAD(말소리 구간). 음량·높낮이는 모델이 아니라 librosa 신호 처리.
"멈춤"은 Whisper 단어 시각이 아니라 음량(10ms마다 목소리 있음/없음) 하나로 잰다 (결정기록 10, 구현기록 25).
기준값은 rubric.json의 segments에 있다.
"""
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import unicodedata
from functools import lru_cache
from pathlib import Path

import httpx
import librosa
import numpy as np
from pydantic import BaseModel, ValidationError

from .media_limits import MEDIA_INPUT_OPTIONS

SR = 16000
DB_FRAME_STEP_SEC = 0.01
DB_FRAME_WINDOW_SEC = 0.025
MAX_GPU_AUDIO_BYTES = 60 * 60 * SR * 4
# docs/모델비교.md: large-v3-turbo가 오류율 최저, 3분 발표 약 1분 (M5 CPU)
STT_MODEL = os.environ.get("STT_MODEL", "large-v3-turbo")
# 군말을 지우지 않도록 군말이 들어간 문장을 앞에 깔아 둔다 (tools/compare_stt.py에서 효과 확인)
FILLER_PROMPT = "음, 어, 그러니까 발표를 시작하겠습니다."
FILLERS = {"음", "어", "아", "에", "으", "흠", "음음", "어어"}
SENT_END = re.compile(r"[.?!]$")
# Whisper가 침묵·잡음에서 지어내는 대표 문장 (자막 데이터로 학습된 흔적)
# 예전에는 "좋아요·뉴스·구독·MBC·KBS"가 하나라도 든 문장을 모두 버려서, 실제 발표의
# "좋아요", "뉴스 기사에 따르면"도 지워졌다(구현기록 34의 1번 → 45). 그래서 둘로 나눈다:
#   HALLUCINATION: 자막 흔적이 분명한 문구 → 늘 버림
#   HALLUCINATION_WEAK: 실제 발표에도 나오는 낱말 → 말소리 확신이 낮은 문장일 때만 버림(is_hallucination)
HALLUCINATION = re.compile(r"시청해\s?주셔서|구독(과|하고|\s)*좋아요|좋아요(와|랑|\s)*구독|자막\s?(제공|by|협찬)|"
                           r"(MBC|KBS|SBS|YTN)\s?뉴스|다음 영상에서")
HALLUCINATION_WEAK = re.compile(r"자막|구독|좋아요|MBC|KBS|뉴스")
# 분석 작업과 실시간 자막(/api/live/transcribe)이 같은 Whisper 모델을 동시에 쓰지 않게 한다
STT_LOCK = threading.Lock()
LOG = logging.getLogger(__name__)
# 이 스레드에서 실제로 받아 적은 장치(GPU 서버 / 엔진 안). 분석 한 번 동안 모아 리포트 models.stt_device에 남긴다.
# 엔진 Pod은 STT_DEVICE=cpu라 stt_device()만 보면 GPU 서버가 받아 적어도 "cpu/int8"로 남았다 (구현기록 59)
_STT_USED = threading.local()
GPU_SERVER_DEVICE = "cuda/float16 (GPU 서버)"


def stt_used_reset():
    _STT_USED.v = []


def stt_used():
    """stt_used_reset() 뒤 이 스레드에서 받아 적은 장치들. 예: "cuda/float16 (GPU 서버)", 섞이면 " + "로, 없으면 None"""
    v = getattr(_STT_USED, "v", [])
    return " + ".join(v) if v else None


def _mark_used(dev):
    v = getattr(_STT_USED, "v", None)
    if v is not None and dev not in v:
        v.append(dev)


class TranscribedWord(BaseModel):
    start: float
    end: float
    word: str
    prob: float


class DroppedSegment(BaseModel):
    t0: float
    t1: float
    text: str
    reason: str
    prob: float  # Whisper의 no_speech_prob. 값이 클수록 말소리가 아닐 확률이 높다.


class Transcription(BaseModel):
    words: list[TranscribedWord]
    # 구형 GPU 응답에는 필드가 없다. 기존 단어는 그대로 재사용한다.
    dropped_segments: list[DroppedSegment] | None = None


class DropLog:
    """이번 분석의 전사 호출들이 실제로 제공한 제외 기록만 모은다."""
    def __init__(self):
        self.entries = []
        self.observed = False
        self.missing = False

    def record(self, segments):
        if segments is None:
            self.missing = True
        else:
            self.observed = True
            self.entries.extend(segments)

    def result(self):
        # 일부 조각만 기록 가능하면 관측한 사건은 보존하되 빈 결과로 0건을 단정하지 않는다.
        if self.entries or (self.observed and not self.missing):
            return self.entries
        return None


class AudioTooLong(ValueError):
    """The decoded PCM exceeded the caller's recording limit."""


def load_audio(media: Path, *, max_seconds=None) -> np.ndarray:
    """Decode at most the recording budget plus a sentinel sample to 16 kHz mono."""
    if max_seconds is None:
        configured = float(os.environ.get("MAX_VIDEO_MIN", "20")) * 60
        max_seconds = configured if configured > 0 else 2 * 3600
    limit = int(max_seconds * SR)
    temp_root = Path(os.environ.get("MEDIA_TMP_DIR", "/tmp/engine-media"))
    temp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp_root) as tmp:
        pcm = Path(tmp) / "audio.s16le"
        # The extra sample distinguishes a recording at the limit from a truncated one.
        cmd = [sys.executable, str(Path(__file__).with_name("media_limits.py")), str((limit + 1) * 2),
               "-nostdin", "-v", "error", *MEDIA_INPUT_OPTIONS, "-threads", "1",
               "-i", str(media), "-map", "0:a:0", "-vn", "-sn", "-dn", "-filter_threads", "1",
               "-af", f"aresample={SR},atrim=end_sample={limit + 1}", "-ac", "1", "-ar", str(SR),
               "-fs", str((limit + 1) * 2), "-f", "s16le", str(pcm)]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=min(180, max(30, max_seconds)))
        if pcm.stat().st_size > limit * 2:
            raise AudioTooLong(f"녹음이 {max_seconds:g}초를 넘음")
        return np.fromfile(pcm, dtype="<i2").astype(np.float32) / 32768.0


def stt_device():
    """받아 적기를 돌릴 장치와 계산 형식: (device, compute_type).

    STT_DEVICE(auto/cuda/cpu, 기본 auto), STT_COMPUTE(기본: cuda면 float16, cpu면 int8)로 바꿀 수 있다.
    auto = NVIDIA GPU(CUDA)가 보이면 cuda, 아니면 cpu. 예전에는 cpu로 고정이라 GPU 서버에서도 CPU로 돌았다 (구현기록 39).
    Mac은 faster-whisper(CTranslate2)가 Apple GPU를 지원하지 않아 늘 cpu다.
    """
    dev = os.environ.get("STT_DEVICE", "auto")
    if dev == "auto":
        import ctranslate2
        dev = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
    return dev, os.environ.get("STT_COMPUTE") or ("float16" if dev == "cuda" else "int8")


@lru_cache(maxsize=2)
def _model(name):
    """Whisper 모델을 한 번만 읽어 두고 다시 쓴다(읽는 데 수 초 걸림). 장치·계산 형식은 stt_device()."""
    from faster_whisper import WhisperModel
    dev, ct = stt_device()
    return WhisperModel(name, device=dev, compute_type=ct)


# 받아 적기 힌트에 넣을 용어를 고를 때, 조사·어미로 끝나는 낱말은 뺀다(명사 묶음만 남기려고)
_ENDING = re.compile(r"(니다|습니다|합니다|입니다|하고|에서|으로|로|를|을|는|은|이|가|의|와|과|도|에|며|고|면|게|지|요|다|서|까|만|께|한|할|해|된|되는|하는|있는|없는)$")
# 용어 힌트를 쓸지. 실영상 9개 비교에서 용어 맞힘 189 → 187/333으로 효과가 없어 기본은 끔 (구현기록 36). STT_TERMS=1로 켬
STT_TERMS = os.environ.get("STT_TERMS") == "1"
PROMPT_TERMS_CHARS = 150  # 용어 부분 글자 수 한도. Whisper 힌트는 약 220토큰까지만 쓰고 앞부분부터 버려서 — 근거 기록 없음(설계값)


def stt_prompt(project, limit=PROMPT_TERMS_CHARS):
    """받아 적기 힌트(initial prompt): 발표 건의 용어 + 군말 문장.

    왜: 전문 용어를 소리대로 받아 적는다("MLOps" → "ML옵소", 실영상테스트 7절 8번, 팀 요청 4절 2번).
        Whisper는 힌트에 있는 낱말을 그대로 쓸 확률이 올라간다.
    입력: project 발표 건(없으면 군말 문장만) / 출력: 힌트 문장
    고르는 순서(겹치면 한 번만, 글자 수 limit까지):
      1. 발표 건 용어 칸(terms, 쉼표로) + 발표 전략의 용어
      2. 자료·스크립트의 영어 낱말(2번 이상, 많이 나온 순, 두 글자면 대문자만, 이미 고른 용어 안의 낱말은 뺌) — 예: N2SF, SOC
      3. 자료·스크립트의 한글 두 낱말 묶음(둘 다 조사·어미 없이 2글자 이상, 2번 이상) — 예: 통합 포탈, 자율보안 프레임워크
    군말 문장(FILLER_PROMPT)은 맨 뒤: 힌트가 길면 Whisper가 앞부분부터 버리므로, 군말 효과가 먼저 사라지지 않게
    """
    if not project:
        return FILLER_PROMPT
    from collections import Counter
    picked, seen = [], set()

    def take(t):
        k = re.sub(r"\s+", "", t).lower()
        if k and k not in seen and sum(len(x) + 2 for x in picked) + len(t) <= limit:
            seen.add(k)
            picked.append(t)

    for t in [x.strip() for x in (project.get("terms") or "").split(",")] + list((project.get("strategy") or {}).get("terms", [])):
        if t:
            take(t)
    txt = re.sub(r"\[슬라이드 \d+\]", " ", (project.get("slides_text") or "") + "\n" + (project.get("script_text") or ""))
    lat = Counter(m for m in re.findall(r"[A-Za-z][A-Za-z0-9+]*[A-Za-z0-9]", txt))
    inside = lambda t: any(re.search(rf"(?<![A-Za-z]){re.escape(t)}(?![A-Za-z])", x, re.I) for x in picked)
    for t, n in lat.most_common():
        # 이미 고른 용어 안에 있는 낱말("AI 오픈 플랫폼"의 AI)과 두 글자 소문자 낱말("To-Do"의 To)은 뺀다
        if n >= 2 and not inside(t) and (len(t) >= 3 or t.isupper()):
            take(t)
    toks = re.findall(r"[가-힣A-Za-z0-9]+", txt)
    pairs = Counter(f"{a} {b}" for a, b in zip(toks, toks[1:])
                    if re.fullmatch(r"[가-힣]{2,}", a) and re.fullmatch(r"[가-힣]{2,}", b)
                    and not _ENDING.search(a) and not _ENDING.search(b))
    for t, n in pairs.most_common():
        if n >= 2:
            take(t)
    return (f"주요 용어: {', '.join(picked)}. " if picked else "") + FILLER_PROMPT


# GPU 받아 적기 대기 시간(초) — 실시간 자막과 전체 영상 전사를 나눔 (12/3 지원 님, 구현기록 220) [설계값]
# 왜: 예전엔 12초가 넘으면 모두 120초를 기다려, 녹화 중 15~30초 자막 조각도 GPU가 멈추면 2분 동안 자막이 안 나왔다.
#     실시간 조각은 GPU에서 1~2초면 끝나는 길이라 15초 넘으면 포기하고 로컬로 넘긴다. 전체 영상은 그대로 120초
LIVE_STT_TIMEOUT = float(os.environ.get("STT_LIVE_TIMEOUT_SEC", "15"))
FILE_STT_TIMEOUT = float(os.environ.get("STT_FILE_TIMEOUT_SEC", "120"))
SHORT_STT_TIMEOUT = 4.0  # 12초 이하 짧은 조각(빈틈 다시 받아 적기 등) — 예전 값 그대로


def stt_timeout(n_samples, live=False):
    """GPU 요청 읽기 대기 시간(초). live = 녹화 중 실시간 자막 조각."""
    if n_samples <= 12 * SR:
        return SHORT_STT_TIMEOUT
    return LIVE_STT_TIMEOUT if live else FILE_STT_TIMEOUT


def transcribe(audio: np.ndarray, model_name=STT_MODEL, offset=0.0, prompt=None, hotwords=None, *, dropped_segments=None, second_pass=False,
               live=False):
    """소리를 한국어로 받아 적어 단어 목록을 만든다.

    입력: audio = 16kHz 소리, model_name = Whisper 모델 이름, offset = 단어 시각에 더할 초(나눠 받아 적을 때)
          prompt = 받아 적기 힌트(stt_prompt로 만든 것, None이면 군말 문장만, False면 힌트 없음 — 짧은 빈틈용, 구현기록 56)
          hotwords = 30초 창마다 다시 넣는 힌트(faster-whisper hotwords). prompt(initial_prompt)는 처음에 한 번만 들어가
                     1분쯤 뒤엔 밀려나므로 용어는 이쪽으로 넣어야 한다 (구현기록 36)
    출력: [{start, end(초), word, prob(인식 확신도 0~1)}]
    안전장치:
      - Silero VAD로 말소리 없는 구간을 뺀다: 침묵에서 문장을 지어내는 것 방지
      - 지어낸 문장은 버린다(is_hallucination): 자막 흔적 문구는 늘, "좋아요·뉴스" 같은 낱말만 든 문장은
        말소리 확신이 낮을 때만, 그 밖에는 "말소리 아닐 확률 > 0.6 이면서 평균 확신도 < -1.0"
      - 군말 문장을 앞에 깔아(FILLER_PROMPT) Whisper가 "음·어"를 덜 지우게 한다(tools/compare_stt.py에서 효과 확인)
    기준값: VAD 침묵 1.5초(min_silence_duration_ms 1500)·앞뒤 여유 0.3초, 버리는 기준 0.6·-1.0 — 근거 기록 없음(설계값)
    모델 선택 근거: docs/모델비교.md(4개 직접 비교, large-v3-turbo 글자 오류 0.9%), 결정기록 2
    """
    gpu_url = os.environ.get("STT_GPU_URL")
    if gpu_url and 0 < audio.size * 4 <= MAX_GPU_AUDIO_BYTES:
        # 짧은 조각·실시간 자막은 짧게 기다리고, 영상 전사는 더 긴 오디오를 보낼 수 있다(구현기록 220)
        read_timeout = stt_timeout(audio.size, live)
        try:
            response = httpx.post(
                f"{gpu_url.rstrip('/')}/transcribe",
                files={"audio": ("audio.f32", audio.astype("<f4", copy=False).tobytes())},
                # prompt=False(힌트 없음, 짧은 빈틈용)는 빈 글자로 보내면 서버에서 None(군말 문장 힌트)이 된다 → no_prompt로 따로 (구현기록 59)
                data={"model_name": model_name, "offset": str(offset),
                      "prompt": prompt or "", "no_prompt": "1" if prompt is False else "", "hotwords": hotwords or "",
                      **({"second_pass": "1"} if second_pass else {})},
                timeout=httpx.Timeout(read_timeout, connect=0.5, write=15.0),
                trust_env=False,
            )
            response.raise_for_status()
            if second_pass and response.headers.get("X-STT-Second-Pass") != "1":
                raise httpx.ProtocolError("GPU did not acknowledge the second-pass decoder")
            words = Transcription.model_validate_json(response.content)
            LOG.info("Whisper transcription used GPU")
            _mark_used(GPU_SERVER_DEVICE)
            if dropped_segments is not None:
                dropped_segments.record(None if words.dropped_segments is None else [
                    dict(segment.model_dump(), text=segment.text.strip(), prob=round(segment.prob, 2))
                    for segment in words.dropped_segments])
            return [word.model_dump() for word in words.words]
        except (httpx.HTTPError, ValidationError) as exc:
            LOG.info("Whisper GPU request failed (%s); using local transcription", type(exc).__name__)
    _mark_used("/".join(stt_device()))
    return transcribe_local(audio, model_name, offset, prompt, hotwords, dropped_segments=dropped_segments, second_pass=second_pass)


def transcribe_local(audio, model_name=STT_MODEL, offset=0.0, prompt=None, hotwords=None, *, dropped_segments=None, second_pass=False):
    # Silero VAD로 말소리 없는 구간을 빼고 전사한다 (침묵에서 문장을 지어내는 것 방지).
    # 짧은 멈춤과 군말은 남도록 침묵 기준을 넉넉히 둔다.
    with STT_LOCK:
        segs, _ = _model(model_name).transcribe(
            audio, language="ko", word_timestamps=True,
            **({"temperature": 0.0, "beam_size": 1} if second_pass else {}),
            initial_prompt=FILLER_PROMPT if prompt is None else (prompt or None), hotwords=hotwords,
            vad_filter=True, vad_parameters={"min_silence_duration_ms": 1500, "speech_pad_ms": 300})
        segs = list(segs)  # 실제 전사는 여기서 일어난다 (지연 생성)
    words = []
    excluded = []
    for s in segs:
        reason = hallucination_reason(s.text, s.no_speech_prob, s.avg_logprob)
        if reason is not None:
            if dropped_segments is not None:
                excluded.append({"t0": round(offset + s.start, 2), "t1": round(offset + s.end, 2),
                                         "text": s.text.strip(), "reason": reason, "prob": round(s.no_speech_prob, 2)})
            continue
        for w in s.words or []:
            text = w.word.strip()
            if text:
                words.append({"start": round(offset + w.start, 2), "end": round(offset + w.end, 2),
                              "word": text, "prob": round(w.probability, 3)})
    if dropped_segments is not None:
        dropped_segments.record(excluded)
    return words


def _norm_word(s):
    return "".join(c for c in unicodedata.normalize("NFKC", s).lower() if c.isalnum())


def _mid(w):
    return (w["start"] + w["end"]) / 2


def splice_words(existing, incoming, start, end, prev_end):
    """녹화 중 조각의 단어를 이어 붙인다 (web/js/gestures.js spliceLiveWords와 같은 규칙, 구현기록 56).

    입력: existing 지금까지 단어, incoming 새 조각(start~end초)의 단어, prev_end 앞 조각이 끝난 시각(없으면 None)
    조각은 앞 조각 끝 2.5초를 겹쳐 받는다(SpeechChunks overlap). 겹친 곳에서 **두 조각이 같은 때를 받아 적었으면 뒤 조각
    단어를 쓴다**: 뒤 조각은 멈춤 뒤에 이어진 말까지 보고 받아 적어 문장부호(문장 끝인지)와 단어 시각이 더 맞다.
    뒤 조각이 그때를 비워 두었으면(Whisper가 조각 앞부분을 건너뛰는 일이 있음) 앞 조각 단어를 그대로 둔다.
    새 조각의 맨 앞 0.5초는 말이 잘려 들어왔을 수 있어 쓰지 않는다(겹친 길이가 1초보다 짧으면 그 절반).
    처음 판(11/16 오전)은 겹친 곳의 앞 조각 단어를 통째로 지워, 뒤 조각이 건너뛴 말이 사라졌다(영상 1 단어 474 → 407).
    겹치지 않으면 예전처럼 낱말·시각이 같은 것만 걸러 합친다.
    """
    if prev_end is None or start >= prev_end:
        added = [w for w in incoming if not any(
            _norm_word(p["word"]) == _norm_word(w["word"]) and min(p["end"], w["end"]) - max(p["start"], w["start"]) > 0
            and abs(_mid(p) - _mid(w)) < 0.35 for p in existing)]
        return sorted(existing + added, key=lambda w: w["start"])
    cut = start + min(0.5, (prev_end - start) / 2)
    new = [w for w in incoming if _mid(w) >= cut]
    kept = [p for p in existing if not any(min(p["end"], w["end"]) - max(p["start"], w["start"]) > 0 for w in new)]
    return sorted(kept + new, key=lambda w: w["start"])


def word_gaps(audio: np.ndarray, words, min_gap=1.0, min_voiced=0.5):
    """말소리인데 받아 적은 단어가 없는 구간 (구현기록 56).

    예전에는 "서버에 보낸 구간"을 빼서 빈틈을 찾았다 → 조각 사이 0.5~0.7초 침묵을 빈틈으로 보고 다시 받아 적다가 말을 지어냈고,
    보냈지만 Whisper가 건너뛴 10초(약 25단어)는 받아 적은 것으로 쳐서 놓쳤다. 이제는 단어가 실제로 덮은 시간을 뺀다.
    입력: words 단어 목록, min_gap 이보다 짧은 빈틈은 버림(초), min_voiced 빈틈 안 목소리 프레임이 이보다 적으면 멈춤으로 봄(초)
    출력: [[시작, 끝], …]
    기준값: 단어 앞뒤 0.3초를 덮은 것으로 봄, 1.0초·0.5초 — 설계값(영상 1·8의 가짜 빈틈이 0.55~0.73초, 건너뛴 구간 10초)
    """
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    speech = [(s["start"] / SR, s["end"] / SR) for s in get_speech_timestamps(
        audio, VadOptions(min_silence_duration_ms=1500, speech_pad_ms=300))]
    spans = []
    for w in sorted(words, key=lambda w: w["start"]):
        a, b = w["start"] - 0.3, w["end"] + 0.3
        if spans and a <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], b)
        else:
            spans.append([a, b])
    _, voiced = voiced_mask(audio)
    gaps = []

    def keep(a, b):
        if b - a >= min_gap and voiced[int(a * 100):int(b * 100)].sum() / 100 >= min_voiced:
            gaps.append([a, b])

    for s, e in speech:
        cur = s
        for a, b in spans:
            if b <= cur:
                continue
            if a >= e:
                break
            keep(cur, a)
            cur = b
        keep(cur, e)
    return gaps


def fill_live_gaps(audio: np.ndarray, words, model_name=STT_MODEL, log=print, *, dropped_segments=None):
    """녹화 중 실시간 받아 적기 결과(words)를 그대로 쓰고, 단어가 빠진 말소리 구간만 다시 받아 적는다 (2단계 A, 결정기록 23).

    입력: audio 16kHz 전체 소리, words 녹화 중 쌓인 단어
    출력: (단어 목록, 다시 받아 적은 구간 [[시작, 끝], …])
    빠진 구간은 word_gaps. 2초 안에 붙은 것은 묶어 최대 30초씩 받아 적는다(짧은 조각은 처리 비용이 일정해 비쌈, 구현기록 54).
    앞뒤 1.5초를 붙여 문맥을 주고 **빈틈 안의 단어만** 쓴다. 이미 있는 단어와 시간이 반 넘게 겹치는 단어, 같은 시각에 되풀이된
    같은 낱말은 버린다. 5초 미만 빈틈은 군말 힌트 문장 없이 받아 적는다: 짧은 소리에 힌트를 주면 "음"을 지어냈다(구현기록 56).
    """
    groups = []
    for g in word_gaps(audio, words):
        if groups and g[0] - groups[-1][1] < 2.0 and g[1] - groups[-1][0] <= 30:
            groups[-1][1] = g[1]
        else:
            groups.append(list(g))
    out = list(words)
    for a, b in groups:
        lo, hi = max(0.0, a - 1.5), min(len(audio) / SR, b + 1.5)
        chunk_drops = DropLog()
        got = transcribe(audio[int(lo * SR):int(hi * SR)], model_name, lo, prompt=None if b - a >= 5 else False,
                         dropped_segments=chunk_drops)
        if dropped_segments is not None:
            # 문맥을 위해 재전사한 양끝의 중복 기록은 제외한다. 원문에 대응하는 실제 시각은 보존한다.
            records = chunk_drops.result()
            dropped_segments.record(None if records is None else [
                s for s in records if a <= (s["t0"] + s["t1"]) / 2 <= b])
        new = []
        for w in got:
            if not a <= _mid(w) <= b:
                continue
            if new and _norm_word(new[-1]["word"]) == _norm_word(w["word"]) and abs(new[-1]["start"] - w["start"]) < 0.15:
                continue
            dur = max(w["end"] - w["start"], 0.01)
            if any(min(p["end"], w["end"]) - max(p["start"], w["start"]) > dur / 2 for p in out):
                continue
            new.append(w)
        out = sorted(out + new, key=lambda w: w["start"])
    if groups:
        log(f"실시간 받아 적기에서 빠진 {len(groups)}구간({sum(b - a for a, b in groups):.0f}초) 다시 받아 적음")
    return out, [[round(a, 2), round(b, 2)] for a, b in groups]


def hallucination_reason(text, no_speech_prob, avg_logprob):
    """Whisper가 지어낸 문장으로 보고 버릴지.

    - 자막 흔적이 분명한 문구("시청해 주셔서", "구독과 좋아요", "MBC 뉴스" 등)는 늘 버린다
    - "좋아요·뉴스·구독·자막·MBC·KBS"만 든 문장은 실제 발표일 수 있어, 말소리 아닐 확률 > 0.3 이거나
      평균 확신도 < -0.8 일 때만 버린다(지어낸 문장은 대개 침묵·잡음 위라 둘 중 하나가 나쁘다)
    - 그 밖에는 말소리 아닐 확률 > 0.6 이면서 평균 확신도 < -1.0 이면 버린다(예전과 같음)
    기준값 0.3·-0.8은 근거 기록 없음(설계값, 구현기록 45). 실제 발표에서 확인 필요
    """
    if HALLUCINATION.search(text):
        return "자막·방송 관용 문구"
    if HALLUCINATION_WEAK.search(text) and (no_speech_prob > 0.3 or avg_logprob < -0.8):
        return "자막·방송 관련 표현과 낮은 인식 확신도"
    if no_speech_prob > 0.6 and avg_logprob < -1.0:
        return "비음성 확률이 높고 평균 로그 확률이 낮음"
    return None


def is_hallucination(text, no_speech_prob, avg_logprob):
    return hallucination_reason(text, no_speech_prob, avg_logprob) is not None


def _number_syllables(digits):
    """숫자를 한자어로 읽을 때의 음절 수. 예: 3 → 1(삼), 30 → 2(삼십), 2026 → 5(이천이십육), 10 → 1(십), 15000 → 3(만오천).
    "3가지(세 가지)"처럼 고유어로 읽는 경우도 1~2음절이라 차이가 작다. 근거 기록 없음(설계값, 구현기록 47)"""
    n = int(digits) if digits.isdigit() else 0
    if n == 0:
        return len(digits)  # "0", "007" — 영·공을 한 글자씩
    out, groups = 0, []
    while n:
        groups.append(n % 10000)
        n //= 10000
    for gi, g in enumerate(groups):
        if g == 0:
            continue
        for pos, d in enumerate(reversed(f"{g:04d}")):
            d = int(d)
            if d == 0:
                continue
            out += (0 if (d == 1 and pos > 0) else 1) + (1 if pos > 0 else 0)  # "일" 생략(십·백·천), 단위 글자
        if gi > 0:
            out += 1 - (1 if g == 1 and gi == 1 else 0)  # 만·억 (만은 "일만" 대신 "만")
    return out


def syllables(text):
    """말한 음절 수. 말 속도(음절/분)를 셀 때 쓴다.

    한글은 글자 수, 영어는 한글 소리로 바꿔 센다(phonetic.read_word: AI → 에이아이 4, GPU → 지피유 3, MLOps → 엠엘옵스 4),
    숫자는 읽는 음절 수(_number_syllables: 3 → 1, 2026 → 5, 소수점은 "점" 1).
    예전에는 한글만 세어 "AI", "3개월"의 영어·숫자가 0이었다 → 기술 용어가 많은 구간이 실제보다 느리게 나옴
    (영상 9: 단어 471개 중 37개에 영어·숫자, 진행기록 110 → 구현기록 47).
    모르는 소문자 영어 낱말은 모음 묶음 수로 어림한다(예: "dashboard" → 3).
    """
    from .phonetic import read_word
    n = len(re.findall(r"[가-힣]", text))
    for m in re.finditer(r"[A-Za-z]+|\d+(?:[.,]\d+)?", text):
        tok = m.group(0)
        if tok[0].isdigit():
            whole, _, frac = tok.replace(",", "").partition(".")
            n += _number_syllables(whole) + (1 + len(frac) if frac else 0)
            continue
        spoken = read_word(tok)
        k = len(re.findall(r"[가-힣]", spoken))
        if k == 0:  # 한글로 못 바꾼 낱말: 모음 묶음 수로 어림
            k = max(1, len(re.findall(r"[aeiouy]+", tok.lower())))
        n += k
    return n


# 군말 판정 전에 떼는 것: 띄어쓰기와 말 사이 문장부호만 (구현기록 92)
# 숫자·영문·%·℃ 같은 기호는 떼지 않는다. 그 낱말은 군말이 아니라 숫자에 붙은 말이기 때문이다.
WORD_PUNCT = re.compile(r"[\s.,?!…·~\-\"'“”‘’()\[\]:;]")


def is_filler(word):
    """단어가 군말("음·어·아" 등, FILLERS)인지. 띄어쓰기와 문장부호만 떼고 본다.

    왜 바꿨나(구현기록 92): 예전에는 한글이 아닌 글자를 모두 뗐다. 그래서 받아 적기가 "90 %에"처럼 숫자와 %를 띄어 쓰면
    '%에' → '에'가 되어 군말로 셌다(11/23 예시 회차 20261123-133743-bc49의 군말 1회가 이것). '음,'·'어...'는 그대로 군말.
    """
    return WORD_PUNCT.sub("", word) in FILLERS


def frame_db(audio, hop=DB_FRAME_STEP_SEC, win=DB_FRAME_WINDOW_SEC):
    """10ms 간격 RMS 음량(dBFS). 입력: 16kHz 소리. 출력: 프레임마다 dB 값 배열(가장 작아도 -120dB)."""
    rms = librosa.feature.rms(y=audio, frame_length=int(SR * win), hop_length=int(SR * hop))[0]
    return 20 * np.log10(np.maximum(rms, 1e-6))


def speech_window(words, duration):
    """첫말 직전과 마지막 말 직후의 여유를 포함하되 매체 길이 안에서 평가한다."""
    if not words:
        return {"start": None, "end": None, "reason": "발화 시각 없음"}
    # [설계값] 시작 직전 호흡과 말끝을 포함하고 녹화 준비 시간은 제외한다.
    return {"start": max(0, words[0]["start"] - 1), "end": min(duration, words[-1]["end"] + 1.5),
            "reason": "첫 발화와 마지막 발화 시각"}


def pitch_track(audio):
    """20ms 간격 기본 주파수(목소리 높이, Hz). 목소리가 없는 곳은 nan.

    pYIN 알고리즘(librosa), 찾는 범위 70~400Hz(성인 남녀 말소리 범위로 정한 값, 근거 기록 없음).
    """
    f0, voiced, _ = librosa.pyin(audio, fmin=70, fmax=400, sr=SR, frame_length=1024, hop_length=320)
    f0[~voiced] = np.nan
    return f0


def sentences(words, gap=0.7):
    """단어 목록을 문장으로 나눈다: 문장부호(. ? !)나 gap초 이상 멈춤에서 끊는다.

    입력: words = transcribe 결과, gap = 문장으로 끊을 단어 사이 간격(초, 기본 0.7 — 근거 기록 없음)
    출력: [[단어, …], …] 문장마다 단어 목록
    """
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        if nxt is None or SENT_END.search(w["word"]) or nxt["start"] - w["end"] >= gap:
            out.append(cur)
            cur = []
    return out


def silences(voiced, min_sec, start, end):
    """start~end(초) 사이에서 min_sec초 이상 이어진 무음 구간 (10ms 프레임 기준).

    입력: voiced = voiced_mask의 목소리 여부 배열(10ms마다 참/거짓)
    출력: [(시작 초, 끝 초), …]
    """
    out, s0 = [], None
    for i in range(int(start * 100), min(int(end * 100), len(voiced))):
        if not voiced[i] and s0 is None:
            s0 = i
        elif voiced[i] and s0 is not None:
            if (i - s0) / 100 >= min_sec:
                out.append((s0 / 100, i / 100))
            s0 = None
    return out


def voiced_from_db(db, start=0.0):
    """발표 음량 프레임만으로 목소리 기준을 잡되, 프레임 위치는 녹화 시각 그대로 둔다."""
    first_frame = 0
    if start > 0:
        # RMS 창은 프레임 시각에 중심을 둔다. 앞부분이 점검 구간과 겹치는 창도 빼야 점검 음량의 영향을 받지 않는다.
        first_frame = int(np.ceil((start + DB_FRAME_WINDOW_SEC / 2) / DB_FRAME_STEP_SEC))
    speech_db = db[first_frame:]
    voiced = np.zeros(db.shape, dtype=bool)
    if speech_db.size:
        threshold = max(np.percentile(speech_db, 10) + 12, np.percentile(speech_db, 95) - 40)
        voiced[first_frame:] = speech_db > threshold
    return voiced


def voiced_mask(audio, start=0.0):
    """10ms 프레임마다 목소리가 있는지. 조용한 바닥보다 12dB 위, 큰 소리보다 40dB 아래까지를 목소리로 본다.

    출력: (dB 배열, 목소리 여부 배열). 기준 = max(하위 10% + 12dB, 상위 5% - 40dB)
    기준값: 12dB·40dB — 설계값, 근거 기록 없음. 녹음마다 바닥 소음이 달라 절대 dB 대신 발표 시작 이후의 백분위로 정한다.
    관련 기록: 결정기록 10, 구현기록 25 ("멈춤"을 이 기준 하나로 통일)
    """
    db = frame_db(audio)
    return db, voiced_from_db(db, start)


def speaking_time(words, start=None, end=None, pause=1.0, voiced=None):
    """첫 단어~마지막 단어 사이에서 1초 이상 멈춤을 뺀 시간.
    voiced(10ms 목소리 여부)를 주면 멈춤을 음량으로 찾는다. 주지 않으면 단어 사이 간격으로 찾는다.
    Whisper 단어 시각은 들쭉날쭉해서(침묵을 앞 단어에 붙이기도, 소리가 이어지는데 간격을 두기도 함)
    음량 쪽이 실제 소리와 맞고 머뭇거림 감지와도 같은 기준이다 (구현기록 25).

    입력: words, start/end = 이 구간의 단어만(초, None이면 전체), pause = 뺄 멈춤 길이(초), voiced = 10ms 목소리 여부
    출력: (말한 시간 초, 그 구간의 단어 목록)
    기준값: 1초 이상 멈춤을 뺀다 — 근거 기록 없음(설계값). 말 속도 = 음절 수 / 이 시간.
    """
    ws = [w for w in words if (start is None or w["start"] >= start) and (end is None or w["start"] < end)]
    if not ws:
        return 0.0, ws
    a, b = ws[0]["start"], ws[-1]["end"]
    total = b - a
    if voiced is not None:
        total -= sum(e - s for s, e in silences(voiced, pause, a, b))
    else:
        for x, y in zip(ws, ws[1:]):
            g = y["start"] - x["end"]
            if g >= pause:
                total -= g
    return max(total, 0.0), ws


def slide_speech(words, start, end, voiced):
    # 장 경계에 걸친 어절의 음절 수와 발화 시간은 모두 시작한 장에 귀속한다.
    seconds, ws = speaking_time(words, start=start, end=end, voiced=voiced)
    tokens = [t for w in ws for t in w["word"].split() if any(c.isalnum() for c in t)]
    count = sum(syllables(t) for t in tokens if not is_filler(t))
    return {"word_count": len(tokens), "syllable_count": count, "speech_sec": round(seconds, 2),
            "spm": round(60 * count / seconds) if seconds > 0 else None}


def quiet_sentences(words, db, voiced, thr_db):
    """문장 평균 음량(목소리 프레임만)이 문장들의 중앙값보다 thr_db 이상 작은 문장.
    기준 6dB는 실제 영상에서 "작게 말하기"를 하나도 못 잡아 3.5dB로 낮췄다 (구현기록 28).

    입력: words, db·voiced = voiced_mask 결과, thr_db = 기준(rubric segments.quiet_db = 3.5)
    출력: (작은 문장 [{start, end, below(중앙값보다 몇 dB 작은지)}], 작은 문장 비율 0~1) — 문장이 3개 미만이면 ([], None)
    기준값: 3.5dB [실영상] 기준표 v0.5에서 6/3.5/2.5dB 비교 후 고름(결정기록 11: 잡음 2/3, 오탐 2)
    """
    def mean_db(a, b):
        """a~b초 사이 목소리 프레임만의 평균 dB. 목소리 프레임이 5개(50ms) 미만이면 nan."""
        sl = slice(int(a * 100), max(int(b * 100), int(a * 100) + 1))
        x = db[sl][voiced[sl]]
        return float(np.mean(x)) if len(x) >= 5 else np.nan
    sdb = [(s, mean_db(s[0]["start"], s[-1]["end"])) for s in sentences(words)]
    sdb = [(s, v) for s, v in sdb if not np.isnan(v)]
    if len(sdb) < 3:
        return [], None
    med = float(np.median([v for _, v in sdb]))
    quiet = [{"start": s[0]["start"], "end": s[-1]["end"], "below": round(med - v, 1)}
             for s, v in sdb if med - v >= thr_db]
    return quiet, len(quiet) / len(sdb)


# 대본에 없는데 나온 말버릇 낱말도 군말로 센다. 녹화 가이드가 "음", "어"와 함께 "그러니까"를 군말로 넣게 했다 (구현기록 41)
FILLER_MARKERS = {"그러니까", "그니까", "자", "저", "뭐", "이제", "막"}
# 소리로 찾는 "음·어": 0.25초 이상 높낮이(반음 표준편차 0.45 미만)와 음색(MFCC 변화가 그 녹음의 하위 20%)이 거의 변하지 않고,
# 앞이나 뒤 0.15초 안에 0.1초 이상 조용한 곳이 있는 소리. 받아 적기에 군말이 보인 10초 구간에서만 센다.
# [실영상] 9개로 고름: 군말 넣은 B 슬라이드 2(정답 8회 이상) 4·1·5 → 7·10·9회, 군말 안 넣은 A·C 6개 영상 0 → 0회 (구현기록 41)
FILLER_SOUND = {"pitch_std_st": 0.45, "flux_q": 20, "min_sec": 0.25, "max_sec": 1.2, "pause_frames": 10, "near_frames": 15}


def filler_marker(word, script_tokens):
    """말버릇 낱말("그러니까", "자" …)이 대본에 없는데 나왔나. 대본이 없으면(script_tokens None) 세지 않는다(뜻으로 쓴 말일 수 있어서)."""
    w = re.sub(r"[^가-힣]", "", word)
    return script_tokens is not None and w in FILLER_MARKERS and script_tokens.get(w, 0) == 0


def same_filler(t0, t1, f, margin=0.3):
    """소리로 찾은 구간 [t0, t1]이 받아 적은 군말 f({t, end}) ±margin초와 겹치면 같은 군말(True).
    예전엔 시작 시각 t0만 [f.t−0.3, f.end+0.3] 안인지 봐서, 단어 시각이 늦게 찍힌 "음"(22.28초)보다 0.43초 일찍 시작해
    그 "음"까지 이어지는 같은 소리(21.85~22.4초)를 다른 군말로 한 번 더 셌다(군말 12개를 넣은 시험 녹음, 10 → 9)."""
    return t0 <= f.get("end", f["t"]) + margin and t1 >= f["t"] - margin


def filler_sounds(audio, voiced, fillers, win=10.0, everywhere=False, speech_span=None):
    """받아 적기가 지운 "음·어"를 소리로 찾는다.

    왜: Whisper는 "음·어"를 상당수 지운다(B 슬라이드 2에서 8회 이상 넣었는데 1~5회만 적힘, 실영상테스트 2절).
        initial prompt·hotwords로도 안 됐고(구현기록 36), mlx-whisper는 더 지웠다(구현기록 41).
    옛 기준표는 받아 적은 군말이 있는 10초 창만 사용한다. 1.2는 분당 횟수를 계산하는 발표 구간(speech_span) 전체를 사용한다.
    입력: audio 16kHz, voiced 10ms 목소리 여부(voiced_mask), fillers 받아 적은 군말 [{t, end}], win 구간 길이(초)
    출력: [{t, end, word: "(음·어 소리)", source: "sound"}] — 받아 적은 군말과 0.3초 안에 겹치는 것은 뺀다
    """
    gate = {int(f["t"] // win) for f in fillers}
    if not gate and not everywhere:
        return []
    first_frame = 0
    if speech_span is not None:
        start, end = speech_span
        first_frame = max(0, int(np.ceil(start * 100 - 1e-6)))
        last_frame = min(len(audio) // (SR // 100), int(np.floor(end * 100 + 1e-6)))
        if last_frame <= first_frame:
            return []
        audio = audio[first_frame * (SR // 100):last_frame * (SR // 100)]
        # 음량 기준과 소리 특징을 자른 구간에서 계산한다. 밖의 소리는 음량 백분위나 pYIN·MFCC 창에 들어오지 않는다.
        _, voiced = voiced_mask(audio)
        voiced = voiced[:last_frame - first_frame]
    if np.count_nonzero(voiced) < 100:
        return []
    cfg = FILLER_SOUND
    f0, _, _ = librosa.pyin(audio, fmin=70, fmax=400, sr=SR, frame_length=1024, hop_length=160)
    mf = librosa.feature.mfcc(y=audio, sr=SR, n_mfcc=13, hop_length=160)
    n = min(len(voiced), len(f0), mf.shape[1])
    voiced, f0, mf = voiced[:n], f0[:n], mf[:, :n]
    flux = np.r_[0, np.mean(np.abs(np.diff(mf[1:], axis=1)), axis=0)]
    sm = np.convolve(flux, np.ones(15) / 15, mode="same")
    st = 12 * np.log2(f0 / 100)
    has = voiced & ~np.isnan(st)
    if has.sum() < 100:
        return []
    thr = np.percentile(sm[has], cfg["flux_q"])
    W = 25  # 0.25초 창을 밀며 "변하지 않는 소리"를 표시
    from numpy.lib.stride_tricks import sliding_window_view as sw
    s, vv, ff = sw(st, W), sw(voiced, W), sw(sm, W)
    nanr = np.isnan(s).mean(1)
    std = np.nanstd(np.where(np.isnan(s), np.nanmean(np.where(np.isnan(s), 0, s), 1, keepdims=True), s), 1)
    good = (nanr < 0.2) & (vv.mean(1) > 0.9) & (std < cfg["pitch_std_st"]) & (ff.mean(1) < thr)
    ok = np.zeros(n, bool)
    for i in np.where(good)[0]:
        ok[i:i + W] = True
    d = np.diff(np.r_[0, ok.astype(int), 0])
    out = []
    for a, b in zip(np.where(d == 1)[0], np.where(d == -1)[0]):
        if not (cfg["min_sec"] * 100 <= b - a <= cfg["max_sec"] * 100):
            continue
        pre, post = voiced[max(0, a - cfg["near_frames"]):a], voiced[b:b + cfg["near_frames"]]
        # 앞과 뒤 **모두** 짧은 멈춤이 있어야 군말로 센다(12/4, 기준표 1.4.2). 예전엔 한쪽만 있어도 셌는데, 기준표 1.2부터
        # 발표 전체에서 소리 검출을 하자 단어 안의 늘어진 모음·말끝 여운이 군말로 잡혀 12/1 녹화 6편이 13~45개(분당 3~7회)였다.
        # 양쪽 멈춤으로 바꾸면 2~6개로 줄고, 사람이 표시한 군말 두 곳(녹화03 157초, 녹화05 167초)은 그대로 잡힌다(진행기록 12/4)
        if (~pre).sum() < cfg["pause_frames"] or (~post).sum() < cfg["pause_frames"]:
            continue  # 앞이나 뒤에 짧은 멈춤이 없으면 말에 붙은 소리(늘어진 모음·말끝 여운)일 가능성이 큼
        t0, t1 = (a + first_frame) / 100, (b + first_frame) / 100
        # 받아 적은 군말과 같은 소리면 뺀다: 소리 구간 [t0, t1]이 군말 구간 ±0.3초와 조금이라도 겹치면 같은 것.
        # 예전엔 시작 시각 t0만 봐서, 받아 적기의 단어 시각이 늦게 찍힌 "음"(22.28초)보다 0.43초 일찍 시작한 같은 소리(21.85초)를
        # 다른 군말로 한 번 더 셌다(군말 12개를 넣은 시험 녹음). 분당 군말 → 전달력 점수에 이어지므로 따로 PR로 영향을 잼
        if (everywhere or int(t0 // win) in gate) and not any(same_filler(t0, t1, f) for f in fillers):
            out.append({"t": round(t0, 2), "end": round(t1, 2), "word": "(음·어 소리)", "source": "sound"})
    return out


def mid_sentence_pause_ratio(words, voiced):
    """문장이 끝나지 않은 단어 사이에서 0.5초 이상 이어지는 무음의 비율."""
    spoken = [w for w in words if re.search(r"[가-힣A-Za-z0-9]", w["word"])]
    if len(spoken) < 2:
        return None
    silent_frames = 0
    for a, b in zip(spoken, spoken[1:]):
        if b["start"] - a["end"] < 0.5 - 1e-6 or re.search(r"[.?!。]$", a["word"].strip()):
            continue
        first = max(0, int(np.ceil(a["end"] * 100 - 1e-6)))
        last = max(first, int(np.floor(b["start"] * 100 + 1e-6)))
        # 양끝에 유성 표시를 넣어 다음 단어까지 이어진 무음도 닫힌 구간으로 센다.
        edges = np.flatnonzero(np.diff(np.r_[True, voiced[first:last], True]))
        lengths = edges[1::2] - edges[::2]
        silent_frames += int(lengths[lengths >= 50].sum())
    return silent_frames / 100 / max(spoken[-1]["end"] - spoken[0]["start"], 1.0)


def pause_events(words, voiced, seg):
    """멈춤 사건: 문장 중간 긴 멈춤(hesitations)과 문장 사이 긴 침묵(long_silences).

    멈춤은 음량(voiced)으로 찾는다(Whisper 단어 시각은 침묵까지 늘어나는 경우가 많음). analyze_audio와 다시 채점(tools/remotion.py)이
    같은 판정을 쓰도록 함수로 뺐다 — 예전엔 remotion이 이것을 다시 계산하지 않아, 기준표 0.8로 다시 채점한 리포트에 긴 침묵이 0개였다(구현기록 80).
    입력: words 받아 적은 단어, voiced 0.02초 단위 말소리 여부, seg 기준표 segments(hesitation_pause_sec, long_silence_sec)
    출력: (hes, long_sil) — long_sil은 기준표에 long_silence_sec가 없으면(옛 기준표) None = 옛 결과 그대로
    """
    hes, long_sil = [], []
    long_sec = seg.get("long_silence_sec")
    for s0, s1 in silences(voiced, seg["hesitation_pause_sec"], words[0]["start"], words[-1]["end"]):
        prev = [w for w in words if w["start"] < s0]
        if prev and (not SENT_END.search(prev[-1]["word"]) or is_filler(prev[-1]["word"])):
            hes.append({"start": round(s0, 2), "end": round(s1, 2), "after": prev[-1]["word"]})
        elif prev and long_sec is not None and s1 - s0 >= long_sec:
            # 문장 사이 긴 침묵(구현기록 69): 문장이 끝난 뒤 long_silence_sec 이상 말이 없음. 문장 중간 멈춤(위)과 따로 센다.
            #   기준 3.5초: [실영상] 영상 9개의 문장 사이 침묵 중 녹화 가이드가 일부러 넣은 "5초 침묵"(B 영상 S5)은 4.0·4.9·5.4초,
            #   그 밖은 길어야 3.3초 → 3.5초면 넣은 것 3개를 다 잡고 그 밖은 0개. 점수에는 안 쓰고 구간 지적만(결정기록 20)
            long_sil.append({"start": round(s0, 2), "end": round(s1, 2), "after": prev[-1]["word"]})
    return hes, (long_sil if long_sec is not None else None)


# ── 비교용 유창성·운율 지표 (점수 밖, v0.9 점수 그대로 — 수요일 사람 채점과 맞대 볼 지표) ──────────────
# 근거: reports/음절 단위 운율 유창성 지표.md(06 분석엔진, 11/30 조사)
PAUSE_MIN_SEC = 0.25  # [연구] 쉼으로 셀 최소 길이 — De Jong & Bosker 2013 "250ms가 좋은 선택"(쉼 횟수가 숙달도와 가장 잘 맞음),
#                       Suzuki·Kormos·Uchihara 2021 메타분석에서 200/250/400ms 사이 상관 차이 없음(−.56/−.57/−.57)
PAUSE_NORM_SEC = 0.10  # [연구] 한국어 규준 비교용 — 이나라 외 2017(412명 낭독, 조음속도 6.0음절/초)이 100ms 쉼 기준
LONG_PAUSE_SEC = 2.0   # [설계값] "아주 긴 쉼" 따로 세기 — 문헌 기준 없음, 사람 채점과 맞대 볼 값
LOUD_STEP_SEC = 0.10   # [설계값] 강약 변화를 볼 단위 — 음절(평소 0.2초) 반쯤, 10ms 프레임은 자음·모음 차이까지 섞여 너무 잘다


OCTAVE_LOW, OCTAVE_HIGH = 0.62, 1.9  # [설계값] 목소리 중앙값 대비 이 범위 밖은 옥타브 오류로 본다(아래 설명)


def octave_filtered(hz):
    """높낮이(Hz) 중 옥타브 오류로 보이는 값을 뺀다: 중앙값의 0.62배 미만(절반 높이 근처·그 아래) 또는 1.9배 초과(두 배 근처).

    왜 이 방식: 처음엔 화자 맞춤 범위 [0.75×하위 25%, 1.5×상위 25%]를 썼는데, 한 높이가 75% 넘게 차지하면 상한이 그 높이의 1.5배가 되어
      실제 강조(200→320Hz, 8.14반음)까지 0반음으로 지웠다(팀 리뷰 #141). 옥타브 오류는 중심의 거의 절반·두 배로 튀는 값이라
      중앙값 대비 비율로만 거르면 강조(1.6배 = +8반음)는 남고 오류만 빠진다.
    확인: 합성 200→320Hz 강조 8.14 → 8.14반음 그대로 / 녹화01(중앙 227Hz, 11%가 70~85Hz) 21.6 → 7.2반음 / 녹화03 9.4 → 7.6
    0.62(−8.3반음)·1.9(+11.1반음): 절반(0.5)·두 배(2.0)와 말할 때 흔한 높낮이 폭(약 ±8반음) 사이에 둔 설계값 — 사람 채점과 맞대 볼 값
    """
    hz = np.asarray(hz, float)
    if len(hz) == 0:
        return hz
    med = np.median(hz)
    return hz[(hz >= OCTAVE_LOW * med) & (hz <= OCTAVE_HIGH * med)]


def fluency_prosody(words, db, voiced, start=None, end=None):
    """쉼·조음 속도·발화 중 강약 변화 (점수에 안 씀, report.prosody에 더함).

    입력: words 받아 적은 단어(start·end·word), db·voiced = voiced_mask 결과(10ms 프레임), start·end 볼 구간(초, None이면 첫말~끝말)
    출력: {"pauses": {...}, "articulation": {...}, "loudness_variation": {...}} — 단어가 없으면 각 값 None
      pauses: 첫말~끝말 사이 PAUSE_MIN_SEC(0.25초) 이상 무음
        count·per_min(말한 시간 1분당), within·between(쉼 앞 단어가 . ? ! , 로 끝나면 절·문장 경계(between), 아니면 절 안쪽(within).
        받아 적기가 연결어미 뒤("…하고,")에 쉼표를 찍으므로 쉼표를 절 경계로 본다 — 처음엔 . ? !만 봐서 녹화01 쉼 111개 중 80개가 "안쪽"),
        median_sec(쉼 길이 분포가 한쪽으로 치우쳐 평균 대신 중앙값), long_count(2초 이상), count_100ms(한국어 규준 비교용)
        왜 안쪽·경계를 나누나: 메타분석에서 절 중간 쉼(−.72)이 절 사이 쉼(−.48)보다 유창성 평가와 강하게 이어짐(유의, Q=4.01)
      articulation: 조음 속도 = 군말 뺀 음절 수 ÷ (첫말~끝말 시간 − 0.25초 이상 쉼 합)
        rate(음절/초)·unit·syllables·span_sec·excluded_pause_sec·phonation_sec·pause_min_sec를 함께 남겨 기존 spm(1초 이상 멈춤만 뺌,
        음절/분)과 단위·뺀 시간이 다름을 비교할 수 있게 한다. 한국어 낭독 규준 약 6.0음절/초(청년 6.7, 100ms 쉼 기준)
      첫말~끝말은 실제 말소리 프레임으로 좁힌다(끝 무음이 조음 시간에 더해지지 않게)
      loudness_variation: 말하는 동안의 강약 변화 — 목소리 프레임 dB를 0.1초씩 중앙값으로 묶어
        sd_db(표준편차)·range_db(10~90 백분위 폭)·steps(묶음 수). 상대값이라 마이크 음량·거리와 무관(같은 dB 이동은 표준편차를 안 바꿈).
        마이크 품질(scenes.capture의 말소리-바탕 대비)·핵심 문장 강조(scenes 장면 카드)와 다른 것: 그 둘은 소리 크기 수준·특정 문장,
        이것은 발화 전체의 오르내림 폭. 근거: Van Zant & Berger 2020(JPSP, 실험) 음량 변동이 설득(β=.06)·지각된 자신감을 거쳐 효과
    """
    out = {"pauses": None, "articulation": None, "loudness_variation": None}
    ws = [w for w in words or [] if (start is None or w["end"] > start) and (end is None or w["start"] < end)]
    if not ws:
        return out
    a, b = ws[0]["start"], ws[-1]["end"]
    # 첫말·끝말 시각을 실제 말소리가 있는 프레임으로 좁힌다 — 받아 적기는 마지막 단어 끝 시각을 뒤 무음까지 늘이는 일이 많고,
    # silences()는 다시 말소리가 나와야 쉼을 닫으므로 맨 끝 무음은 쉼으로 안 잡혀 조음 시간에 더해졌다
    # (팀 리뷰 #141: 끝에 무음 0.5초가 붙은 예에서 조음 시간이 1.5초가 아니라 2초)
    vi = np.where(voiced[int(a * 100):min(int(b * 100), len(voiced))])[0]
    if len(vi):
        a, b = (int(a * 100) + vi[0]) / 100, (int(a * 100) + vi[-1] + 1) / 100
    span = max(b - a, 0.0)
    gaps = silences(voiced, PAUSE_MIN_SEC, a, b)
    starts = [(w["start"], w["word"].strip()) for w in ws]

    def between(t):
        # 쉼 직전에 "시작한" 단어를 본다 — 받아 적기는 단어 끝 시각을 뒤 침묵까지 늘이는 일이 많아 "끝 시각 ≤ 쉼 시작"으로 찾으면
        # "들어옵니다. ▮"처럼 분명한 문장 끝도 그 앞 단어를 잡아 안쪽 쉼으로 잘못 셌다(녹화01 확인)
        prev = [wd for st, wd in starts if st < t]
        return bool(prev) and prev[-1][-1:] in ".?!,"

    excl = sum(e - s for s, e in gaps)
    phon = max(span - excl, 0.0)
    durs = sorted(e - s for s, e in gaps)
    within = sum(1 for s, _ in gaps if not between(s))
    out["pauses"] = {"threshold_sec": PAUSE_MIN_SEC, "count": len(gaps), "within": within, "between": len(gaps) - within,
                     "per_min": round(len(gaps) / (phon / 60), 2) if phon > 0 else None,
                     "within_per_min": round(within / (phon / 60), 2) if phon > 0 else None,
                     "median_sec": round(float(np.median(durs)), 3) if durs else None,
                     "long_count": sum(1 for d in durs if d >= LONG_PAUSE_SEC), "long_threshold_sec": LONG_PAUSE_SEC,
                     "count_100ms": len(silences(voiced, PAUSE_NORM_SEC, a, b))}
    syl = sum(syllables(w["word"]) for w in ws if not is_filler(w["word"]))
    out["articulation"] = {"rate": round(syl / phon, 2) if phon > 0 else None, "unit": "음절/초", "syllables": syl,
                           "span_sec": round(span, 2), "excluded_pause_sec": round(excl, 2), "phonation_sec": round(phon, 2),
                           "pause_min_sec": PAUSE_MIN_SEC}
    step = int(LOUD_STEP_SEC * 100)
    meds = []
    for i in range(int(a * 100), min(int(b * 100), len(db)), step):
        x = db[i:i + step][voiced[i:i + step]]
        if len(x) >= step // 2:  # 묶음의 절반 이상이 목소리일 때만(쉼·숨소리 묶음은 뺌)
            meds.append(float(np.median(x)))
    if len(meds) >= 20:  # 말한 시간 2초 이상
        out["loudness_variation"] = {"sd_db": round(float(np.std(meds)), 2),
                                     "range_db": round(float(np.ptp(np.percentile(meds, [10, 90]))), 2),
                                     "steps": len(meds), "step_sec": LOUD_STEP_SEC}
    return out


def analyze_audio(audio, words, rules, script=None, levels=None, prosody=None, start=0.0):
    """받아 적은 단어와 소리로 말 지표, 1초 그래프, 사건 목록을 만든다.

    입력: audio = 16kHz 소리, words = transcribe 결과(또는 SRT에서 만든 단어), rules = rubric.json 전체
          script = 대본(있으면 대본에 없는 말버릇 낱말 "그러니까" 등도 군말로 셈)
          levels = 같은 start로 계산한 voiced_mask 결과(선택)
    출력: (지표 m, 그래프 series, 사건 events, 길이 dur초)
      지표 m (잴 수 없으면 None):
        spm = 평균 말 속도(음절/분, 군말 빼고, 1초+ 멈춤 뺀 시간 기준)
        fast_ratio = 10초 창 중 fast_spm(380)을 넘은 창 비율
        filler_per_min = 분당 군말, hesitation_per_min = 분당 문장 중간 긴 멈춤
        clarity = 평균 인식 확신도(명료도 대용), quiet_ratio = 작게 말한 문장 비율
        trailing_drop_db = 문장 끝 0.6초가 몸통보다 작아진 dB 평균, pitch_std_st = 억양 변화(반음 표준편차)
      그래프 series: db(음량), pitch(높이 Hz), spm(앞뒤 3초 말 속도) — 1초마다 값 하나, 없으면 None
      사건 events: rate_windows(10초 창 속도), fillers[{t, end, word, source: words|sound}], hesitations[{start, end, after}],
                   quiet(작은 문장), trailing[{t, drop}](문장별 말끝 감소)
    기준값(rubric.json segments):
      - window_sec 10초: 구간 지적 단위, 근거 기록 없음(설계값)
      - fast_spm 380: [연구에서 계산] 청년층 평균 327음절/분(Lee 외 2017)의 약 1.16배, 2024 연구의 "빠름" 조건(1.2배)과 비슷(평가기준_근거조사.md).
        10초 창 "말이 빨라요" 지적은 v0.5부터 본인 기준(scoring.find_segments), 이 비율 지표는 그대로 380
      - hesitation_pause_sec 1.5초: [연구] Campione & Véronis 2002(긴 휴지 중심 약 1.6초), 유승미·이석재 2022(한국어 자유발화)
      - 문장 중간 멈춤만 머뭇거림: 멈춤 앞 단어가 문장 끝(. ? !)이 아니거나 군말이면 — 문장 사이 쉼은 정상으로 본다
      - 말끝 = 문장 마지막 0.6초, 단어 4개 미만 문장은 뺌: 근거 기록 없음
      - 10초 창 속도는 말한 시간 3초 이상일 때만, 1초 그래프 속도는 앞뒤 3초에서 1.5초 이상 말했을 때만: 설계값
      - 억양은 목소리 프레임 50개(1초) 이상일 때만, 반음 = 12·log2(높이 / 중앙값): 설계값
    관련 기록: 결정기록 10·11, 구현기록 25·28
    """
    dur = len(audio) / SR
    t0 = max(0.0, float(start or 0.0))
    db, voiced = levels if levels is not None else voiced_mask(audio, start=t0)
    f0 = pitch_track(audio)
    # 점검 구간의 높낮이도 지표에서 빼고, 사건과 그래프는 녹화 시각으로 남긴다.
    if t0 > 0:
        f0 = f0.copy()
        f0[:int(t0 * 50)] = np.nan  # f0는 20ms 단위
    seg = rules["segments"]

    def mean_db(a, b):
        """a~b초 사이 목소리 프레임만의 평균 dB. 목소리 프레임이 5개(50ms) 미만이면 nan."""
        sl = slice(int(a * 100), max(int(b * 100), int(a * 100) + 1))
        x = db[sl][voiced[sl]]
        return float(np.mean(x)) if len(x) >= 5 else np.nan

    m, series, events = {}, {}, {"hesitations": [], "fillers": []}
    # 대본에 없는 말버릇 낱말("그러니까")도 군말 — 군말로 세면서 말 속도 음절에도 넣던 것을 막으려고 위로 올림(구현기록 218)
    tokens = None
    if script and script.strip():
        from collections import Counter
        tokens = Counter(re.sub(r"[^가-힣 ]", " ", re.sub(r"\[[^\]]*\]", " ", script)).split())
    fill = lambda w: is_filler(w["word"]) or filler_marker(w["word"], tokens)  # noqa: E731 — 군말 하나의 기준
    if words:
        # ── 1) 평균 말 속도: 군말(음·어 + 대본에 없는 말버릇 낱말)을 뺀 음절 수 / 말한 시간(1초+ 멈춤 뺌)
        st, _ = speaking_time(words, voiced=voiced)
        syl = sum(syllables(w["word"]) for w in words if not fill(w))
        m["spm"] = syl / st * 60 if st > 0 else None

        # ── 2) 10초 창별 속도 → 빠른 구간 비율 (창 안에서 3초 이상 말했을 때만)
        win = seg["window_sec"]
        windows = []
        for a in np.arange(t0, dur, win):  # 발표 시작부터 10초 창 (start=0이면 예전과 같음)
            st_w, ws = speaking_time(words, a, a + win, voiced=voiced)
            if st_w >= 3:
                s = sum(syllables(w["word"]) for w in ws if not fill(w))
                windows.append({"start": float(a), "end": float(min(a + win, dur)), "spm": s / st_w * 60})
        m["fast_ratio"] = (sum(w["spm"] > seg["fast_spm"] for w in windows) / len(windows)) if windows else None
        events["rate_windows"] = windows

        # ── 3) 군말: 받아 적은 "음·어" + 대본에 없는 말버릇 낱말 + 소리로 찾은 "음·어" → 분당 횟수
        fl = [w for w in words if fill(w)]
        said = [{"t": w["start"], "end": w["end"], "word": w["word"], "source": "words"} for w in fl]
        # 분당 횟수의 분모 = 첫 말 ~ 마지막 말 구간(speech_window: 앞 1초·뒤 1.5초 여유). 예전엔 녹화 전체 길이라
        # 앞뒤 대기가 길수록 군말·멈춤이 적게 계산됐다 — 녹화 300초 중 말한 구간 120초·군말 10회면 2.0회/분(5.0점), 이제 약 4.8회/분(구현기록 218)
        sw = speech_window(words, dur)
        sw["start"] = max(sw["start"], t0)  # 첫 말 직전 여유가 준비 구간으로 들어가지 않게 한다.
        events["speech_window"] = sw
        everywhere = bool(seg.get("filler_sound_all"))
        speech_span = (sw["start"], sw["end"]) if everywhere else None
        detected = filler_sounds(audio, voiced, said, everywhere=everywhere, speech_span=speech_span)
        events["fillers"] = sorted((f for f in said + detected if f["t"] >= t0 - 1e-6), key=lambda f: f["t"])
        # 이 회차 군말을 앞뒤 모두 멈춤 규칙으로 쟀다는 표시 — 다시 채점(rescore)은 저장된 군말을 그대로 쓰므로, 이 표시가 있는 회차만
        # 비교 조건에 +filler-iso를 붙인다(#424 지원 님 리뷰: 예전 군말에 새 버전만 붙는 것 막기)
        events["filler_rule"] = "isolated"
        minutes = max(sw["end"] - sw["start"], 1.0) / 60
        m["filler_per_min"] = len(events["fillers"]) / minutes
        # 회차 비교용 군말 총횟수 (점수에는 분당 값을 쓰고, 이건 보여 주기만 — 팀 요청, 구현기록 48)
        m["filler_count"] = len(events["fillers"])

        # ── 4) 머뭇거림 = 문장 중간 긴 멈춤. 멈춤은 음량으로 찾는다 (Whisper 단어 시각은 침묵까지 늘어나는 경우가 많음)
        hes, long_sil = pause_events(words, voiced, seg)
        events["hesitations"] = hes
        if long_sil is not None:
            events["long_silences"] = long_sil
        m["hesitation_per_min"] = len(hes) / minutes
        # 0.5초 [설계값]: 짧은 숨을 빼고 문장 중간의 실제 무음만 센다 (기준표 1.2, 구현기록 222).
        m["pause_ratio"] = mid_sentence_pause_ratio(words, voiced)

        # ── 5) 명료도 = 군말 뺀 단어의 평균 인식 확신도(대용 지표, 근거 없음 — 평가기준_근거조사.md)
        # 사람이 고친 SRT 자막을 쓰면 인식 신뢰도가 없으므로 명료도는 측정 불가
        probs = [w["prob"] for w in words if w.get("prob") is not None and not is_filler(w["word"])]
        m["clarity"] = float(np.mean(probs)) if probs else None

        # ── 6) 작게 말한 문장 (quiet_sentences)
        sents = sentences(words)  # 아래 말끝 음량에서도 씀
        events["quiet"], m["quiet_ratio"] = quiet_sentences(words, db, voiced, seg["quiet_db"])

        # ── 7) 말끝 음량: 문장 몸통 평균 dB - 마지막 0.6초 평균 dB
        drops = []
        for s in sents:
            if len(s) < 4:
                continue
            body = mean_db(s[0]["start"], s[-1]["end"] - 0.6)
            tail = mean_db(max(s[-1]["end"] - 0.6, s[0]["start"]), s[-1]["end"])
            if not np.isnan(body) and not np.isnan(tail):
                drops.append({"t": s[-1]["end"], "drop": body - tail})
        events["trailing"] = drops
        m["trailing_drop_db"] = float(np.mean([d["drop"] for d in drops])) if drops else None
    else:
        for k in ("spm", "fast_ratio", "filler_per_min", "hesitation_per_min", "clarity",
                  "quiet_ratio", "trailing_drop_db", "pause_ratio"):
            m[k] = None

    # ── 8) 억양 변화: 목소리 높이를 반음으로 바꾼 표준편차 (반음이라 남녀 목소리 높이 차이가 없어진다)
    # 발표 구간(speech_window)의 목소리만, 옥타브 오류(절반·두 배로 튄 값)는 빼고(구현기록 221). 예전엔 녹음 전체에 거르기 없이 써서
    # 프레임 5%만 두 배로 잘못 잡혀도 2.0 → 3.3반음(2.99점 → 5.0점). 거르기는 prosody의 pitch_range_st와 같은 octave_filtered
    sw0 = speech_window(words, dur) if words else {"start": None}
    v = f0[int(sw0["start"] * 50):int(sw0["end"] * 50)] if sw0["start"] is not None else f0
    v = v[np.isfinite(v) & (v > 0)]
    kept = octave_filtered(v)
    v = kept if len(kept) > 50 else v
    if len(v) > 50:
        st = 12 * np.log2(v / np.median(v))
        m["pitch_std_st"] = float(np.std(st))
    else:
        m["pitch_std_st"] = None

    # 같은 pYIN 결과로 계산해 추가 추론 없이 발표 구간의 억양 폭을 남긴다.
    win = speech_window(words, dur)
    if prosody is not None and win["start"] is not None:
        region = f0[int(win["start"] * 50):int(win["end"] * 50)]
        hz = region[np.isfinite(region) & (region > 0)]
        if len(hz) > 50:
            # 옥타브 오류를 걸러 낸 뒤 10–90 백분위 폭(반음) — octave_filtered 설명. 거르기 전 값·뺀 비율도 남긴다.
            # 점수에 쓰는 pitch_std_st(v0.9)는 그대로 둔다 — 같은 거르기를 1.0 기준표 후보 때 함께 판단
            kept = octave_filtered(hz)
            prosody["pitch_range_raw_st"] = round(float(np.ptp(np.percentile(12 * np.log2(hz), [10, 90]))), 2)
            prosody["pitch_octave_suspect_ratio"] = round(1 - len(kept) / len(hz), 3)
            base = kept if len(kept) > 50 else hz
            prosody["pitch_range_st"] = float(np.ptp(np.percentile(12 * np.log2(base), [10, 90])))
    if prosody is not None:
        # 비교용 쉼·조음 속도·강약 변화 (점수 밖, v0.9 그대로 — 수요일 사람 채점과 맞대 볼 지표). 높낮이 폭은 위 pitch_range_st 재사용
        prosody.update(fluency_prosody(words, db, voiced))

    # ── 9) 1초 간격 그래프용 시계열
    n = int(np.ceil(dur))
    # 1초 안에서 목소리 있는 프레임만 평균 (침묵은 빈칸)
    series["db"] = []
    for i in range(n):
        x = db[i * 100:(i + 1) * 100][voiced[i * 100:(i + 1) * 100]]
        series["db"].append(round(float(np.mean(x)), 1) if len(x) >= 10 else None)
    series["pitch"] = []
    for i in range(n):
        x = f0[i * 50:(i + 1) * 50]
        x = x[~np.isnan(x)]
        series["pitch"].append(round(float(np.median(x)), 1) if len(x) >= 5 else None)
    series["spm"] = []
    for i in range(n):
        st_w, ws = speaking_time(words, i - 3, i + 3, voiced=voiced)
        s = sum(syllables(w["word"]) for w in ws if not fill(w))
        series["spm"].append(round(s / st_w * 60) if st_w >= 1.5 else None)
    return m, series, events, dur


def _stamp(t):
    """초 → SRT 시각 문자열 "시:분:초,밀리초"."""
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def to_srt(sents):
    """문장 목록 [{start, end, text}] → SRT 자막 글자(사람이 받아 적기를 고칠 때 내려받는 파일)."""
    return "\n".join(f"{i + 1}\n{_stamp(s['start'])} --> {_stamp(s['end'])}\n{s['text']}\n" for i, s in enumerate(sents))


def srt_to_words(text):
    """사람이 고친 SRT 자막 → 단어 목록. 자막 한 줄의 시간을 음절 수 비율로 단어에 나눠 준다.
    (방식 출처: gesture-script-demo(Cue)의 SRT 가져오기. 단어 시각은 Whisper보다 거칠다)

    입력: SRT 글자. 출력: transcribe와 같은 형식의 단어 목록(prob는 None → 명료도는 측정 불가)
    오류: 시간순이 아니거나 문장이 없으면 ValueError
    """
    def sec(s):
        """SRT 시각 "시:분:초,밀리초" → 초."""
        h, m, x = s.replace(",", ".").split(":")
        return int(h) * 3600 + int(m) * 60 + float(x)
    words, last = [], -1
    for block in re.split(r"\n\s*\n", text.replace("\r", "").strip()):
        lines = block.split("\n")
        i = next((k for k, l in enumerate(lines) if "-->" in l), None)
        m = i is not None and re.search(r"(\d{2}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,.]\d{3})", lines[i])
        if not m:
            continue
        a, b = sec(m.group(1)), sec(m.group(2))
        toks = " ".join(lines[i + 1:]).split()
        if a < last or not toks:
            raise ValueError("시간순으로 정렬된 올바른 SRT 자막이 아닙니다")
        b = max(b, a + 0.1)  # Whisper가 길이 0으로 낸 짧은 군말 줄도 받는다
        last = a
        w = [max(syllables(t), 1) for t in toks]
        t = a
        for tok, n in zip(toks, w):
            d = (b - a) * n / sum(w)
            words.append({"start": round(t, 2), "end": round(t + d, 2), "word": tok, "prob": None})
            t += d
    if not words:
        raise ValueError("SRT 자막에서 문장을 찾지 못했습니다")
    return words
