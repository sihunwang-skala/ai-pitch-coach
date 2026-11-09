# 발표 분석 엔진 (ai/analysis-engine)

발표 **영상 + 발표 자료(pptx·pdf) + 스크립트**를 분석해 리포트(`report.json`, 형식 1.1)를 만드는 서버와 시험 화면.
점수는 규칙 코드(`rubric.json`, 기준표 0.6)가 내고, LLM은 판정을 돕고 코칭 문장을 쓴다.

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
- **지금은 Ollama(로컬)로 실행한다.** `LLM_PROVIDER` 기본값이 `ollama`이고, `http://localhost:11434`의 `qwen3:8b`를 부른다. 발표 내용이 컴퓨터 밖으로 나가지 않고 API 키가 필요 없다.
- `LLM_PROVIDER=bedrock`이면 AWS Bedrock(Claude)으로 바뀌지만 **실제 계정으로는 아직 시험하지 않았다**(`anthropic` 패키지와 AWS 자격 증명 필요).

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
# 4. 브라우저 감지 모델(web/vendor/에 받음, 이후 인터넷 불필요)
sh tools/fetch_mediapipe.sh
```

## 실행

```bash
cd ai/analysis-engine
.venv/bin/uvicorn server:app --port 8000
```

- 화면: http://localhost:8000 (리허설 이력 → 발표 건 → 리허설 하기 → 리포트)
- API 문서(Swagger): http://localhost:8000/docs
- 분석 흐름: `POST /api/analyze` → `GET /api/jobs/{id}`가 `done` → `GET /api/reports/{id}`
- 카메라·마이크는 localhost 또는 HTTPS에서만 된다. 같은 와이파이의 다른 컴퓨터에서 쓰려면 8000번 서버를 끄고 `.venv/bin/python tools/serve_lan.py`(자체 인증서 HTTPS + 접속 암호)
- 실행하면 `data/`(영상·리포트·발표 건)가 생긴다. 개인정보가 있어 Git에서 뺐다(`.gitignore`)

## 환경 변수 (모두 선택, 없으면 기본값)

| 변수 | 기본 | 뜻 |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | `ollama` = 로컬 Ollama / `bedrock` = AWS Bedrock Claude(미시험) |
| `OLLAMA_URL` | `http://localhost:11434` | Ollama 주소 |
| `LLM_MODEL` | `qwen3:8b` | Ollama 모델 |
| `LLM_CTX` | `8192` (bedrock이면 `200000`) | LLM 입력 한도(토큰). 넘으면 나눠 묻고 리포트에 경고 |
| `LLM_VOTES` | `3` | 판정형 질문(메시지 전달·구성 체크)을 몇 번 물어 다수결할지 |
| `BEDROCK_MODEL` | `anthropic.claude-opus-5-5` | bedrock일 때 모델 ID(실제 ID는 AWS 계정에서 확인 필요) |
| `AWS_REGION` | `us-east-1` | bedrock일 때 지역 |
| `BEDROCK_EFFORT` | `medium` | bedrock일 때 추론 강도 |
| `STT_MODEL` | `large-v3-turbo` | 받아 적기 모델 |
| `STT_DEVICE` | `auto` | `auto`(GPU 있으면 cuda) / `cuda` / `cpu` |
| `STT_COMPUTE` | cuda면 `float16`, cpu면 `int8` | 받아 적기 계산 정밀도 |
| `STT_TERMS` | 꺼짐 | `1`이면 발표 건 용어를 받아 적기 힌트로 넣음(효과가 없어 기본은 끔) |
| `RETENTION_DAYS` | `30` | 영상 보관 일수. 지나면 영상만 지우고 점수·전사문은 남김. `0`이면 안 지움 |
| `LAN_PASSWORD`, `LAN_HOSTS` | 없음 | `tools/serve_lan.py`가 자동으로 넣음(직접 쓸 일 없음) |

## 폴더

| 위치 | 내용 |
|---|---|
| `server.py`, `api_docs.py` | FastAPI 서버(API·작업 줄), Swagger 설명 |
| `analysis/` | 분석 엔진: `pipeline.py`(전체 순서), `audio.py`(받아 적기·말 지표), `motion.py`(몸 지표), `scoring.py`(점수·구간 지적), `llm.py`(LLM 판정·코칭) 등 |
| `rubric.json` | 기준표(지표별 만점 기준·비중, 버전 0.6) |
| `web/` | 시험 화면(HTML·JS). 브라우저 감지는 `web/js/vision.worker.js`·`detect.js` |
| `tools/` | 다시 분석·비교·시험 도구, `fetch_mediapipe.sh`, `serve_lan.py` |
| `samples/` | 예시 데이터(합성 음성 대본, 옛 형식 리포트) |
| `docs/` | 팀과의 데이터 약속과 모델 화면이 읽는 자료(아래) |

### docs/
| 파일 | 내용 |
|---|---|
| `report_json_형식_1.0.md` | report.json 칸 설명(지금 형식 1.1) |
| `openapi.json` | API 정의(Postman으로 불러오기 가능, Swagger와 같음) |
| `모델비교.md`, `상용모델_조사.md`, `stt_compare.json` | 받아 적기 모델 비교. "모델 비교" 화면(`web/models.html`)이 `/docs-files/`로 읽는다 |

`docs/`가 없어도 서버는 뜬다(모델 비교 화면의 문서 링크·표만 비게 됨).
