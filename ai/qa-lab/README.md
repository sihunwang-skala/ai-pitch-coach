# qa-lab — 발표 Q&A (모의 면접) 에이전트

독립 실험 모듈입니다. `ai/analysis-engine`·backend·frontend는 고치지 않습니다. 브랜치: `experiment/qa-lab`.
마지막 갱신: 2026-12-01 13시대. `#152`·`#161`이 `develop`에 머지됐고, **`qa-service`는 팀 서버에 배포됐습니다**(g3-1-manifests#21, 배포 작업 성공). **백엔드·화면과는 아직 연결 확인 전**입니다.

## 1. 결정한 것

### 진행 방식과 시간
- **버튼 방식:** 답변이 끝나면 사용자가 [답변 끝]을 누릅니다.
- **목표:** 정상 답변은 버튼 뒤 **1.5초 안에 다음 질문**(구조상으로도).
  - 쉬지 않고 말해도 7초마다 잘라 받아씁니다.
  - 버튼을 누른 뒤에는 AI가 질문을 새로 만들지 않고 준비된 것을 씁니다.
- **문답 길이:** 사용자가 10 / 20 / 30분 중에서 고릅니다. 30분 기준 질문 **60개 이상**을 준비합니다.

### 무엇을 묻나
- **제안서와 발표가 채점 대상**이고 **RFP는 평가위원의 채점 기준**입니다. 질문은 업체가 한 말에서 시작합니다. RFP 문장 자체의 근거를 업체에 묻지 않습니다.
- 문제가 있어 보이는 부분만 묻지 않습니다.

| 순위 | 내용 |
|---|---|
| 1 | 틀린 점: RFP·제안서·발표의 불일치, RFP 요건 위반 |
| 2 | 심사위원이 중요하게 보는 것: 배점이 큰데 짧게 넘어간 항목, 일정·인력·예산의 실현 가능성, 위험 대응, 차별성, 제안서에 없던 새 약속 |
| 3 | 수치와 예시의 근거 |
| 4 | 아직 묻지 않은 영역 |

- 종류는 AI가 고르고 **순위와 순서는 코드가 정합니다.** RFP 발표 배점과 '꼭 전달할 메시지'의 핵심 수치를 반영합니다.
- 직접 추가한 질문 → 이전 연습에서 틀린 질문 → 순위 질문 → 일반 질문 순입니다.
- 질문마다 순위, 종류, RFP 평가 항목·배점, 제안서/발표 인용을 저장합니다.
- 발표자가 스스로 정정한 말은 문제 삼지 않습니다. **틀린 점은 두 번째 확인을 통과한 뒤에만** 그렇게 묻고, 확실하지 않으면 확인 질문으로 낮춥니다.
- '틀린 점'이 첫 질문일 필요는 없습니다(2~3번째부터 가능). 그래서 발표 대조의 재확인은 발표가 끝난 뒤에 합니다.
- 자료가 없으면 발표 내용으로 질문합니다(RFP 대조만 끔). 순위 질문은 제안서(또는 발표자료)가 있을 때 만듭니다.

### 꼬리질문과 끼어들기
- 꼬리질문은 답변에서 **빠진 근거나 모호한 대목**을 묻고, 빈틈과 답변 인용을 저장합니다. 연속 최대 3번.
- '모르겠다' → 다른 영역 / 틀린 숫자 → 확인 질문 / '다시 말해 달라' → 같은 질문.
- 질문 앞 연결말은 상황별 후보에서 **무작위**로 고르고 같은 말을 바로 이어 쓰지 않습니다(`core/bridges.py`: 끼어들기·첫 꼬리질문·이어지는 꼬리질문·답변 뒤 확인). 답변을 칭찬하는 말은 쓰지 않고, 답변이 끝난 뒤에는 '말씀 중에'를 쓰지 않습니다. 다음 연결말은 **미리 정해 두어** 음성을 미리 만들 수 있게 합니다.
- 늦게 확인된 위반을 사용자 말을 인용해 묻는 질문은 음성 생성 시간을 허용합니다.
- 끼어들기: 숫자 불일치, RFP 요건 위반, 앞 답변과 모순, 반복, 딴 얘기, 75초 초과.

### 발표 전사
- 발표 중에 질문을 만들어야 하므로 **실시간 전사가 필요합니다.** 지금 엔진의 **15~30초 조각이면 충분**합니다.
- 녹화가 끝나면 전체 분석을 기다리지 않고 **최종 전사**를 받습니다.
- 흐름: 화면(음성 전송) → 백엔드 → 엔진(받아쓰기) → 백엔드 → Q&A.

### 분석 엔진의 `qa_materials`
- **있으면 쓰고, 없어도 기다리지 않습니다.** 질문 후보일 뿐이며 RFP·제안서 원문에서 다시 확인합니다.
- 두 번 받습니다: **발표 전**(문서끼리 비교) → **리포트 때**(발화 정보·발화 재료).
- **`id`가 아니라 `key`로 합칩니다.** 리포트에서는 `id`와 `rank`가 다시 매겨집니다. 이미 물은 질문은 다시 묻지 않고 발화 정보만 덧붙입니다.
- 우리 자체 대조(제안서↔RFP, 발표↔제안서·RFP)는 계속 유지합니다.
- 서비스에서는 **백엔드가 엔진에서 받아 Q&A로 보냅니다.** 엔진 직접 호출은 개발 시험 때만 씁니다.

### 모델
- 질문 생성 모델과 **보조·검수 모델을 사용자가 고릅니다.** 기본값은 `same`(선택한 모델과 같음).
- 순위 질문은 **OpenAI 모델을 골랐을 때만** 만듭니다. 로컬 모델은 규칙으로 만든 우선 질문을 씁니다.
- 질문 생성 요청이 **22초 동안 답이 없으면 같은 요청을 한 번 더** 보내고 먼저 온 답을 씁니다.

### 데이터·보안·작업 원칙
- API 키는 채팅에 붙이지 않고 git 제외 `.env`에만 둡니다.
- 실제(샘플) RFP·제안서·전사와 **시험 사례·정답은 `data/`에만** 두고 올리지 않습니다. 일부 시험 코드는 이 자료가 있어야 돕니다.
- 정답지는 채점에만 쓰고 생성 과정에 넣지 않습니다. 특정 시험에 맞춘 정답 하드코딩을 하지 않습니다.
- 실제 실행한 결과만 기록하고, 미구현·미검증을 구분합니다. 글 시험은 실제 음성 속도의 증거가 아닙니다.
- 발표 태도 평가 기능은 고치지 않습니다. Q&A 평가는 말버릇보다 정확성·근거·논리·완성도를 우선합니다.
- push·PR·merge는 담당자 확인 후에 합니다.

- **외부 전송:** 순위 질문을 만들 때 RFP·제안서·전사·질문 재료가 OpenAI로 전송됩니다. 사용 허용을 받았다고 담당자가 확인했습니다(2026-12-01).

### 서비스 연동 (2026-12-01 결정)
- 흐름: 화면(음성 전송) → 백엔드 → 엔진(받아쓰기) → 백엔드 → Q&A. 이번 범위는 **Q&A로 보내기까지**입니다.
- 담당: Q&A(API·발표별 분리·재전송·인증·배포 준비) / 백엔드(중계) / 화면(음성 조각 전송) / 엔진(전사·문서 재료 API).
- `talk_id` = 엔진 `liveId`. 인증은 `X-QA-Token`. 조각·종료는 **백엔드가 이미 보내는 모양**을 그대로 받습니다.
- 팀 서버에는 데모가 아닌 **서비스 전용 앱**(`qa_lab/service`)만 올립니다. 데모의 키 저장·파일 삭제 같은 기능은 없습니다.
- 녹음 조각이 빠졌으면(`failed_chunks`·`skipped_chunks`) '발표에서 빠뜨렸다'는 질문을 만들지 않습니다.

### 음성 문답 서버 (`qa_lab/service/voice.py`, 2026-12-01)
- 화면의 `types/qa.ts` 이벤트만 보냅니다. 형식: [docs/QA_VOICE_PROTOCOL.md](docs/QA_VOICE_PROTOCOL.md)
- 브라우저는 서버 토큰 대신 **일회용 접속권**을 씁니다.
- 받아쓰기·음성은 바꿔 끼울 수 있습니다: 기본 OpenAI, 팀 GPU 받아쓰기(`QA_STT=gpu`, 미시험). 로컬 모델 없음.
- 받아쓰기에 자료의 주요 용어를 힌트로 주고, 띄어 써진 자료 용어(`○○ 풀` → `○○풀`)는 붙여서 비교합니다.
- 외부 경로 후보 `/qa/ws/voice` (배포 담당 제안).

## 2. 아직 남은 것
| 할 일 | 담당 | 상태 |
|---|---|---|
| 백엔드 Pod에 `QA_BASE_URL`·`QA_TOKEN` 적용 | 배포 | 설정은 매니페스트에 있음. 배포 작업은 백엔드 이미지만 바꿔, **적용 여부 미확인** |
| 외부 접속 경로 `/qa/ws/voice` (이 경로만) | 배포(작성 담당 확인) | 허용 화면 주소는 적용됨(#22). 팀 Ingress에 Q&A 경로는 아직 없음. 개통 뒤 실제 브라우저 확인 |
| 중계 `#157`: 종료 전송 실패 시 재시도, 문서 재료 재전송 | 백엔드 | `#157`에 댓글로 요청 |
| 화면용 접속권 API | 백엔드 | 없음. 제안: `POST /api/proposals/{proposalId}/live/{liveId}/qa-ticket` |
| `#157` 머지 순서: 엔진 `#154` 머지·배포 → `#157` | 엔진·백엔드 | 백엔드 리뷰에서 확인 |
| 화면의 실제 음성 연결 (`qaTransport.ts`) | 화면 | 필요 |
| 엔진 `#150`(문서 재료)·`#154`(전사 꺼내기) 머지 | 엔진 | 확인 시점에 열려 있음 |
| 연결 후 확인: 서버의 OpenAI 호출, 팀 서버 응답 속도, 실제 마이크 | Q&A | 미확인 |
| 질의응답 리포트 형식 | Q&A·화면 | 미정 (`/api/talk/{id}/answers`만 있음) |
| 서버 재시작 때 발표 다시 등록 (발표 정보가 메모리에만 있음) | Q&A·백엔드 | 백엔드가 `409 unknown_talk`에서 다시 보내는 방식 |
| 겹치는 질문에서 `qa_materials`와 우리 것 중 어느 쪽 우선 | Q&A | **보류.** 지금은 대체로 먼저 만들어진 질문을 유지 |
| 답변 분석, 전문가 평가 이력, AI-전문가 일치도 | Q&A | **미구현** |
| 처음 보는 자료의 정확도, 질문 유창도 평가, 15~20분 발표 | Q&A | **미측정** |

- 팀 서버의 OpenAI 키는 분석 엔진과 같은 `analysis-openai` Secret을 씁니다. 키 값은 저장소에 두지 않습니다.
- GPU 받아쓰기를 쓰려면 `whisper-gpu`의 NetworkPolicy에 `qa-service` 허용이 필요합니다.

## 3. 연동 API
팀 서버용은 [docs/QA_SERVICE_API.md](docs/QA_SERVICE_API.md)를 보세요.
아래는 **로컬 데모 서버** 전용입니다(인증 없음): `POST /api/passage`, `POST /api/qa_materials/fetch`(개발용, `ENGINE_URL`·`ENGINE_TOKEN`).
데모 서버도 `talk_id`가 있는 요청은 서비스와 같은 규칙으로 처리하고, 음성 문답은 `/ws/voice?...&talk_id=`로 그 발표를 씁니다.

## 4. 측정 결과 (2026-12-01, 샘플 2종, 대부분 1~2회)
| 항목 | 결과 |
|---|---|
| 순위 질문 수 | 60~64개 (뜻이 비슷한 질문이 일부 있음) |
| 끼어들기 6종 (글 시험) | 보조 모델 두 종류 모두 24/24, 정상 답변 오탐 0~1/16 |
| 긴 답변 맞춤 꼬리질문 (글 시험) | 6/6 |
| 문서 재료: 업로드 후 확인 완료 (엔진 실제 연결) | 약 5~29초 (지연 요청이 있으면 길어짐) |
| 말하는 속도 연결 시험 1회: 틀린 점 확인 / 전체 준비 | 발표 종료 후 약 31초 / 94초 (이전 시험은 13~26초 / 70~92초) |
| `key` 합치기 | 문서 재료 5/5가 리포트에서 같은 `key`. 같은 `key`를 두 번 묻지 않음 |
| 답변 후 다음 질문 음성 | 계산상 약 1.33초. **현재 구조는 실제 음성으로 미측정** |

| 서비스 서버, 두 발표 동시 (백엔드 형식, 말하는 속도, 1회) | 섞인 인용 0, 확인 항목 8/8·7/7, 전체 준비 81초·84초, 응답 최대 0.26초, 질문 62·63개 |

| **음성 문답, 실제 OpenAI 받아쓰기·음성** (합성 목소리, 말하는 속도): [답변 끝] → 다음 질문 첫 소리 | 샘플 A 7/7·샘플 B 10/10이 1.5초 안, 중앙값 0.63·0.73초, 최대 1.16·1.11초 |
| 같은 시험의 받아쓰기 일치도(글자) | 중앙값 0.987·0.981, 최소 0.944·0.941 |
| 화면의 실제 상태 규칙에 서버 이벤트 155개 입력 | 문제 0건 |

- 음성 시험은 **내 컴퓨터의 서버**에서 쟀고 브라우저·실제 마이크·사람 목소리·팀 서버의 네트워크는 빠져 있습니다. 답변은 질문과 맞추지 않아 꼬리질문 정확도는 이 시험으로 판단하지 않습니다.
- 발표 전사는 글로 넣었고 받아쓰기 시간은 조각당 1초로 가정했습니다. 15~20분 발표는 시험하지 않았습니다.

---

## 5. 설치와 실행 (이전 비교 실험 포함)

## Setup
```bash
cd ai/qa-lab
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python openai httpx pydantic fastapi "uvicorn[standard]" websockets numpy pytest faster-whisper silero-vad torch soundfile livekit livekit-api pyobjc-framework-AVFoundation
ollama serve &                      # local LLMs: qwen2.5:7b, llama3.2:3b, qwen3:8b ... (ollama pull <name>)
brew install livekit                # Case A server (livekit-server --dev is started automatically)
python -m qa_lab.benchmark.dataset  # renders the Korean replay dataset into data/audio (macOS `say`, Yuna)
```
Env vars: `OPENAI_API_KEY` (Cases C / OpenAI adapters; never committed), `OLLAMA_URL` (default http://localhost:11434).

## Use
```bash
python -m qa_lab cases list                       # status of every case, derived from evidence on disk + probes
python -m qa_lab demo --case B                    # web demo at http://localhost:8765 (case selector + live mic)
python -m qa_lab serve                            # same server, choose case in the UI
python -m qa_lab benchmark --case B --strategy two_track --interjection hybrid
python -m qa_lab benchmark --all                  # BLOCKED / NOT_IMPLEMENTED cases are reported, not faked
python -m qa_lab.benchmark.run_livekit            # Case A over a real LiveKit room
python -m qa_lab simulate                         # Demo A: Presenter LLM <-> Evaluator (text)
python -m qa_lab compare --latest                 # markdown tables from results/*.json
./scripts_run_matrix.sh                           # reproduces the Case B matrix
.venv/bin/python -m pytest -q tests               # unit + integration tests
```
See `docs/RESULTS.md` (measured data & recommendation), `docs/INTEGRATION_API.md`, `docs/SECURITY.md`, `docs/STATUS.md`.
