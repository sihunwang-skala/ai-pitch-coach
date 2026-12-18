# AI Pitch Coach (원큐)

[English](README.md) | **한국어**

**발표를 연습하고, AI 피드백을 받고, AI의 질문에 음성으로 답하는 서비스입니다.**

**SK AX**, **SKT** 현업자와 함께 진행한 팀 프로젝트입니다.

**→ [내 담당: 음성 질의응답 에이전트·평가](#내가-한-일)** · [에이전트 구조 정리](ai/qa-lab/docs/FOLLOWUP_AGENT_PAPER.md) · [코드](ai/qa-lab)

## 시연 영상

https://github.com/user-attachments/assets/ebd98ae2-e7e9-4448-8c84-c452b31102e3

## 발표 자료

<img src="docs/slides/presentation.gif" alt="발표 자료 (자동 넘김)" width="100%">

<details>
<summary><b>본문 17장 펼쳐 보기</b></summary>

<img src="docs/slides/slide-01.png" alt="Slide 1" width="100%">

<img src="docs/slides/slide-02.png" alt="Slide 2" width="100%">

<img src="docs/slides/slide-03.png" alt="Slide 3" width="100%">

<img src="docs/slides/slide-04.png" alt="Slide 4" width="100%">

<img src="docs/slides/slide-05.png" alt="Slide 5" width="100%">

<img src="docs/slides/slide-06.png" alt="Slide 6" width="100%">

<img src="docs/slides/slide-07.png" alt="Slide 7" width="100%">

<img src="docs/slides/slide-08.png" alt="Slide 8" width="100%">

<img src="docs/slides/slide-09.png" alt="Slide 9" width="100%">

<img src="docs/slides/slide-10.png" alt="Slide 10" width="100%">

<img src="docs/slides/slide-11.png" alt="Slide 11" width="100%">

<img src="docs/slides/slide-12.png" alt="Slide 12" width="100%">

<img src="docs/slides/slide-13.png" alt="Slide 13" width="100%">

<img src="docs/slides/slide-14.png" alt="Slide 14" width="100%">

<img src="docs/slides/slide-15.png" alt="Slide 15" width="100%">

<img src="docs/slides/slide-16.png" alt="Slide 16" width="100%">

<img src="docs/slides/slide-17.png" alt="Slide 17" width="100%">

</details>

<details>
<summary><b>부록 (15장)</b></summary>

<img src="docs/slides/slide-18.png" alt="Slide 18" width="100%">

<img src="docs/slides/slide-19.png" alt="Slide 19" width="100%">

<img src="docs/slides/slide-20.png" alt="Slide 20" width="100%">

<img src="docs/slides/slide-21.png" alt="Slide 21" width="100%">

<img src="docs/slides/slide-22.png" alt="Slide 22" width="100%">

<img src="docs/slides/slide-23.png" alt="Slide 23" width="100%">

<img src="docs/slides/slide-24.png" alt="Slide 24" width="100%">

<img src="docs/slides/slide-25.png" alt="Slide 25" width="100%">

<img src="docs/slides/slide-26.png" alt="Slide 26" width="100%">

<img src="docs/slides/slide-27.png" alt="Slide 27" width="100%">

<img src="docs/slides/slide-28.png" alt="Slide 28" width="100%">

<img src="docs/slides/slide-29.png" alt="Slide 29" width="100%">

<img src="docs/slides/slide-30.png" alt="Slide 30" width="100%">

<img src="docs/slides/slide-31.png" alt="Slide 31" width="100%">

<img src="docs/slides/slide-32.png" alt="Slide 32" width="100%">

</details>

[PDF 내려받기](docs/slides/presentation.pdf)

## 팀 구성과 내 역할

5인 팀이며 제 담당은 굵게 표시했습니다.

| 담당 영역 |
|---|
| PM·인프라 ([@xixvivji](https://github.com/xixvivji)) |
| 백엔드·데이터 연동 ([@zmdals](https://github.com/zmdals)) |
| 프론트엔드·백엔드 ([@boboinhaco](https://github.com/boboinhaco)) |
| 발표 분석·채점 ([@5solemi5](https://github.com/5solemi5)) |
| **음성 질의응답·평가 (본인, [@sihunwang-skala](https://github.com/sihunwang-skala))** |

팀원 전체의 커밋 기록이 이 저장소에 남아 있습니다. [PR 기록](docs/PR_HISTORY.md)도 함께 정리했습니다.

### 내가 한 일

[`ai/qa-lab`](ai/qa-lab)의 음성 질의응답·답변 평가 서비스를 만들었습니다.

| 항목 | 내용 | 자세히 |
|---|---|---|
| 에이전트 구조 | 전문 평가위원 6명이 병렬로 질문을 만들고, 진행자가 담당을 정하며, 흐름은 코드가 제어 | [논문 형식 정리](ai/qa-lab/docs/FOLLOWUP_AGENT_PAPER.md) |
| 꼬리질문 | 발표자가 말하는 동안 답변의 빈틈으로 미리 생성 | [방법](ai/qa-lab/docs/FOLLOWUP_AGENT_PAPER.md#4-방법) |
| 실시간 음성 | 끼어들기·침묵 처리. 답변 끝 → 첫 소리 중앙값 1.00초, p95 1.80초 (36회, 합성 음성) | [음성 에이전트 보고서](ai/qa-lab/docs/QA_VOICE_AGENT_REPORT.md) |
| 채점·리포트 | 답변별 피드백, 틀린 질문 다시 출제, 받아쓰기 오류 보정 | [실험 보고서](ai/qa-lab/docs/QA_EXPERIMENT_REPORT.md) |
| 설계 과정 | 2026-11-18 ~ 12-03: 비교한 안, 선택 기준, 포기한 것 | [개발 과정](ai/qa-lab/docs/QA_DEVELOPMENT_HISTORY.md) |

[`ai/qa-lab`의 내 커밋](https://github.com/sihunwang-skala/ai-pitch-coach/commits/develop/ai/qa-lab?author=sihunwang-skala)과 [병합된 내 PR 45개](docs/PR_HISTORY.md#by-me-45)에서 확인할 수 있습니다. 이 모듈에는 이후 팀원이 저장·사용 한도·보안·보정 관련 보강을 더했습니다.

## 프로젝트 문서

| 문서 | 파일 |
|---|---|
| WBS | [0-wbs.xlsx](docs/deliverables/0-wbs.xlsx) |
| 프로젝트 정의·요구사항 | [1-requirements.docx](docs/deliverables/1-requirements.docx) |
| 아키텍처 정의서 | [2-architecture.docx](docs/deliverables/2-architecture.docx) |
| 설계서 (UI·API·DB·요구사항 추적표) | [3-design-ui-api-db.docx](docs/deliverables/3-design-ui-api-db.docx) |
| 테스트·결함조치 결과서 | [4-test-report.docx](docs/deliverables/4-test-report.docx) |

광주 3반 캪틴큐(G3-1)의 AI 발표 리허설·코칭 서비스입니다. 발표 자료와 대본으로 핵심 메시지를 준비하고, 촬영하거나 업로드한 영상에서 전달을 분석합니다. 리포트에서 지적된 발언의 원음과 문서 근거를 확인한 뒤 한 문장 재연습과 음성 질의응답으로 보완할 수 있습니다.

## 주요 기능과 구현 위치

| 요구사항 | 할 수 있는 일 | 코드 |
| --- | --- | --- |
| FR-01 리허설 분석 | 촬영·업로드한 영상을 분석하고 리포트의 근거 시각으로 이동합니다. | [`pipeline.py`](ai/analysis-engine/analysis/pipeline.py), [`ReportPage.tsx`](frontend/src/pages/Report/ReportPage.tsx) |
| FR-02 핵심 메시지 | 제안별 핵심 메시지와 전달 행동을 고르고, 실제 발언에서 전달 근거를 확인합니다. | [`CoachingPlanController.java`](backend/src/main/java/com/captainq/coach/coachingplan/CoachingPlanController.java), [`messages.py`](ai/analysis-engine/analysis/messages.py) |
| FR-03 음성 Q&A | 평가위원의 질문과 꼬리질문에 음성으로 답합니다. 발표 분석의 미흡 구간도 질문에 반영됩니다. | [`LiveQaRelay.java`](backend/src/main/java/com/captainq/coach/live/LiveQaRelay.java), [`voice.py`](ai/qa-lab/qa_lab/service/voice.py) |
| FR-04 채점 기준 | 항목별 점수, 근거, 판단 보류 사유를 확인합니다. | [`rubric.json`](ai/analysis-engine/rubric.json), [`test_total_100.py`](ai/analysis-engine/tools/test_total_100.py) |
| FR-05 회차 비교·재연습 | 같은 비교 조건에 있는 회차를 보고, 다시 말한 문장을 원래 발화와 비교합니다. | [`PracticeController.java`](backend/src/main/java/com/captainq/coach/practice/PracticeController.java), [`PracticeDialog.tsx`](frontend/src/pages/Report/components/PracticeDialog.tsx) |
| FR-06 수치·용어 대조 | 발언의 수치·용어를 자료의 대상·단위·조건과 대조합니다. | [`test_number_context.py`](ai/analysis-engine/tools/test_number_context.py) |
| FR-07 발표 유형 | 설득형과 청중 참여형에 필요한 자료와 피드백을 구분합니다. | [`documentRows.ts`](frontend/src/pages/Documents/documentRows.ts) |
| NFR-01 인증·자료 접근 | 운영에서 Google 가입을 지원하고 제안·파일의 소유권을 확인합니다. | [`AuthService.java`](backend/src/main/java/com/captainq/coach/auth/AuthService.java), [`ProposalOwnershipIntegrationTest.java`](backend/src/test/java/com/captainq/coach/proposal/ProposalOwnershipIntegrationTest.java) |

## 서비스 구성

- React·TypeScript 화면은 MediaPipe로 브라우저에서 모션 타임라인을 만듭니다.
- Spring Boot API는 계정·제안·자료·회차와 분석 상태를 관리합니다. PostgreSQL의 스키마 변경은 Flyway로 관리하며, 운영 파일은 S3에 저장합니다.
- FastAPI 분석 엔진은 FFmpeg와 Whisper로 영상·음성을 처리합니다. 영상 전사에서 GPU 워커를 사용할 수 없으면 CPU로 전환합니다.
- 별도 Q&A 서비스는 WebSocket으로 음성 질문과 답변을 처리합니다. Spring에서 소유권을 확인하고 접속권을 받습니다.
- GitHub Actions가 이미지를 GHCR에 발행합니다. 배포 저장소 `g3-1-manifests`의 워크플로에서 ECR 복사와 EKS 롤아웃을 확인합니다.

## 로컬 실행

**프론트 화면만 확인**하려면 Node.js 26과 pnpm 11.18.0을 사용합니다.

```bash
cd frontend
pnpm install --frozen-lockfile
VITE_USE_MOCK=true pnpm dev
```

**백엔드 연동**은 앱 루트에서 시작합니다. PostgreSQL 18은 호스트 5433 포트에서 열리고 Spring Boot는 8080 포트를 사용합니다. 기동은 `http://localhost:8080/api/health`에서 확인합니다. 프론트를 모의 데이터 없이 실행하려면 `frontend/`에서 `pnpm dev`를 실행합니다.

```bash
docker compose up -d postgres
cd backend
./gradlew bootRun
```

백엔드는 JDK 21이 필요합니다. [`application.yaml`](backend/src/main/resources/application.yaml)에서 연동 주소와 로컬 기본값을 확인할 수 있습니다.

| 영역 | 실행과 시험 |
| --- | --- |
| 프론트 | `frontend/`에서 `pnpm test`와 `pnpm build` |
| 백엔드 | `backend/`에서 `./gradlew test`. PostgreSQL 통합 시험에는 Docker가 필요합니다. |
| [분석 엔진](ai/analysis-engine/README.md) | `ai/analysis-engine/`에서 Python 3.12, FFmpeg, `requirements.txt`를 준비합니다. `ENGINE_LOCAL_NO_AUTH=1 python -m uvicorn server:app --host 127.0.0.1 --port 8000`으로 실행하고 `bash tools/run_tests.sh`로 검사합니다. |
| [음성 Q&A](ai/qa-lab/README.md) | `ai/qa-lab/`에서 `deploy/requirements-test.txt`를 설치하고 `python -m pytest -q tests`를 실행합니다. 로컬 음성 연동은 `QA_PORT=8090 python -m qa_lab.service`로 시작합니다. Spring의 `QA_BASE_URL`을 `http://127.0.0.1:8090`으로 설정하고 양쪽에 같은 `QA_TOKEN`, 프론트에 `VITE_QA_VOICE=true`를 설정합니다. |

실제 Google 로그인과 외부 AI 호출에는 테스트용 자격 증명을 환경변수로 주입합니다. 운영 서비스는 Kubernetes Secret을 참조합니다.

## 정기 작업과 시험 데이터

외부 데이터를 일 단위로 적재하는 배치는 없습니다. 영상 분석은 사용자의 요청으로 시작하고, 백엔드가 [`AnalysisStatusPoller.java`](backend/src/main/java/com/captainq/coach/attempt/AnalysisStatusPoller.java)로 결과를 확인합니다. [`ProposalCleanup.java`](backend/src/main/java/com/captainq/coach/proposal/ProposalCleanup.java)는 삭제가 실패한 자료의 정리를 재시도합니다. 업로드 예약 만료, 사용량·세션 정리도 백엔드의 정기 작업입니다.

시험용 JSON은 [`ai/analysis-engine/samples/`](ai/analysis-engine/samples/)에 있습니다. Q&A 실험의 측정 조건과 표본은 [응답 지연 기록](ai/qa-lab/docs/QA_VOICE_AGENT_REPORT.md)과 [질문 생성·채점 실험](ai/qa-lab/docs/QA_EXPERIMENT_REPORT.md)에 정리돼 있습니다.

## 버전 기준

2026년 12월 4일 기준 앱 `develop`의 동작과 심사용 동결 코드의 차이를 아래에 표시했습니다. 심사용 배포 매니페스트 기준은 `d5599f3e`입니다.

| 항목 | `develop` `67e037f6` | 제출 동결본 `97e55ed9` |
| --- | --- | --- |
| 영상 업로드 상한 | 3 GiB | 1 GiB |
| 종합점수의 측정 항목 조건 | 다섯 항목 중 3개 이상 측정 시 측정된 항목으로 산출 | 다섯 항목이 모두 측정돼야 산출 |
| 음성 Q&A 전사 | 첫 호출이 1초 내 끝나지 않으면 한 번 더 요청해 먼저 성공한 결과를 사용 | 한 번 요청해 결과를 사용 |

제출 ZIP에서는 이 파일을 `app/README.md`에 두면 위 상대 경로가 맞습니다.
