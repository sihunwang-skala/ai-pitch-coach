# AI Pitch Coach

**English** | [한국어](README.ko.md)

**Practice your presentation, get AI feedback, and answer AI-generated questions by voice.**

A team project carried out with industry practitioners from **SK AX** and **SKT**. The service UI, demo video and slides are in Korean.

**→ [My part: voice Q&A agents and evaluation](#my-contribution)** · [Agent structure write-up](ai/qa-lab/docs/FOLLOWUP_AGENT_PAPER.md) · [Code](ai/qa-lab)

## Demo

https://github.com/user-attachments/assets/ebd98ae2-e7e9-4448-8c84-c452b31102e3

## What it does

1. **Prepare** - upload slides and a script, and pick the key messages.
2. **Rehearse** - record or upload a video; get scores with evidence you can jump to.
3. **Retry** - replay a weak sentence, say it again and compare.
4. **Q&A** - answer an AI evaluator's questions and follow-ups by voice.

## Presentation

<img src="docs/slides/presentation.gif" alt="Presentation slides, auto-playing" width="100%">

<details>
<summary><b>View all 17 main slides</b></summary>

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
<summary><b>Appendix (15 slides)</b></summary>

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

[Download the PDF](docs/slides/presentation.pdf)

## Team and my role

Five-person team. My part is in bold.

| Area |
|---|
| PM, infrastructure ([@xixvivji](https://github.com/xixvivji)) |
| Backend, data integration ([@zmdals](https://github.com/zmdals)) |
| Frontend, backend ([@boboinhaco](https://github.com/boboinhaco)) |
| Presentation analysis and scoring ([@5solemi5](https://github.com/5solemi5)) |
| **Voice Q&A and evaluation (me, [@sihunwang-skala](https://github.com/sihunwang-skala))** |

The commit history of all members is kept in this repository. See [pull request history](docs/PR_HISTORY.md).

### My contribution

I built the voice Q&A and answer evaluation service in [`ai/qa-lab`](ai/qa-lab).

| What | Details | Read more |
|---|---|---|
| Agent structure | Six evaluator agents run in parallel, a supervisor assigns question owners, code controls the flow | [Paper-style write-up](ai/qa-lab/docs/FOLLOWUP_AGENT_PAPER.md) |
| Follow-up questions | Drafted from the gap in the answer while the speaker is still talking | [Method](ai/qa-lab/docs/FOLLOWUP_AGENT_PAPER.md#4-방법) |
| Real-time voice | Interruptions, silence handling; answer end to first sound: median 1.00 s, p95 1.80 s (36 turns, synthetic voice) | [Voice agent report](ai/qa-lab/docs/QA_VOICE_AGENT_REPORT.md) |
| Grading and report | Per-answer feedback, replaying missed questions, correcting transcription errors | [Experiment report](ai/qa-lab/docs/QA_EXPERIMENT_REPORT.md) |
| Design history | 2026-11-18 to 12-03: options compared, choices and trade-offs | [Development history](ai/qa-lab/docs/QA_DEVELOPMENT_HISTORY.md) |

See [my commits to `ai/qa-lab`](https://github.com/sihunwang-skala/ai-pitch-coach/commits/develop/ai/qa-lab?author=sihunwang-skala) and [my 45 merged pull requests](docs/PR_HISTORY.md#by-me-45). The documents are in Korean. A teammate later added hardening to this module (persistence, usage limits, security and correction fixes).

## Architecture

- **Frontend:** React and TypeScript; MediaPipe builds a motion timeline in the browser.
- **API:** Spring Boot manages accounts, proposals, materials, attempts and analysis status. PostgreSQL with Flyway migrations; files in S3.
- **Analysis engine:** FastAPI, using FFmpeg and Whisper for video and speech, with CPU fallback when the GPU worker is unavailable.
- **Q&A service:** a separate WebSocket service for voice questions and answers, with access tickets issued after an ownership check.
- **Delivery:** GitHub Actions publishes images to GHCR; deployment to EKS. (Actions are disabled in this copy.)

## Run locally

Screens only, with mock data (Node.js 26, pnpm 11.18.0):

```bash
cd frontend
pnpm install --frozen-lockfile
VITE_USE_MOCK=true pnpm dev
```

With the backend (JDK 21, Docker):

```bash
docker compose up -d postgres
cd backend
./gradlew bootRun
```

For the analysis engine and Q&A service, see [ai/analysis-engine](ai/analysis-engine/README.md) and [ai/qa-lab](ai/qa-lab/README.md).

## Project documents (Korean)

| Document | File |
|---|---|
| WBS | [0-wbs.xlsx](docs/deliverables/0-wbs.xlsx) |
| Project definition and requirements | [1-requirements.docx](docs/deliverables/1-requirements.docx) |
| Architecture | [2-architecture.docx](docs/deliverables/2-architecture.docx) |
| Design (UI, API, DB, traceability) | [3-design-ui-api-db.docx](docs/deliverables/3-design-ui-api-db.docx) |
| Test and defect report | [4-test-report.docx](docs/deliverables/4-test-report.docx) |
