# 발표 분석 엔진 (ai/analysis-engine)

발표 **영상 + 발표 자료(pptx·pdf) + 스크립트**를 분석해 리포트(`report.json`, 형식 1.8)를 만드는 서버와 시험 화면.
점수는 규칙 코드(`rubric.json`, 기준표 0.9)가 내고, LLM은 판정을 돕고 코칭 문장을 쓴다.

## 실행 환경 (2026-11-09에 이 구성으로 시험함)

| 항목 | 버전·내용 |
|---|---|
| Python | **3.12** (`.python-version`, 시험은 3.12.13) |
| 패키지 | `requirements.txt`(직접 쓰는 패키지, 버전 고정) · `requirements.lock.txt`(의존 패키지까지 고정, macOS arm64에서 뽑음) |
| ffmpeg | 필요 (영상에서 소리 뽑기). 시험은 9.0 |
| LLM | **Ollama + `qwen3:8b`** (기본, 로컬). 시험은 Ollama 0.33, 모델 약 5.2GB |
| 받아 적기 | faster-whisper `large-v3-turbo` (첫 분석 때 약 1.6GB 자동 다운로드). NVIDIA GPU가 있으면 cuda, 없으면 cpu |
| 영상 감지 | 브라우저(Chrome)에서 MediaPipe Tasks Vision 0.10.14 (모델 파일 약 82MB, 아래 설치 4번) |

### LLM은 지금 무엇으로 도나
- **기본은 Ollama(로컬)다.** `LLM_PROVIDER` 기본값이 `ollama`이고, `http://localhost:11434`의 `qwen3:8b`를 부른다. 발표 내용이 컴퓨터 밖으로 나가지 않고 API 키가 필요 없다.
- `LLM_PROVIDER=openai`이면 OpenAI API(기본 `gpt-4o-mini`)로 묻는다. 키는 `OPENAI_API_KEY` 환경 변수로만 넣는다(파일·저장소에 두지 않음, 배포는 k8s Secret). 전사문 글이 OpenAI로 가고 영상·음성은 보내지 않는다.
  - 429·5xx는 1초·2초 쉬고 두 번까지 다시 보낸다(서버가 `Retry-After`를 주면 그 값, 최대 10초). 오류 문구에는 응답 본문 대신 오류 종류·코드만 남긴다.
  - `temperature`를 안 받는 모델이면 한 번 겪은 뒤로는 처음부터 빼고 보낸다.
- `LLM_PROVIDER=bedrock`이면 AWS Bedrock(Claude)으로 바뀌지만 **실제 계정으로는 아직 시험하지 않았다**(`anthropic` 패키지와 AWS 자격 증명 필요).
- LLM 요청은 엔진 전체에서 동시에 최대 `LLM_MAX_CONCURRENCY`개(기본 8)까지만 나간다. 동시에 묻기(`LLM_PARALLEL`)는 기본 꺼짐이다. Ollama 한 대는 동시에 보내도 빨라지지 않고, OpenAI는 빨라진다.

## 설치

```bash
cd ai/analysis-engine
# 1. Python 3.12 가상환경 + 패키지 (uv 사용 예. pip이면 python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt)
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
# 2. ffmpeg (macOS)
brew install ffmpeg
# 3. Ollama와 모델
brew install ollama   # 또는 https://ollama.com 에서 설치
ollama serve &        # 이미 켜져 있으면 생략
ollama pull qwen3:8b
# 4. 업로드 영상의 PPT 분석용 한국어 PaddleOCR (CPU)
uv venv --python 3.12 .venv-ocr
uv pip install --python .venv-ocr/bin/python -r requirements-ocr.txt
.venv-ocr/bin/python -c "from analysis.slide_video import korean_ocr; korean_ocr()"
```

## 실행

```bash
cd ai/analysis-engine
ENGINE_LOCAL_NO_AUTH=1 .venv/bin/uvicorn server:app --host 127.0.0.1 --port 8000
```

로컬에서 API를 사용하는 시험 파일을 단독 실행할 때도 같은 설정을 한 명령에만 적용합니다.

```bash
ENGINE_LOCAL_NO_AUTH=1 .venv/bin/python tools/test_coaching_attach.py
```

- 리허설 화면은 React 앱(`frontend/`)에서 제공한다.
- API 문서(Swagger): http://localhost:8000/docs
- 분석 흐름: `POST /api/analyze` → `GET /api/jobs/{id}`가 `done` → `GET /api/reports/{id}`
  - 같은 접수 두 번 막기: 폼 칸 `idempotency_key`(백엔드 키 `attempt-{회차}-video-{영상}-{번호}`, 200자 이하). 같은 키가 다시 오면 새 작업을 만들지 않고 처음 작업 id를 돌려준다(엔진을 다시 켜도 기억)
  - 실패 리포트의 `error.code`: `VideoTooLong`·`VideoLengthUnknown`(영상 길이 상한 `MAX_VIDEO_MIN`), `MediaUrlExpired`(영상 주소 만료)
- AI 코치: `POST /api/reports/{sid}/ask` `{"question": "…"}` → 리포트 근거로 답 하나(저장 안 함). `ENGINE_TOKEN`이 없으면 403
- 녹화 중 받아 적기: `POST /api/live/sessions` → `POST /api/live/transcribe`(15~30초 조각, 앞 조각과 2.5초 겹침) → 분석 때 `timeline.live_caption.live_id`
  - 받아 적은 글 꺼내기: `GET /api/live/sessions/{live_id}/transcript?since=&final=` → 겹침을 정리한 확정 문장 `sentences[{start, end, text}]`와 이어 붙인 `text`. 다음 호출은 응답의 `next_since`를 `since`로 넘긴다. 녹화가 끝나 마지막 조각까지 보냈으면 `final=true`로 남은 문장을 모두 받는다. `missing`(조각이 오지 않은 구간)·`quiet`(받았는데 단어가 없는 구간)·`received_until`로 빠진 곳을 본다. 세션은 분석 접수 뒤에도 남고 2시간 안 쓰이면 지워진다(404, 세션 요청마다 청소). 제안·회차를 지울 때는 `DELETE /api/live/sessions/{live_id}`로 바로 지운다(없어도 200 `deleted:false`)
- 발표 전 질문 재료: `GET /api/projects/{pid}/qa_materials` → RFP·제안서·슬라이드만으로 만든 꼬리 질문 재료(요건 경계·RFP와 다른 제안·산술·위험한 곳). 매번 계산하고 저장하지 않으며 LLM을 쓰지 않는다. 발표 말이 필요한 재료(숫자 차이·빠뜨린 메시지·용어 바뀜)는 리포트 `qa_materials`에만 있고, 리포트가 오면 같은 `key`끼리 합친다
- 모든 API 칸 설명은 Swagger(`/docs`)와 `docs/openapi.json`, 리포트 칸은 `docs/report_json_형식_1.0.md`
- 실행하면 `data/`(영상·리포트·발표 건)가 생긴다. 개인정보가 있어 Git에서 뺐다(`.gitignore`)

## 환경 변수 (모두 선택, 없으면 기본값)

| 변수 | 기본 | 뜻 |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | `ollama` = 로컬 Ollama / `openai` = OpenAI API / `bedrock` = AWS Bedrock Claude(미시험) |
| `OLLAMA_URL` | `http://localhost:11434` | Ollama 주소 |
| `OLLAMA_API_TOKEN` | 없음 | Ollama 중계가 토큰을 요구할 때 Bearer 헤더로 보냄 |
| `LLM_MODEL` | `qwen3:8b` | Ollama 모델 |
| `OPENAI_API_KEY` | 없음 | openai일 때 키. 환경 변수로만 넣음(배포는 k8s Secret) |
| `OPENAI_MODEL` | `gpt-4o-mini` | openai일 때 모델 |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | openai일 때 주소(같은 형식의 다른 서버를 쓸 때만 바꿈) |
| `OPENAI_REASONING_EFFORT` | 없음 | 추론형 OpenAI 모델(gpt-5 계열)의 생각 분량(`none`·`minimal`·`low`…) |
| `LLM_CTX` | `8192` (openai면 `128000`, bedrock이면 `200000`) | LLM 입력 한도(토큰). 넘으면 나눠 묻고 리포트에 경고 |
| `LLM_VOTES` | `3` | 판정형 질문(메시지 전달·구성 체크)을 몇 번 물어 다수결할지 |
| `LLM_EXTRA_VOTES` | `2` | 구성 체크 표가 갈렸을 때(2:1)만 더 물을 표 수 → 5표 다수결. `0`이면 더 묻지 않음 |
| `LLM_SEED` | `7` | 판정·코칭의 고정 시드. 다수결 i번째 판단은 시드+i → 같은 입력이면 같은 점수. `off`면 시드 없이(예전 동작). OpenAI는 "최대한 같게"(보장 아님) |
| `LLM_PARALLEL` | `off` | LLM을 동시에 묻기: `off`(차례로) / `votes`(다수결을 동시에) / `stages`(메시지·구성·용어 단계를 동시에) / `all` |
| `LLM_MAX_CONCURRENCY` | `8` | 엔진 전체에서 동시에 나가는 LLM 요청 수 한도 |
| `BEDROCK_MODEL` | `anthropic.claude-opus-5-5` | bedrock일 때 모델 ID(실제 ID는 AWS 계정에서 확인 필요) |
| `AWS_REGION` | `us-east-1` | bedrock일 때 지역 |
| `BEDROCK_EFFORT` | `medium` | bedrock일 때 추론 강도 |
| `STT_MODEL` | `large-v3-turbo` | 받아 적기 모델 |
| `STT_DEVICE` | `auto` | `auto`(GPU 있으면 cuda) / `cuda` / `cpu` |
| `STT_COMPUTE` | cuda면 `float16`, cpu면 `int8` | 받아 적기 계산 정밀도 |
| `STT_GPU_URL` | 없음 | 있으면 받아 적기를 GPU 서버(`whisper_server.py`)로 보냄. 실패·바쁨이면 이 컴퓨터 CPU로 |
| `STT_TERMS` | 꺼짐 | `1`이면 발표 건 용어를 받아 적기 힌트로 넣음(효과가 없어 기본은 끔) |
| `STT_DOUBLE_CHECK` | 꺼짐 | `1`이면 최초 분석에서 숫자·공식 용어 앞뒤 최대 3초까지 같은 모델(온도 0, 빔 1, 힌트 없음)로 재전사한다. 목표 시각에서 신뢰할 만한 같은 종류의 다른 값·단위나 용어가 하나 검출되면 원본 `words[].double_check`에 “확인해 보세요”를 추가한다. SRT·재채점·빈 응답·반복·낮은 확신·불명확한 결과에는 새 표시를 만들지 않는다. 운영에서는 재전사 응답 헤더(`X-STT-Second-Pass: 1`)를 지원하는 Whisper GPU 서버를 먼저 배포하고 검증한 뒤 켠다. 구형 GPU 서버는 CPU 대체 경로를 사용한다. 표시는 현재 엔진 리포트 JSON에서 확인할 수 있다. |
| `RETENTION_DAYS` | `30` | 영상 보관 일수. 지나면 영상만 지우고 점수·전사문은 남김. `0`이면 안 지움 |
| `MEDIA_BUCKET`, `MEDIA_PREFIX` | `skala-gj-finalproj-g3-1`, `videos/` | `video_url`(S3 presigned GET)로 받을 때 허용하는 버킷·경로 |
| `MEDIA_URL_HOSTS` | 없음 | 로컬 시험용. 여기 적은 호스트와 정확히 같으면 버킷 검사 생략 |
| `MEDIA_URL_ALLOW_HTTP` | 꺼짐 | 로컬 시험용. `1`이면 `video_url`에 http도 허용(배포는 https만) |
| `MEDIA_MAX_MB`, `MEDIA_TMP_DIR` | `3584`, `/tmp/engine-media` | `video_url`로 받을 때 크기 한도(MB=MiB, 백엔드 영상 3GiB + 여유 512MB)·임시 디스크. 3584는 임시 디스크(`engine-media`)가 8Gi 이상일 때 — 두 건이 동시에 받을 수 있어서. 디스크가 작으면 낮춰 둠 |
| `EXTRACT_MAX_MB` | `320` | `/api/extract` RFP·제안서 크기 한도(MB=MiB, 백엔드 문서 300MB + 여유 20MB) |
| `MAX_VIDEO_MIN` | `20` | 영상 길이 상한(분). 넘으면 받아 적기 전에 실패(`error.code` = `VideoTooLong`), `0`이면 끔 |
| `ENGINE_TOKEN` | 배포 필수 | Kubernetes에서는 비어 있으면 시작을 거부한다. 로컬 무인증 개발은 루프백에서 ENGINE_LOCAL_NO_AUTH=1로 명시한다. 설정하면 `/api/` 요청에 `X-Engine-Token` 헤더가 같아야 함(다르거나 없으면 401). 예외: k8s 확인용 `GET /api/rubric`. 백엔드는 같은 값을 모든 엔진 호출에 붙임. 없으면 AI 코치 `POST /api/reports/{sid}/ask`는 403(꺼짐). |
| `COVERAGE_LLM`, `COVERAGE_LLM_ROWS` | `on`, `40` | 배점 커버리지에서 요구사항 줄을 LLM으로 확인할지와 최대 줄 수. `off`면 낱말 비율로만 판정 |
| `MORPH_TIMEOUT` | `60` | 말버릇 형태소 분석 제한 시간(초). 넘거나 실패하면 띄어쓰기 낱말로 대신 |

## 폴더

| 위치 | 내용 |
|---|---|
| `server.py`, `api_docs.py` | FastAPI 서버(API·작업 줄), Swagger 설명 |
| `analysis/` | 분석 엔진: `pipeline.py`(전체 순서), `audio.py`(받아 적기·말 지표), `motion.py`(몸 지표), `scoring.py`(점수·구간 지적), `llm.py`(LLM 판정·코칭) 등 |
| `rubric.json` | 기준표(지표별 만점 기준·비중, 버전 0.9) |
| `web/` | 시험용 예시 자료(`web/samples/` 가상 한빛시 RFP·제안서·스크립트)와 React에 복사하는 감지 원본 `web/js/vision/`(Worker·MotionDetector·손짓 판정, 팀 앱과 같이 씀 — `tools/sync_vision_to_frontend.sh`) |
| `tools/` | 다시 분석·비교·시험 도구 |
| `samples/` | 예시 데이터(합성 음성 대본, 옛 형식 리포트) |
| `docs/` | 팀과의 데이터 계약과 모델 비교 자료(아래) |

### docs/
| 파일 | 내용 |
|---|---|
| `report_json_형식_1.0.md` | report.json 칸 설명(지금 형식 1.8) |
| `기준값_근거표.md` | 기준표 0.9의 기준값마다 근거 등급(`tools/basis_table.py`가 만듦) |
| `openapi.json` | API 정의(Postman으로 불러오기 가능, Swagger와 같음) |
| `모델비교.md`, `상용모델_조사.md`, `stt_compare.json` | 받아 적기 모델 비교 자료 |

`docs/`가 없어도 서버는 뜬다(모델 비교 화면의 문서 링크·표만 비게 됨).
