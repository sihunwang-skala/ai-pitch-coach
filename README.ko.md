# AI Pitch Coach (원큐)

[English](README.md) | **한국어**

발표 자료와 대본을 바탕으로 핵심 메시지를 준비하고, 발표 영상을 분석해 전달력을 점검하는 AI 발표 리허설·코칭 서비스입니다. 리포트에서 발언별 점수와 근거를 확인하고, 부족한 부분을 다시 연습할 수 있습니다. 발표 후에는 AI 평가위원의 질문과 꼬리질문에 음성으로 답하며 질의응답까지 연습할 수 있습니다.

SK AX와 SKT의 현업 실무자들과 함께 진행한 광주 3반 캡틴큐(G3-1) 팀 프로젝트입니다.

**→ [내 담당: 음성 질의응답 에이전트와 평가](#내-기여) · [에이전트 구조 기술 문서](ai/qa-lab/docs/FOLLOWUP_AGENT_PAPER.md) · [코드](ai/qa-lab)**

## 시연 영상

https://github.com/user-attachments/assets/ebd98ae2-e7e9-4448-8c84-c452b31102e3

## 발표 자료

<img src="docs/slides/presentation.gif" alt="발표 자료 자동 슬라이드 쇼" width="100%">

<details>
<summary><b>본문 슬라이드 17장 펼쳐 보기</b></summary>

<img src="docs/slides/slide-01.png" alt="본문 슬라이드 1" width="100%">
<img src="docs/slides/slide-02.png" alt="본문 슬라이드 2" width="100%">
<img src="docs/slides/slide-03.png" alt="본문 슬라이드 3" width="100%">
<img src="docs/slides/slide-04.png" alt="본문 슬라이드 4" width="100%">
<img src="docs/slides/slide-05.png" alt="본문 슬라이드 5" width="100%">
<img src="docs/slides/slide-06.png" alt="본문 슬라이드 6" width="100%">
<img src="docs/slides/slide-07.png" alt="본문 슬라이드 7" width="100%">
<img src="docs/slides/slide-08.png" alt="본문 슬라이드 8" width="100%">
<img src="docs/slides/slide-09.png" alt="본문 슬라이드 9" width="100%">
<img src="docs/slides/slide-10.png" alt="본문 슬라이드 10" width="100%">
<img src="docs/slides/slide-11.png" alt="본문 슬라이드 11" width="100%">
<img src="docs/slides/slide-12.png" alt="본문 슬라이드 12" width="100%">
<img src="docs/slides/slide-13.png" alt="본문 슬라이드 13" width="100%">
<img src="docs/slides/slide-14.png" alt="본문 슬라이드 14" width="100%">
<img src="docs/slides/slide-15.png" alt="본문 슬라이드 15" width="100%">
<img src="docs/slides/slide-16.png" alt="본문 슬라이드 16" width="100%">
<img src="docs/slides/slide-17.png" alt="본문 슬라이드 17" width="100%">

</details>

<details>
<summary><b>부록 슬라이드 15장 펼쳐 보기</b></summary>

<img src="docs/slides/slide-18.png" alt="부록 슬라이드 1" width="100%">
<img src="docs/slides/slide-19.png" alt="부록 슬라이드 2" width="100%">
<img src="docs/slides/slide-20.png" alt="부록 슬라이드 3" width="100%">
<img src="docs/slides/slide-21.png" alt="부록 슬라이드 4" width="100%">
<img src="docs/slides/slide-22.png" alt="부록 슬라이드 5" width="100%">
<img src="docs/slides/slide-23.png" alt="부록 슬라이드 6" width="100%">
<img src="docs/slides/slide-24.png" alt="부록 슬라이드 7" width="100%">
<img src="docs/slides/slide-25.png" alt="부록 슬라이드 8" width="100%">
<img src="docs/slides/slide-26.png" alt="부록 슬라이드 9" width="100%">
<img src="docs/slides/slide-27.png" alt="부록 슬라이드 10" width="100%">
<img src="docs/slides/slide-28.png" alt="부록 슬라이드 11" width="100%">
<img src="docs/slides/slide-29.png" alt="부록 슬라이드 12" width="100%">
<img src="docs/slides/slide-30.png" alt="부록 슬라이드 13" width="100%">
<img src="docs/slides/slide-31.png" alt="부록 슬라이드 14" width="100%">
<img src="docs/slides/slide-32.png" alt="부록 슬라이드 15" width="100%">

</details>

[발표 자료 PDF 내려받기](docs/slides/presentation.pdf)

## 팀 구성과 담당 영역

5명으로 구성된 팀입니다. 제가 맡은 영역은 굵게 표시했습니다.

| 담당 영역 | 담당자 |
|---|---|
| PM·인프라 | [@xixvivji](https://github.com/xixvivji) |
| 백엔드·데이터 연동 | [@zmdals](https://github.com/zmdals) |
| 프론트엔드·백엔드 | [@boboinhaco](https://github.com/boboinhaco) |
| 발표 분석·채점 | [@5solemi5](https://github.com/5solemi5) |
| **음성 질의응답·평가** | **[@sihunwang-skala](https://github.com/sihunwang-skala)** |

팀원 전체의 커밋 이력은 이 저장소에서 확인할 수 있습니다. [PR 기록](docs/PR_HISTORY.md)도 함께 정리했습니다.

## 내 기여

[`ai/qa-lab`](ai/qa-lab)에서 음성 질의응답과 답변 평가 서비스를 설계하고 구현했습니다.

- **에이전트 구조:** 전문 평가위원 역할을 맡은 6개 Agent가 병렬로 질문을 생성하고, Supervisor가 질문별 담당 Agent를 배정합니다. 전체 실행 흐름은 코드로 제어합니다.
  - 자세히 보기: [논문 형식 기술 문서](ai/qa-lab/docs/FOLLOWUP_AGENT_PAPER.md)
- **꼬리질문 생성:** 발표자가 답변하는 동안, 답변에서 드러난 누락이나 불명확한 부분을 바탕으로 꼬리질문을 미리 생성합니다.
  - 자세히 보기: [생성 방법](ai/qa-lab/docs/FOLLOWUP_AGENT_PAPER.md#4-방법)
- **실시간 음성 처리:** 발화 중 끼어들기와 침묵을 처리합니다. 답변 종료부터 첫 음성 출력까지의 지연은 36개 턴(합성 음성) 기준 중앙값 1.00초, p95 1.80초로 측정됐습니다.
  - 자세히 보기: [음성 에이전트 보고서](ai/qa-lab/docs/QA_VOICE_AGENT_REPORT.md)
- **채점·리포트:** 답변별 피드백을 제공하고, 미흡했던 질문을 다시 연습할 수 있도록 하며, 음성 인식 결과의 오류를 보정합니다.
  - 자세히 보기: [실험 보고서](ai/qa-lab/docs/QA_EXPERIMENT_REPORT.md)
- **설계 이력:** 2026-11-18부터 2026-12-03까지 검토한 대안과 선택 기준, 설계상 트레이드오프를 정리했습니다.
  - 자세히 보기: [개발 과정](ai/qa-lab/docs/QA_DEVELOPMENT_HISTORY.md)

[`ai/qa-lab`에 남긴 내 커밋](https://github.com/sihunwang-skala/ai-pitch-coach/commits/develop/ai/qa-lab?author=sihunwang-skala)과 [병합된 내 PR 45개](docs/PR_HISTORY.md#by-me-45)에서 작업 이력을 확인할 수 있습니다.

이후 팀원이 해당 모듈에 데이터 영속성, 사용량 제한, 보안, 오류 보정 기능을 추가로 보강했습니다.

## 주요 기능과 구현 위치

- **FR-01 리허설 분석:** 촬영하거나 업로드한 발표 영상을 분석하고, 리포트에서 근거 시각을 선택해 해당 발언으로 이동합니다.
  - 구현: [`pipeline.py`](ai/analysis-engine/analysis/pipeline.py), [`ReportPage.tsx`](frontend/src/pages/Report/ReportPage.tsx)
- **FR-02 핵심 메시지:** 제안별 핵심 메시지와 전달 행동을 설정하고, 실제 발언에서 이를 뒷받침하는 근거를 확인합니다.
  - 구현: [`CoachingPlanController.java`](backend/src/main/java/com/captainq/coach/coachingplan/CoachingPlanController.java), [`messages.py`](ai/analysis-engine/analysis/messages.py)
- **FR-03 음성 Q&A:** 평가위원의 질문과 꼬리질문에 음성으로 답합니다. 발표 분석에서 미흡했던 구간도 질문 생성에 반영됩니다.
  - 구현: [`LiveQaRelay.java`](backend/src/main/java/com/captainq/coach/live/LiveQaRelay.java), [`voice.py`](ai/qa-lab/qa_lab/service/voice.py)
- **FR-04 채점 기준:** 항목별 점수와 판단 근거, 판단을 보류한 사유를 확인합니다.
  - 구현: [`rubric.json`](ai/analysis-engine/rubric.json), [`test_total_100.py`](ai/analysis-engine/tools/test_total_100.py)
- **FR-05 회차 비교·재연습:** 동일한 비교 조건에서 회차별 결과를 비교하고, 다시 연습한 문장을 기존 발화와 비교합니다.
  - 구현: [`PracticeController.java`](backend/src/main/java/com/captainq/coach/practice/PracticeController.java), [`PracticeDialog.tsx`](frontend/src/pages/Report/components/PracticeDialog.tsx)
- **FR-06 수치·용어 대조:** 발언에 포함된 수치와 용어를 자료의 대상·단위·조건과 대조합니다.
  - 구현: [`test_number_context.py`](ai/analysis-engine/tools/test_number_context.py)
- **FR-07 발표 유형:** 설득형과 청중 참여형 발표에 필요한 자료와 피드백을 구분합니다.
  - 구현: [`documentRows.ts`](frontend/src/pages/Documents/documentRows.ts)
- **NFR-01 인증·자료 접근:** 운영 환경에서 Google 로그인을 지원하고, 제안과 파일에 대한 사용자 소유권을 확인합니다.
  - 구현: [`AuthService.java`](backend/src/main/java/com/captainq/coach/auth/AuthService.java), [`ProposalOwnershipIntegrationTest.java`](backend/src/test/java/com/captainq/coach/proposal/ProposalOwnershipIntegrationTest.java)
## 서비스 아키텍처

- **Frontend:** React와 TypeScript로 화면을 구성합니다. MediaPipe를 이용해 브라우저에서 모션 타임라인을 생성합니다.
- **Backend API:** Spring Boot가 계정, 제안, 자료, 연습 회차와 분석 상태를 관리합니다. PostgreSQL 스키마 변경은 Flyway로 관리하고, 운영 파일은 S3에 저장합니다.
- **Analysis Engine:** FastAPI 기반으로 FFmpeg와 Whisper를 사용해 영상과 음성을 처리합니다. GPU 워커를 사용할 수 없으면 영상 전사를 CPU로 처리합니다.
- **Voice Q&A:** 별도 WebSocket 서비스가 실시간 음성 질문과 답변을 처리합니다. Spring Boot에서 소유권을 확인한 뒤 발급한 접속 티켓으로 연결합니다.
- **Delivery:** GitHub Actions가 컨테이너 이미지를 GHCR에 발행합니다. 배포 저장소 `g3-1-manifests`의 워크플로에서 ECR 복사와 EKS 롤아웃을 확인할 수 있습니다.

## 로컬 실행

### 프론트엔드만 실행 (모의 데이터)

Node.js 26과 pnpm 11.18.0을 사용합니다.

```bash
cd frontend
pnpm install --frozen-lockfile
VITE_USE_MOCK=true pnpm dev
```

### 백엔드 연동 실행

앱 루트에서 PostgreSQL을 먼저 실행한 다음 백엔드를 시작합니다. PostgreSQL 18은 호스트의 5433 포트를, Spring Boot는 8080 포트를 사용합니다. 백엔드 상태는 `http://localhost:8080/api/health`에서 확인할 수 있습니다.

```bash
# 앱 루트에서 실행
docker compose up -d postgres

# 백엔드 실행
cd backend
./gradlew bootRun
```

프론트를 모의 데이터 없이 백엔드에 연결해 실행하려면 별도 터미널에서 다음 명령을 실행합니다.

```bash
cd frontend
pnpm dev
```

백엔드는 JDK 21이 필요합니다. [`application.yaml`](backend/src/main/resources/application.yaml)에서 연동 주소와 로컬 기본값을 확인할 수 있습니다.

### 테스트

**프론트엔드**

```bash
cd frontend
pnpm test
pnpm build
```

**백엔드**

```bash
cd backend
./gradlew test
```

PostgreSQL 통합 테스트에는 Docker가 필요합니다.

**분석 엔진**

Python 3.12, FFmpeg와 `requirements.txt`를 준비합니다. 로컬 인증을 비활성화한 상태로 서버를 실행하고 테스트 스크립트를 호출합니다.

```bash
cd ai/analysis-engine
ENGINE_LOCAL_NO_AUTH=1 python -m uvicorn server:app --host 127.0.0.1 --port 8000
bash tools/run_tests.sh
```

**음성 Q&A**

```bash
cd ai/qa-lab
pip install -r deploy/requirements-test.txt
python -m pytest -q tests
```

로컬 음성 서비스를 실행하려면 `QA_PORT=8090 python -m qa_lab.service`를 사용합니다. Spring의 `QA_BASE_URL`은 `http://127.0.0.1:8090`으로 설정하고, Spring과 Q&A 서비스에는 동일한 `QA_TOKEN`을 전달합니다. 프론트엔드에는 `VITE_QA_VOICE=true`를 설정합니다.

실제 Google 로그인과 외부 AI API 호출에는 테스트용 자격 증명을 환경변수로 전달해야 합니다. 운영 환경에서는 Kubernetes Secret을 사용합니다.

## 프로젝트 문서

| 문서 | 파일 |
|---|---|
| WBS | [0-wbs.xlsx](docs/deliverables/0-wbs.xlsx) |
| 프로젝트 정의·요구사항 | [1-requirements.docx](docs/deliverables/1-requirements.docx) |
| 아키텍처 정의서 | [2-architecture.docx](docs/deliverables/2-architecture.docx) |
| 설계서 (UI·API·DB·요구사항 추적표) | [3-design-ui-api-db.docx](docs/deliverables/3-design-ui-api-db.docx) |
| 테스트·결함 조치 결과서 | [4-test-report.docx](docs/deliverables/4-test-report.docx) |

## 정기 작업과 테스트 데이터

외부 데이터를 매일 적재하는 배치는 없습니다. 영상 분석은 사용자의 요청으로 시작하며, 백엔드는 [`AnalysisStatusPoller.java`](backend/src/main/java/com/captainq/coach/attempt/AnalysisStatusPoller.java)를 통해 분석 결과를 확인합니다.

[`ProposalCleanup.java`](backend/src/main/java/com/captainq/coach/proposal/ProposalCleanup.java)는 삭제에 실패한 자료의 정리를 재시도합니다. 업로드 예약 만료와 사용량·세션 정리도 백엔드의 정기 작업으로 처리합니다.

테스트용 JSON은 [`ai/analysis-engine/samples/`](ai/analysis-engine/samples/)에 있습니다. Q&A 실험의 측정 조건과 표본은 [응답 지연 기록](ai/qa-lab/docs/QA_VOICE_AGENT_REPORT.md)과 [질문 생성·채점 실험](ai/qa-lab/docs/QA_EXPERIMENT_REPORT.md)에 정리했습니다.

## 버전 기준

아래 표는 2026년 12월 4일 기준으로 앱 `develop` 브랜치와 심사용 동결본의 동작 차이를 정리한 것입니다. 심사용 배포 매니페스트의 기준 커밋은 `d5599f3e`입니다.

| 항목 | `develop` (`67e037f6`) | 제출 동결본 (`97e55ed9`) |
|---|---|---|
| 영상 업로드 상한 | 3 GiB | 1 GiB |
| 종합 점수 산출 조건 | 5개 항목 중 3개 이상 측정되면 측정된 항목으로 산출 | 5개 항목이 모두 측정되어야 산출 |
| 음성 Q&A 전사 | 첫 요청이 1초 안에 끝나지 않으면 재요청하고, 먼저 성공한 결과를 사용 | 한 번 요청한 결과를 사용 |

제출 ZIP에서 이 파일을 `app/README.md`에 배치하면 문서와 코드 링크의 상대 경로가 그대로 유효합니다.
