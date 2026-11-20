# 프론트엔드 협업 규칙 (v0.12)

> 작성: 최인서 · 2026-11-09
> v0.2 변경: 스타일 방식 **CSS Modules** 확정
> v0.3 변경: 서버 데이터 관리 **TanStack Query(v5)** 확정 → 문서 5-1 신설, `useApi`·`usePolling` 삭제
> v0.4 변경: 패키지 매니저 **pnpm** 확정 → 명령어·lock 파일·체크리스트 수정
> v0.5 변경: **남은 결정 항목 전부 확정** (추천안 채택), 개발 환경 버전 섹션 추가, Corepack 안내 제거
> v0.6 변경: **팀 레포(Skala4FinalG3-1) 기존 설정 기준으로 맞춤** — `.gitignore`는 수정하지 않음, 기본 브랜치 `develop`, 프론트는 `frontend/`, `.vscode` 커밋 규칙 삭제, mock은 TS 파일
> v0.7 변경: **모든 작업은 `develop`에서 새 브랜치 → PR → 머지 후 브랜치 삭제** 규칙 추가 (문서 12)
> v0.8 변경: **Git 규칙을 팀 방식으로 통일** — 머지는 일반 `Merge pull request`(Squash 안 함), 브랜치 `feature/기능명`, 커밋 `종류(fe): 내용`. 팀 공통 규칙은 `docs/backend-convention.md` 우선
> v0.9 변경: **화면 틀 구조 추가** — `layouts/`(제안 밖·제안 안 틀), `pages/Rehearsal/`(5단계 틀), `SplitPane`, 주소 함수는 `src/paths.ts`로 분리, 공통 컴포넌트 `Menu`·`Toast`·`Tabs`·`StepTabs`·`ProfileChip` 추가 (문서 2·6·9)
> v0.10 변경: **용어를 proposal로 통일** — 주소 `/proposals/...`, API `/api/proposals/...`, 파라미터 `proposalId` (백엔드와 합의). `presentationDate`(발표일)와 `Rehearsal`은 그대로
> v0.11 변경: **문서 API 기반 추가** — `client.ts`가 `FormData`를 받으면 `Content-Type`을 넣지 않음, 문서 목록·업로드 API와 훅, 개발용 가짜 데이터 스위치 `VITE_USE_MOCK` (문서 2·5·13)
> v0.12 변경: **피그마 v4 기준으로 틀 변경** — 색 토큰을 짙은 초록·청록으로 교체(`--color-header`, `--color-accent` 추가), 제안 안 헤더는 단계 탭 대신 가운데 메뉴 `TopNav`(홈 · 자료 올리기 · 발표 스크립트 · 발표 리허설 · 질의응답 연습 · 리포트), 주소 추가(`paths.home`·`documents`·`script`·`rehearsal`·`qa`·`qaReport`·`login` 등), 로그인은 미리 넣어 둔 계정 5개(`mocks/user.ts`, `lib/session.ts`, `layouts/RequireAuth`), 로그인 전 틀 `PublicLayout` 추가. 개요(문서 업로드) 화면 주소는 `/proposals/:id` → `/proposals/:id/documents`. 공통 컴포넌트 `PageHero`(배경 그라데이션·유리 Q·큰 제목 줄) 추가, `Layout`은 로고 주소 `homeTo`를 받고 부제는 없앰, 날짜 글자 함수는 `utils/date.ts`
> 대상: 팀원1 임승민(발표 리포트·내 제안 목록) / 팀원2 최인서(개요 업로드·회차 비교·공통 컴포넌트)
> 스택: TypeScript + React + Vite
> 백엔드 규칙은 승민님이 따로 정리해서 공유 예정. 이 문서는 **프론트끼리 맞출 것**만 다룸

---

## 표시 규칙

| 표시 | 뜻 |
| --- | --- |
| 🔁 **백엔드 따름** | 백엔드 문서가 정하는 대로 그대로 따라감. 프론트가 따로 정하지 않음 |
| ✅ **확정** | 정해진 규칙. 바꾸려면 둘이 합의 후 이 문서 수정 |
| 🟥 첫날 | 코드 쓰기 전에 맞춰야 함 (11/10 오전) |
| 🟨 중간점검 전 | 11/11 13시 제출 전까지 |
| 🟩 이후 | 중간점검 이후에 정해도 됨 |

---

# 팀 레포 기준 ✅

> 레포: `Skala4FinalG3-1/Skala4FinalG3-1` · 이 문서보다 **레포에 이미 있는 설정이 우선**. 레포 공통 파일(`.gitignore`, `.github/`, `docker-compose.yml`, `README.md`)은 프론트에서 수정하지 않음 (필요하면 팀에 요청)

| 항목 | 레포 상태 | 프론트 규칙 |
| --- | --- | --- |
| 구조 | 한 레포에 `backend/`, `ai/`, `docs/` | 프론트는 최상위 **`frontend/`** 폴더 (세팅 담당: 인서) |
| 기본 브랜치 | **`develop`** | 작업 브랜치는 `develop`에서 만들고 PR도 `develop`으로 |
| `.vscode/` | 무시됨 | 커밋하지 않음. 각자 VS Code에서 저장 시 정렬 켜기 (문서 1) |
| `.claude/`, `CLAUDE.md` 등 AI 도구 설정 | 무시됨 | 커밋하지 않음. Claude 공동 작성자 끄기는 각자 `~/.claude/settings.json`에 |
| `*.report.json` | 무시됨 (전사문 포함) | mock 데이터는 **`src/mocks/*.ts`** 로 작성 (문서 5) |
| `.env`, `.env.*` | 무시됨, `.env.example`만 허용 | `frontend/.env.example`만 커밋 (문서 13) |
| `node_modules/`, `dist/`, `.vite/`, `coverage/` | 무시됨 | 그대로 |
| lock 파일 | 커밋 유지 | `frontend/pnpm-lock.yaml` 커밋 |
| 영상·음성(`*.mp4`, `*.webm`, `*.mp3` 등) | 무시됨 (개인정보) | 시연용 샘플 영상은 레포에 넣지 않음. 꼭 필요하면 팀 합의 후 `git add -f` |
| 모델 파일(`*.task`, `*.bin`, `*.onnx` 등) | 무시됨 | 🟩 얼굴·자세 감지 코드를 React로 옮길 때 MediaPipe `.task` 모델 파일은 커밋 불가 → 불러오는 방법 AI 담당과 따로 정하기 |

**`.gitignore` 때문에 프론트에서 쓰면 안 되는 폴더 이름** — 아래 이름은 `frontend/` 안 어디에 만들어도 **통째로 무시됨**

`env`, `venv`, `build`, `out`, `dist`, `target`, `logs`, `tmp`, `temp`, `coverage`, `uploads`(최상위), `storage`(최상위), `artifacts`(최상위)

- 예: 환경 설정 코드를 `src/env/`에 두면 커밋이 안 됨 → `src/config/` 사용
- 새 폴더를 만들었는데 `git status`에 안 보이면 이 목록부터 확인

---

# 개발 환경 버전 ✅

| 도구 | 팀 기준 | 인서 현재 | 할 일 |
| --- | --- | --- | --- |
| Node.js | **26 LTS** (`.nvmrc`에 `26`) | v26.13.0 ✅ | 완료 (11/9 업데이트). 26 계열은 2029년 4월까지 지원 |
| pnpm | **11** (`packageManager` 필드에 정확한 버전 기록) | 11.18.0 | 그대로 사용 |
| npm | 사용 안 함 | 11.19.0 | 신경 쓰지 않음 (Node에 포함된 것) |
| Corepack | 사용 안 함 | — | Node 25부터 Node에 포함되지 않음. `corepack enable` 쓰지 않기 |

- **맞춰야 하는 건 메이저 버전**(Node 26, pnpm 11)뿐. 패치 버전 차이는 문제 삼지 않음
- 승민님 버전이 다르면: Node 24 이하·pnpm 10 이하는 위 기준으로 올리기
- Node 홀수 버전(25, 27 Alpha)은 쓰지 않음

### 라이브러리 버전

| 라이브러리 | 기준 | 정하는 방법 |
| --- | --- | --- |
| React, React DOM | `pnpm create vite`(react-ts)가 설치한 버전 | 프로젝트 생성 후 `package.json` 값을 이 표에 기록 |
| Vite | 위와 같음 | 위와 같음 |
| TypeScript | 위와 같음 (**정식 버전만**, Beta·RC 금지) | 위와 같음 |
| ESLint | 위와 같음 | 위와 같음 |
| @tanstack/react-query (+ devtools, eslint-plugin) | **5.x** | `pnpm add`로 설치된 버전 기록 |
| React Router | 설치 시 정식 최신 메이저 | 설치 후 기록 |

- 실제 설치 버전은 **`pnpm-lock.yaml`이 고정**하므로, 둘 다 `pnpm install`만 하면 같은 버전이 깔림
- 라이브러리 **메이저 버전 업데이트는 중간점검·최종발표 직전에 하지 않음** (합의 후에만)
- 프로젝트 생성 첫날, 위 표의 "기준" 칸을 실제 버전 숫자로 채워서 커밋

---

# 전체 규칙 요약

| # | 규칙 | 시점 | 비고 |
| --- | --- | --- | --- |
| 1 | 템플릿은 Vite `react-ts`, 모든 소스는 `.ts`/`.tsx`만 | 🟥 | `.js`/`.jsx` 금지 (설정 파일 제외) |
| 2 | 패키지 매니저는 **pnpm**만, `pnpm-lock.yaml` 커밋, Node 버전 고정 | 🟥 | ✅ 확정 · npm/yarn 명령 사용 금지 |
| 3 | `tsconfig` `strict: true`, `any` 금지 | 🟥 | |
| 4 | ESLint + Prettier 설정 레포에 포함, 저장 시 자동 정렬 | 🟥 | |
| 5 | import 별칭 `@/` = `src/` | 🟥 | |
| 6 | 폴더 구조 고정, `pages/`는 각자 담당 폴더만 수정 | 🟥 | 공통 폴더 수정은 먼저 공유 |
| 7 | 이름 규칙 (컴포넌트 PascalCase, 변수 camelCase 등) | 🟥 | 문서 3 |
| 8 | API 필드명·enum 값·null 의미는 백엔드 DTO 그대로 | 🟥 | 🔁 |
| 9 | API 타입은 `src/types/api.ts` 한 곳에서만 정의 | 🟥 | |
| 10 | API 호출은 `src/api/client.ts` 공통 함수만 사용 | 🟥 | |
| 11 | 서버 데이터는 **TanStack Query v5**로만 다룸 (`useEffect`로 fetch 금지) | 🟥 | ✅ 확정 · 문서 5-1 |
| 11-1 | `QueryClient`는 `lib/queryClient.ts` 하나, 기본 옵션 고정 | 🟥 | 문서 5-1 |
| 11-2 | queryKey는 `api/queryKeys.ts`에서만 생성, 쓰는 변수는 전부 키에 포함 | 🟥 | 문서 5-1 |
| 11-3 | 화면에서 `useQuery` 직접 호출 금지, `queries/`의 커스텀 훅만 사용 | 🟥 | 문서 5-1 |
| 11-4 | 데이터를 바꾸는 요청 뒤엔 정해진 queryKey를 `invalidateQueries` | 🟥 | 문서 5-1 갱신표 |
| 11-5 | 중간점검까지 쓰는 기능은 `useQuery`·`useMutation`·`invalidateQueries`만 | 🟥 | 그 외는 합의 후 |
| 12 | 비즈니스 계산(점수·배지·delta·우선순위)은 프론트에서 안 함 | 🟥 | 🔁 서버 값 그대로 표시 |
| 13 | 라우팅은 React Router, URL은 백엔드 리소스 구조를 따름 | 🟨 | |
| 14 | 전역 상태 최소화, Redux 등 추가 안 함 | 🟨 | |
| 15 | 스타일은 **CSS Modules**, 색·폰트·간격은 `tokens.css` 한 곳 | 🟥 | ✅ 확정 |
| 16 | 공통 컴포넌트 props를 먼저 합의하고 만든다 | 🟥 | 담당 인서 |
| 17 | 로딩·빈 값·에러·null 표시 방식 통일 | 🟨 | 문서 10 |
| 18 | 화면 문구는 해요체, 서버 문구는 손대지 않고 표시 | 🟨 | 🔁 서버 문구 |
| 19 | `VITE_` 환경 변수에 비밀값 넣지 않기 | 🟥 | 브라우저에 그대로 노출됨 |
| 20 | 브랜치·커밋·PR 규칙 | 🟥 | 문서 12 |
| 21 | PR 전에 `tsc --noEmit` + lint 통과 | 🟨 | |
| 22 | 라이브러리 추가는 둘이 합의 후에만 | 🟥 | |

---

# 문서 1. 프로젝트 셋업·도구 🟥

### 규칙
- 템플릿은 `pnpm create vite` → **React → TypeScript**
- 설치·실행은 **pnpm 명령만** 사용 (`npm install` 한 번이라도 하면 `package-lock.json`이 생겨서 섞임)
- 모든 소스 파일은 `.ts` / `.tsx`
- Node 버전, 패키지 매니저, 주요 라이브러리 버전 고정
- ESLint + Prettier + `strict` 타입 검사 켜고 시작

### 세부
| 항목 | 정할 것 | 메모 |
| --- | --- | --- |
| Node 버전 | `.nvmrc`에 `26` 기록 | ✅ 26 LTS (승민님 버전 확인 후 확정) |
| 패키지 매니저 | **pnpm** ✅ 확정 | `package.json`의 `packageManager` 필드로 버전 고정 |
| lock 파일 | `frontend/pnpm-lock.yaml`만 커밋 | `package-lock.json`·`yarn.lock`이 생기면 **지우기만** (레포 `.gitignore`는 수정 안 함) |
| 설치 방법 | 각자 설치된 pnpm 사용, **메이저 버전(11) 일치만 확인** | Node 25부터 Corepack이 Node에 포함되지 않아서 `corepack enable`은 쓰지 않음 |
| Node 버전 | **26 LTS** (`.nvmrc`에 `26`) | 패치 버전은 최신 26으로 업데이트 권장 |
| TypeScript | `strict: true` | 나중에 켜면 에러가 한꺼번에 쏟아져서 처음부터 |
| `any` | ESLint로 금지(`no-explicit-any`) | 정말 필요하면 `unknown` 후 좁히기 |
| ESLint | 템플릿 기본 + React Hooks 규칙 | |
| Prettier | `.prettierrc` 레포에 포함 | 세미콜론·따옴표·줄 길이 등 여기서 통일 |
| 에디터 | VS Code 저장 시 Prettier 자동 실행 | ✅ 레포가 `.vscode/`를 무시하므로 **각자 사용자 설정**으로 켬 (아래 값) |
| import 별칭 | `@/` → `src/` | `vite.config.ts`와 `tsconfig` 둘 다 설정해야 동작 |
| 라이브러리 추가 | 합의 후 `pnpm add` (개발용은 `pnpm add -D`) | 같은 일을 하는 라이브러리 두 개가 들어오는 걸 막기 위해 |

명령어 대응표

| 하고 싶은 것 | npm (쓰지 않음) | **pnpm** |
| --- | --- | --- |
| 전체 설치 | `npm install` | `pnpm install` |
| 라이브러리 추가 | `npm install 이름` | `pnpm add 이름` |
| 개발용 추가 | `npm install -D 이름` | `pnpm add -D 이름` |
| 삭제 | `npm uninstall 이름` | `pnpm remove 이름` |
| 스크립트 실행 | `npm run dev` | `pnpm dev` |
| 설치 안 한 도구 실행 | `npx 도구` | `pnpm dlx 도구` |
| 설치한 도구 실행 | `npx tsc` | `pnpm exec tsc` |

```json
// package.json 일부 — pnpm 버전을 레포에 고정 (버전 숫자는 설치한 값으로)
{ "packageManager": "pnpm@<설치한 버전>" }
```

```json
// .prettierrc — ✅ 이 설정으로 확정
{ "semi": true, "singleQuote": true, "printWidth": 100, "trailingComma": "all" }
```

```json
// VS Code 사용자 설정(settings.json, 각자) — 저장할 때 Prettier·ESLint 자동 적용
{
  "editor.formatOnSave": true,
  "editor.defaultFormatter": "esbenp.prettier-vscode",
  "editor.codeActionsOnSave": { "source.fixAll.eslint": "explicit" }
}
```

- 설치할 VS Code 확장: **Prettier**(`esbenp.prettier-vscode`), **ESLint**(`dbaeumer.vscode-eslint`)
- 설정이 각자 컴퓨터에 있어서 놓치기 쉬움 → 정렬이 안 맞으면 PR 전에 `pnpm exec prettier --write .`로 맞추기

> 💬 **비판적으로 볼 점:** 설정을 너무 촘촘하게 잡으면 4일 일정에서 lint 에러 고치느라 시간이 빠짐. 첫날은 템플릿 기본 ESLint + Prettier + strict만 켜고, 규칙 추가는 중간점검 이후에.

---

# 문서 2. 폴더 구조·파일 규칙 🟥

### 규칙
- 아래 구조로 고정
- `pages/` 안은 **각자 담당 폴더만** 수정
- `components/`, `types/`, `api/client.ts`, `api/queryKeys.ts`, `lib/queryClient.ts`, `styles/`, `router.tsx`, `paths.ts`, `layouts/`, `hooks/`, `utils/`, `pages/Rehearsal/`은 공통 영역 → **수정 전에 상대에게 공유**

### 세부
```
src/
  api/
    client.ts        # 공통 fetch (공통)
    report.ts        # 리포트 API 함수 (승민)
    attempt.ts       # 가져오기·회차 API 함수 (승민)
    compare.ts       # 회차 비교 API 함수 (인서)
    rubric.ts        # 평가 기준 API 함수 (인서)
    document.ts      # 문서 목록·업로드 API 함수 (인서)
    queryKeys.ts     # queryKey 모음 (공통, 문서 5-1)
  queries/
    report.ts        # useReportQuery, useImportAttemptMutation (승민)
    proposals.ts     # useProposalsQuery (승민)
    compare.ts       # useCompareQuery, useRubricQuery (인서)
    documents.ts     # useDocumentsQuery, useUploadDocumentMutation (인서)
  lib/
    queryClient.ts   # QueryClient + 기본 옵션 (공통, 문서 5-1)
  types/
    api.ts           # 백엔드 DTO 타입 (공통)
  components/        # 공통 컴포넌트 (인서 담당, 문서 9)
  pages/
    Proposals/       # 내 제안 목록 (승민)
    Report/          # 발표 리포트 (승민)
    Overview/        # 개요·업로드 (인서)
    Compare/         # 회차 비교 (인서)
    Rehearsal/       # '제안 발표 준비' 단계 틀 — 왼쪽 패널 + 하위 탭 (리포트·회차 비교가 같이 씀, 수정 전 공유)
    NotFound/        # 없는 주소 404 화면 (인서, 문서 6)
    Placeholder/     # 아직 안 만든 화면 자리의 임시 화면 — 네 화면이 다 연결되면 삭제
  assets/            # 피그마에서 받은 이미지·아이콘 (kebab-case)
  layouts/           # 화면을 감싸는 틀 — 주소를 읽고 헤더·단계 탭을 조립 (공통, 문서 6)
    MainLayout.tsx     # 제안 밖 화면 (헤더에 로고 + 프로필)
    ProposalLayout.tsx # 제안 안 화면 (헤더 + 단계 탭)
    HeaderProfile.tsx  # 헤더 프로필 (로그인한 사용자가 없으면 숨김)
  hooks/             # 공통 훅
    useCurrentUser.ts  # 지금 로그인한 사용자 — 로그인이 생기면 이 파일만 바꿈
  utils/
    format.ts        # 숫자·날짜 표시 함수 (공통)
    params.ts        # 주소에서 읽은 id 검사 (parseId) (공통)
  styles/
    tokens.css       # 색·폰트·간격 토큰 (공통)
    reset.css        # 브라우저 기본 스타일 초기화 (공통, 문서 8)
  mocks/             # 개발용 응답 예시 — .ts 파일만 (*.report.json은 레포에서 무시됨)
    user.ts          # 로그인 전까지 쓰는 예시 사용자 — hooks/useCurrentUser.ts에서만 가져다 씀
    documents.ts     # 문서 목록 예시 + 가짜 서버 함수 — api/document.ts에서만 가져다 씀 (인서)
  router.tsx         # 라우트 정의: 주소 → 화면 연결 (공통)
  paths.ts           # 주소를 만드는 함수 모음 (공통, 문서 6)
```

| 항목 | 규칙 |
| --- | --- |
| 파일 하나에 컴포넌트 | 한 개 (작은 내부 컴포넌트는 같은 파일 허용) |
| export 방식 | **named export 통일** (`export function ReportPage`) — 이름이 바뀌어도 찾기 쉬움 |
| 화면 전용 컴포넌트 | `pages/Report/components/`처럼 화면 폴더 안에 둠. 두 화면 이상에서 쓰게 되면 `components/`로 옮김 |
| `index.ts` 묶음 파일 | ✅ `components/`에만 사용 (`import { Badge, Card } from '@/components'`). 화면 폴더에는 만들지 않음 |

> 💬 **비판적으로 볼 점:** 공통 영역을 "말하고 고친다"는 규칙은 지키기 어려움. 실제로는 **공통 파일 수정은 별도 PR로 먼저 올리기**처럼 눈에 보이는 규칙으로 정하는 게 나음.

---

# 문서 3. 이름 규칙 🟥

### 규칙
- 프론트 코드 이름은 아래 표를 따름
- **API에서 오는 필드명은 바꾸지 않음** 🔁

### 세부
| 대상 | 규칙 | 예시 |
| --- | --- | --- |
| 컴포넌트·컴포넌트 파일 | PascalCase | `ReportHeader.tsx` |
| 일반 함수·변수 | camelCase | `totalScore`, `formatScore()` |
| 커스텀 훅 | `use` + camelCase | `useCompare.ts` |
| 타입·인터페이스 | PascalCase | `ReportView`, `MetricCard` |
| 유니온 타입 | PascalCase | `BadgeLevel`, `AttemptStatus` |
| 상수 | UPPER_SNAKE_CASE | `MAX_UPLOAD_MB` |
| 이벤트 핸들러 (내부) | `handle` + 동작 | `handleImportClick` |
| 이벤트 props | `on` + 동작 | `onImport` |
| boolean | `is` / `has` / `can` | `isLoading`, `hasVideo` |
| API 함수 (`api/`) | 동사 + 대상 | `getReport`, `importAttempt`, `getCompare` |
| 조회 훅 (`queries/`) | `use` + 대상 + `Query` | `useReportQuery`, `useCompareQuery` |
| 변경 훅 (`queries/`) | `use` + 동작 + `Mutation` | `useImportAttemptMutation`, `useUploadDocumentMutation` |
| queryKey | `queryKeys.대상(파라미터)` | `queryKeys.report(attemptId)` |
| 페이지 컴포넌트 | 접미사 `Page` | `ReportPage`, `ComparePage` |
| 라우트 경로 | kebab-case | `/proposals/:id/compare` |
| CSS 클래스 (CSS Modules일 때) | camelCase | `styles.cardHeader` |
| 이미지·아이콘 파일 | kebab-case | `icon-close.svg` |
| API 응답 필드 | 🔁 **백엔드 DTO 그대로** (camelCase) | `attemptNo`, `deltaText` |

- report.json 원본은 `rubric_version`처럼 snake_case지만, 프론트는 **백엔드 DTO만** 받으므로 snake_case를 직접 다룰 일이 없어야 함. 만약 snake_case 필드가 내려오면 프론트에서 바꾸지 말고 백엔드에 알리기 🔁

---

# 문서 4. 타입·데이터 규칙 🟥

### 규칙
- 백엔드 DTO 타입은 `src/types/api.ts` **한 파일에만** 정의
- 필드명·enum 값·`null` 의미는 백엔드 DTO 그대로 🔁
- 값이 없으면 `null` (`undefined`와 섞지 않음)
- 상태값은 `string`이 아니라 **유니온 타입**

### 세부
| 항목 | 규칙 | 표시 |
| --- | --- | --- |
| 필드명 | DTO와 1:1 | 🔁 |
| enum 값 | `'GOOD' \| 'WARN' \| 'BAD'`, `'UPLOADING' \| 'ANALYZING' \| 'DONE' \| 'FAILED'` 등 백엔드 값 그대로 | 🔁 |
| 없는 값 | `null` = 측정 못 함/해당 없음. `0`과 다르게 표시 | 🔁 의미는 백엔드, 표시 방법은 문서 10 |
| 날짜 | ISO 문자열 그대로 받고, 표시할 때만 `utils/format.ts`로 변환 | 🔁 형식 |
| 단위 | 시간은 **초**, 시선 유지율은 **0~1 비율** (명세 기준). 화면 % 변환은 프론트 | 🔁 단위 |
| 모르는 code | 경고 `code`가 목록에 없으면 기본 아이콘·회색 처리 (명세 2절 합의) | 🔁 |
| 타입 작성 방법 | ✅ 중간점검까지 **손으로 작성** | 🔁 백엔드 Swagger 사용 시 이후 자동 생성 검토 |

```ts
// src/types/api.ts — 백엔드 DTO와 1:1로 맞춘 공통 타입
export type BadgeLevel = 'GOOD' | 'WARN' | 'BAD';
export type AttemptStatus = 'UPLOADING' | 'ANALYZING' | 'DONE' | 'FAILED';

export interface Badge {
  level: BadgeLevel;
  text: string;
}

export interface MetricCard {
  key: string;
  label: string;
  valueText: string;
  value: number | null;
  delta: number | null;
  deltaText: string | null;
  badge: Badge | null;
}
```

> 💬 **비판적으로 볼 점:**
> - 타입을 손으로 쓰면 백엔드가 필드를 바꿨을 때 프론트가 모름. 백엔드가 Swagger(springdoc)를 쓰면 `openapi-typescript`로 자동 생성하는 게 더 안전함. 다만 첫날 세팅 시간이 들어서, **중간점검까지는 손으로 쓰고 이후 자동 생성 검토**가 현실적. 🔁 승민님 백엔드 문서에서 Swagger 사용 여부 확인
> - 명세 DTO 예시에서 `items[].note`처럼 일부 항목에만 있는 필드가 있음. 이런 건 `note?: string`이 아니라 **항상 오고 없으면 null**로 해 달라고 백엔드에 요청하면 프론트 분기가 줄어듦 🔁

---

# 문서 5. API 호출 규칙 🟥

### 규칙
- 모든 요청은 `src/api/client.ts`의 공통 함수 사용 (컴포넌트에서 `fetch` 직접 호출 금지)
- API 함수는 `src/api/` 안 기능별 파일에 둠
- 경로·메서드·요청/응답 형식·에러 형식은 🔁 **백엔드 문서 그대로**
- 서버 데이터는 TanStack Query로 관리 ✅ (문서 5-1)
- `api/` 함수는 **실패하면 반드시 throw** (그래야 TanStack Query가 `error`로 잡음)

### 세부
| 항목 | 규칙 | 표시 |
| --- | --- | --- |
| 기본 주소 | `import.meta.env.VITE_API_BASE_URL` | |
| API 경로·메서드 | 백엔드 문서 기준 | 🔁 |
| 에러 응답 형식 | 백엔드 형식 `{ code, message }`를 `client.ts` 한 곳에서 해석해 `ApiError`로 throw. 화면은 `error.message`를 그대로 표시 | 🔁 백엔드 문서 4절 |
| 인증 헤더 | 로그인이 생기면 `client.ts`에서만 붙임 | 🔁 (중간점검 범위 밖) |
| CORS | 개발 중엔 **Vite proxy**로 `/api`를 Spring에 넘기는 방식 추천 | 🔁 백엔드 CORS 설정과 맞추기 |
| 서버 데이터 관리 | TanStack Query v5 | ✅ 확정 · 문서 5-1 |
| 폴링 | 상태 API(`/api/attempts/{id}/status`)는 중간점검 이후. `refetchInterval`로 처리 | 🔁 (🟩) |
| 개발용 가짜 데이터 | `src/mocks/report.ts`처럼 **TS 파일**로 명세 DTO 예시 저장 (`types/api.ts` 타입 적용). 서버 대신 쓰려면 **`api/` 함수 안에서만** `VITE_USE_MOCK`으로 바꿔 끼움 (화면·훅은 모르게) | `*.report.json`은 레포에서 무시되고 전사문이 들어 있을 수 있어 사용 금지 |

현재 명세(승민님 11/7) 기준 API — 🔁 전부 백엔드 문서 최종본으로 다시 확인

| 메서드 | 경로 | 쓰는 화면 | 프론트 담당 |
| --- | --- | --- | --- |
| POST | `/api/proposals/{id}/attempts/import` | 엔진 결과 불러오기 | 승민 |
| GET | `/api/attempts/{id}/report` | 발표 리포트 | 승민 |
| GET | `/api/attempts/{id}/video` | 다시 보기 | 승민 |
| GET | `/api/proposals/{id}/compare` | 회차 비교 | 인서 |
| GET | `/api/rubrics/{version}` | 평가 기준 근거 | 인서 |
| GET | `/api/attempts/{id}/status` | 분석 중 (🟩 중간점검 이후) | — |
| GET | `/api/proposals/{id}/documents` | 개요 — 문서 목록 | 인서 (🔁 임시, 백엔드 `document/` 만들 때 확정) |
| POST | `/api/proposals/{id}/documents` | 개요 — 문서 업로드 (`multipart/form-data`, 칸 이름 `type`·`file`) | 인서 (🔁 임시) |
| — | 내 제안 목록 API | 내 제안 목록 | 🔁 백엔드 문서에서 확인 |

```ts
// src/api/client.ts — 모든 요청이 거치는 공통 함수
const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''; // 비워 두면 Vite proxy(/api)를 탐

export class ApiError extends Error {
  status: number;
  code: string | null; // 백엔드 ErrorCode 이름. 본문이 없으면 null
  // 생성자 생략 — 실제 파일 참고
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = init?.body instanceof FormData; // 파일 업로드는 브라우저가 Content-Type을 붙임
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: isFormData ? undefined : { 'Content-Type': 'application/json' },
    ...init,
  });
  if (!res.ok) throw await toApiError(res); // { code, message } → ApiError (본문이 없으면 기본 문구)
  return res.json() as Promise<T>;
}
```

- 화면에서 특정 에러만 다르게 처리해야 하면 `error instanceof ApiError && error.code === 'ATTEMPT_ALREADY_IMPORTED'`처럼 **`code`로 구분** (문구로 구분 금지)
- `.env`가 없어도 주소가 `undefined/api/...`가 되지 않도록 기본값은 빈 문자열

> 💬 **비판적으로 볼 점:**
> - 파일 업로드(개요)는 `Content-Type: application/json`이 아니라 `multipart/form-data`임. `api()`에 **`body`로 `FormData`를 넘기면 `Content-Type`을 넣지 않음**(브라우저가 boundary를 붙여야 함). 업로드 함수에서 `Content-Type`을 직접 적지 않기
> - mock 데이터에 **null 들어간 경우도 꼭 넣기.** 지금 리포트 9개는 `code`·`slide`가 없어서 null로 오니까, null 화면이 실제로 제일 많이 보일 것
> - `api()`가 `res.json()`을 무조건 부르기 때문에, 응답 본문이 없는 API(204 등)가 생기면 에러가 남 → 그런 API가 생기면 `client.ts`에서 처리 🔁

---

# 문서 5-1. 서버 데이터 관리 — TanStack Query 🟥

> 기준 버전: `@tanstack/react-query` **v5** (2026-11-06 기준 최신 5.107.1). 블로그 예제는 v3·v4 문법이 많으니 **공식 문서 v5만** 참고
> 둘 다 처음 쓰는 라이브러리라, **중간점검까지는 기능을 최소로** 쓰는 게 핵심

### 규칙
1. `QueryClient`는 `src/lib/queryClient.ts`에서 **하나만** 만들고, `main.tsx`에서 `QueryClientProvider`로 감쌈
2. 기본 옵션은 이 파일에서만 바꿈 (재시도 1번, 창 포커스 재요청 끔)
3. queryKey는 `src/api/queryKeys.ts`의 함수로만 만듦. **화면에서 배열을 직접 쓰지 않음**
4. `queryFn`이 쓰는 변수(id, version 등)는 **전부 queryKey에 넣음**
5. 화면 컴포넌트는 `useQuery`/`useMutation`을 직접 부르지 않고 **`src/queries/`의 커스텀 훅**만 씀
6. 데이터를 바꾸는 요청(`useMutation`) 성공·실패 후엔 아래 **갱신표**에 적힌 queryKey를 `invalidateQueries`
7. 서버 데이터를 `useState`에 복사하지 않음 (복사하면 갱신이 안 따라옴)
8. 중간점검까지 쓰는 기능은 `useQuery`·`useMutation`·`useQueryClient().invalidateQueries`만. 그 외(`setQueryData`, 낙관적 업데이트, `useSuspenseQuery`, `useInfiniteQuery`, prefetch 등)는 **합의 후**
9. 로딩 판단은 v5 기준 **`isPending`** 사용 (아래 주의사항)
10. Devtools는 **개발 환경에서만** 표시

### 세부 1 — 설치·설정

```bash
pnpm add @tanstack/react-query
pnpm add -D @tanstack/react-query-devtools @tanstack/eslint-plugin-query
```

```ts
// src/lib/queryClient.ts — 앱 전체에서 하나만 쓰는 QueryClient와 기본 옵션
import { QueryClient } from '@tanstack/react-query';

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1, // 기본 3번 → 디버깅 헷갈려서 1번으로
      refetchOnWindowFocus: false, // 창 돌아올 때 자동 재요청 끔
    },
  },
});
```

```tsx
// src/main.tsx — QueryClientProvider로 앱 전체를 감싸기
import { QueryClientProvider } from '@tanstack/react-query';
import { ReactQueryDevtools } from '@tanstack/react-query-devtools';
import { queryClient } from '@/lib/queryClient';

createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={queryClient}>
    <App />
    {import.meta.env.DEV && <ReactQueryDevtools />}
  </QueryClientProvider>,
);
```

### 세부 2 — queryKey 모음

```ts
// src/api/queryKeys.ts — 모든 queryKey는 여기서만 생성
export const queryKeys = {
  proposals: () => ['proposals'] as const,
  documents: (proposalId: number) => ['documents', proposalId] as const,
  report: (attemptId: number) => ['report', attemptId] as const,
  compare: (proposalId: number) => ['compare', proposalId] as const,
  rubric: (version: string) => ['rubric', version] as const,
  attemptStatus: (attemptId: number) => ['attemptStatus', attemptId] as const, // 🟩 중간점검 이후
};
```

| 규칙 | 이유 |
| --- | --- |
| 첫 요소는 대상 이름(문자열) | `invalidateQueries({ queryKey: ['compare'] })`처럼 앞부분만으로 한꺼번에 갱신 가능 |
| 쓰는 파라미터를 모두 포함 | 빠뜨리면 회차를 바꿔도 **이전 회차 리포트가 그대로 보이는 버그** |
| 순서 고정 (대상 → id → 옵션) | 배열 순서가 다르면 다른 키로 취급됨 |
| 새 키 추가는 공통 파일 수정 | 문서 2 규칙대로 상대에게 공유 |

### 세부 3 — 조회 훅 (`useQuery`)

```ts
// src/queries/report.ts — 리포트 조회 훅
import { useQuery } from '@tanstack/react-query';
import { getReport } from '@/api/report';
import { queryKeys } from '@/api/queryKeys';

export function useReportQuery(attemptId: number) {
  return useQuery({
    queryKey: queryKeys.report(attemptId),
    queryFn: () => getReport(attemptId),
  });
}
```

```tsx
// 화면에서 쓰는 예시 — 로딩·에러·데이터 순서로 처리
const { data, error, isPending } = useReportQuery(attemptId);

if (isPending) return <Loading />;
if (error) return <ErrorState message={error.message} />;
return <ReportView report={data} />;
```

### 세부 4 — 변경 훅 (`useMutation`) + 갱신

```ts
// src/queries/report.ts — 엔진 결과 불러오기 후 관련 데이터 갱신
import { useMutation, useQueryClient } from '@tanstack/react-query';

export function useImportAttemptMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (engineReportId: string) => importAttempt(proposalId, engineReportId),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.compare(proposalId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.proposals() });
    },
  });
}
```

```tsx
// 화면에서 쓰는 예시 — 결과를 기다려야 하면 mutateAsync
const importMutation = useImportAttemptMutation(proposalId);
const { attemptId } = await importMutation.mutateAsync(engineReportId);
navigate(paths.report(proposalId, attemptId));
```

**갱신표** — 데이터를 바꾼 뒤 무엇을 `invalidateQueries` 할지 (중간점검 범위)

| 동작 (mutation) | 담당 | 갱신할 queryKey |
| --- | --- | --- |
| 엔진 결과 불러오기 (`importAttempt`) | 승민 | `compare(proposalId)`, `proposals()` |
| 문서 업로드 (`uploadDocument`) | 인서 | `documents(proposalId)`, `proposals()` |
| (🟩) 다음 회차 목표로 연습 시작 | — | 이후 추가 |

- 갱신은 **`onSettled`**에 둠 (성공·실패 모두 서버 상태를 다시 맞추기 위해)
- 새 mutation을 만들면 **이 표에 먼저 한 줄 추가** → 상대 화면이 갱신되는지 서로 확인 가능
- `refetchQueries`가 아니라 **`invalidateQueries`** 사용 (지금 화면에 없는 데이터는 들어갈 때 받음)

### 세부 5 — 폴링 (🟩 중간점검 이후)

```ts
// src/queries/attempt.ts — DONE·FAILED가 되면 자동으로 멈추는 상태 조회
export function useAttemptStatusQuery(attemptId: number) {
  return useQuery({
    queryKey: queryKeys.attemptStatus(attemptId),
    queryFn: () => getAttemptStatus(attemptId),
    refetchInterval: (query) =>
      ['DONE', 'FAILED'].includes(query.state.data?.status ?? '') ? false : POLL_INTERVAL_MS,
  });
}
```

- 간격 상수(`POLL_INTERVAL_MS`)는 백엔드·엔진 부하를 보고 정함 🔁
- 화면마다 `setInterval` 직접 쓰기 금지

### 세부 6 — 주의사항 (처음 쓸 때 자주 틀리는 것)

| # | 주의사항 | 대응 |
| --- | --- | --- |
| 1 | **queryKey에 변수 누락** → 값이 바뀌어도 재요청 안 함 | `queryKeys.ts`로만 생성 + ESLint `@tanstack/query/exhaustive-deps` |
| 2 | **`isPending` vs `isLoading`** — v5에서 `isPending`은 "아직 데이터 없음", `isLoading`은 "데이터 없음 + 지금 요청 중" | 화면 로딩 판단은 `isPending`. "백그라운드로 다시 받는 중" 표시는 `isFetching` |
| 3 | **기본 재시도 3번·창 포커스 재요청** → 백엔드 로그에 요청이 여러 번 찍힘 | `queryClient.ts`에서 꺼둠 (규칙 2) |
| 4 | **`staleTime` 기본값 0** → 화면 들어갈 때마다 다시 요청 | 중간점검까지는 기본값 유지. 평가 기준(rubric)처럼 안 바뀌는 데이터만 이후에 `staleTime` 늘리기 검토 |
| 5 | **`await mutation.mutate()`는 기다리지 않음** | 결과가 필요하면 `mutateAsync` + `try/catch` |
| 6 | **`api()`가 실패해도 throw 안 하면** `error`가 안 잡힘 | `client.ts`에서 `!res.ok`면 throw (문서 5) |
| 7 | **id가 아직 없을 때 요청됨** (URL 파라미터 파싱 전 등) | 훅에 `enabled: Number.isFinite(id)` 추가 |
| 8 | **서버 데이터를 `useState`로 복사** → 갱신해도 화면이 안 바뀜 | `data`를 그대로 렌더링 (규칙 7) |
| 9 | **QueryClient를 컴포넌트 안에서 생성** → 렌더링마다 캐시가 날아감 | `lib/queryClient.ts`에서 한 번만 (ESLint `@tanstack/query/stable-query-client`) |
| 10 | **v3·v4 예제 복붙** (`useQuery('key', fn)`, `cacheTime` 등) | v5는 객체 하나로 넘기고 `cacheTime` → `gcTime` |

### 세부 7 — ESLint 설정

```js
// eslint.config.js — TanStack Query 권장 규칙 추가
import pluginQuery from '@tanstack/eslint-plugin-query';

export default [
  ...pluginQuery.configs['flat/recommended'],
  // 기존 설정 …
];
```

> 💬 **비판적으로 볼 점:**
> - 둘 다 처음이라 **첫날 오전에 공식 문서 Quick Start + Important Defaults 두 페이지를 같이 읽고** 시작하는 걸 일정에 넣기. 이걸 건너뛰면 주의사항 2·3·4번에서 시간을 씀
> - 커스텀 훅을 `queries/`로 한 번 더 감싸는 건 파일이 늘어나는 단점이 있음. 대신 **queryKey·갱신 규칙이 한 곳에 모여서** 둘이 다른 방식으로 쓰는 걸 막아 줌. 화면이 적은 지금 정해 두는 게 나중에 고치는 것보다 쌈
> - TanStack Query가 캐시를 해 줘도 **비즈니스 계산은 여전히 백엔드**(규칙 12). `select` 옵션으로 데이터를 가공하고 싶어지면 그건 백엔드에 요청할 일인지 먼저 확인

---

# 문서 6. 라우팅 🟨

### 규칙
- React Router 사용
- URL은 백엔드 리소스 구조를 따라 만듦 (🔁 ID 이름)
- 탭(발표 리포트·꼬리질문 리포트·회차 비교)은 URL로 구분 → 새로고침해도 같은 탭

### 세부
| 화면 | 경로 (안) | 담당 |
| --- | --- | --- |
| 내 제안 목록 (메인) | ✅ `/proposals` (`/`는 여기로 이동) | 승민 |
| 개요 | `/proposals/:proposalId` | 인서 |
| 발표 리포트 | `/proposals/:proposalId/attempts/:attemptId/report` | 승민 |
| 회차 비교 | `/proposals/:proposalId/compare` | 인서 |
| 없는 주소 | `*` → 404 화면 | 인서 (공통) |

화면은 **틀 두 종류** 안에 들어감 (주소는 위 표 그대로, `router.tsx`에서 묶는 방식만 다름)

| 틀 | 감싸는 화면 | 보이는 것 |
| --- | --- | --- |
| `layouts/MainLayout` | 내 제안 목록, 404 | 헤더(로고 + 프로필) |
| `layouts/ProposalLayout` | `/proposals/:proposalId` 아래 전부 | 헤더(내 제안 ⌄ + 프로필 + ✕) + 단계 탭 6개 |
| └ `pages/Rehearsal/RehearsalLayout` | 발표 리포트, 회차 비교 | 왼쪽 패널 + 하위 탭(발표 리포트·꼬리질문 리포트·회차 비교) |

```tsx
// src/router.tsx 일부 — 각자 자기 줄의 element만 바꿈
{
  path: '/proposals/:proposalId',
  element: <ProposalLayout />,
  children: [
    { index: true, element: <OverviewPage /> }, // 인서
    {
      element: <RehearsalLayout />,
      children: [
        { path: 'attempts/:attemptId/report', element: <ReportPage /> }, // 승민
        { path: 'compare', element: <ComparePage /> }, // 인서
      ],
    },
  ],
}
```

- 단계 화면(개요 등)은 `SplitPane`으로 **왼쪽 입력 패널 + 오른쪽 결과 영역**을 만들고, 오른쪽은 `PaneBody`(본문 + 아래 버튼 줄)를 씀. 왼쪽 패널 내용은 단계마다 다르므로 **그 단계 화면 담당자가** 만듦
- 발표 리포트·회차 비교는 왼쪽 패널이 같으므로 `pages/Rehearsal/RehearsalSidePanel.tsx` **한 곳에만** 만듦 (각 화면에서 따로 만들지 않음). 두 화면은 오른쪽 본문만 `PaneBody`로 채움
- 회차 비교에서 '발표 리포트' 탭을 누르면 **회차 비교 응답의 최근 회차**(회차 번호가 가장 큰 것)로 이동. 회차가 없으면 탭 비활성 🔁 `CompareView` 필드는 명세 확인 후 확정
- 잠긴 단계 탭을 누르면 토스트로 "이전 단계를 먼저 끝내 주세요" 표시. 단계 완료·잠금 값은 🔁 서버 값이 생기면 연결 (지금은 화면이 있는 단계만 열어 둠)
- 주소의 `proposalId`·`attemptId`는 `utils/params.ts`의 `parseId`로 읽음. **1 이상의 정수가 아니면 404 화면** (`/proposals/abc` 등)
- 로그인 전까지 프로필은 `hooks/useCurrentUser.ts`가 **개발 서버(`pnpm dev`)에서만** 예시 사용자를 돌려줌. 빌드 결과에는 프로필이 안 보임
- 주소 문자열은 **`src/paths.ts`**에 모아 두고, 화면에서는 함수로 만들어서 사용 (`paths.report(pId, aId)`) — 오타 방지. `router.tsx`에 두면 틀·화면이 `router.tsx`를 다시 가져오는 순환 import가 생겨서 분리함
- URL 파라미터 이름(`proposalId`, `attemptId`)은 백엔드 경로 변수와 맞추기 🔁

> 💬 **비판적으로 볼 점:** 확정 화면 피그마는 상단 단계 탭(개요 → RFP 분석 → … → 질의응답 준비) 구조라, 중간점검 이후 화면이 늘어나면 경로가 `/proposals/:id/rfp`, `/strategy`처럼 늘어남. 처음부터 `/proposals/:proposalId/...` 아래로 모아 두면 나중에 안 바꿔도 됨.

---

# 문서 7. 상태 관리 🟨

### 규칙
- 서버 데이터는 TanStack Query 캐시(문서 5-1)가 유일한 저장소. `useState`·Context로 복사하지 않음
- 전역 상태는 **현재 선택된 제안**, (나중에) **로그인 사용자** 정도만
- Redux·Zustand 등 추가 안 함 (필요해지면 합의)

### 세부
| 상태 | 어디에 둠 |
| --- | --- |
| 리포트·회차 비교 등 API 응답 | TanStack Query (`queries/` 훅) |
| 현재 제안 ID | URL 파라미터 (전역 상태 대신) |
| 선택된 행·열린 모달·입력 중인 값 | 해당 컴포넌트 `useState` |
| 로그인 사용자 (🟩) | React Context 하나 |

> 💬 **비판적으로 볼 점:** "현재 제안"을 전역 상태로 두면 URL과 따로 놀 수 있음. URL에 이미 `proposalId`가 있으니 **URL을 유일한 출처**로 쓰는 게 버그가 적음.

---

# 문서 8. 스타일·디자인 토큰 🟥

### 규칙
- 스타일 방식은 **CSS Modules** ✅
- 색·폰트·간격은 `src/styles/tokens.css` 한 곳에서만 정의, 화면에서 색 코드 직접 쓰기 금지
- 배지 색은 **`level`로만** 결정 (문구로 판단 금지) 🔁

### 세부
| 항목 | 정할 것 |
| --- | --- |
| 스타일 방식 | **CSS Modules** ✅ 확정 (`컴포넌트명.module.css`) |
| 폰트 | Noto Sans KR (400 / 500 / 700) — 피그마 기준 |
| 반응형 | ✅ **창 너비에 맞춰 줄어듦** (최소 360px). 기준 너비 2개: 1100px 이하 = 태블릿, 720px 이하 = 휴대폰. 피그마(1440)는 데스크톱 모양만 있음 |

피그마 확정 화면에서 읽은 색 (값은 피그마 기준, 이름은 제안)

CSS 변수 하나에는 값이 하나만 들어가므로, 배경과 글자를 **토큰 두 개**로 나눔 (`-bg`가 배경, 접미사 없는 쪽이 글자)

| 용도 | 배경 토큰 | 글자 토큰 |
| --- | --- | --- |
| 주요 버튼·선택 탭·링크 | `--color-primary` `#4B3BE0` | `--color-on-primary` `#FFFFFF` |
| GOOD 배지·완료 | `--color-success-bg` `#ECF9F0` | `--color-success` `#1C9957` |
| WARN 배지·보완 필요 | `--color-warning-bg` `#FFF2DB` | `--color-warning` `#D17305` |
| BAD 배지·근거 없음 | `--color-danger-bg` `#FEEBEB` | `--color-danger` `#CC2B2B` |
| 판단 보류·준비 중·선택 | `--color-neutral-bg` `#F3F4F6` | `--color-neutral` `#6B7380` |
| 본문 | — | `--color-text` `#121726` |
| 카드·표 테두리 | `--color-border` `#E5E8ED` | — |
| 콘텐츠 영역 배경 | `--color-bg` `#FBFBFC` | — |

- 그 외 피그마에서 읽은 색(보라 칩 `--color-primary-soft`, 설명 글자 `--color-text-sub` 등)과 전체 목록은 **`src/styles/tokens.css`가 기준**

| BadgeLevel | 토큰 |
| --- | --- |
| `GOOD` | success |
| `WARN` | warning |
| `BAD` | danger |
| `null` / 판단 보류 | neutral |

> 💬 **비판적으로 볼 점:**
> - **결정:** 둘 다 Tailwind를 안 써 봐서 CSS Modules로 감. 설치 없이 Vite 기본으로 되고, 파일별로 클래스 이름이 분리돼서 둘이 같은 이름을 써도 안 깨짐
> - **CSS Modules의 약점 = 간격·크기가 사람마다 달라지기 쉬움.** 그래서 색뿐 아니라 **간격·모서리·글자 크기도 토큰으로** 정하고, 화면 CSS에서 px 숫자를 직접 쓰지 않는 걸 규칙으로 함
> - 스타일 방식은 나중에 바꾸려면 모든 화면을 다시 써야 하므로 **최종발표까지 CSS Modules 유지**

| 규칙 | 내용 |
| --- | --- |
| 파일 | 컴포넌트와 같은 폴더에 `Badge.tsx` + `Badge.module.css` |
| 클래스 이름 | camelCase (`styles.cardHeader`) |
| 값 | 색·간격·모서리·글자 크기는 `var(--...)` 토큰만 사용 |
| 전역 CSS | `tokens.css`와 리셋 CSS만. 화면 스타일을 전역에 쓰지 않음 |
| 여러 클래스 조합 | 템플릿 문자열로 직접 (`${styles.badge} ${styles.warn}`), 라이브러리 추가 안 함 |

```css
/* src/styles/tokens.css — 간격·모서리·글자 크기 토큰 (✅ 이 값으로 시작, 피그마와 다른 곳만 수정) */
:root {
  --space-1: 4px;
  --space-2: 8px;
  --space-3: 12px;
  --space-4: 16px;
  --space-5: 24px;
  --radius-sm: 6px;
  --radius-md: 10px;
  --radius-lg: 14px;
  --font-sm: 12px;
  --font-md: 14px;
  --font-lg: 18px;
}
```

- 위 값은 그대로 두고, 피그마에만 있는 값을 추가함: 간격 `--space-0-5`(2px)·`--space-1-5`(6px)·`--space-2-5`(10px)·`--space-3-5`(14px)·`--space-4-5`(20px)·`--space-6`~`--space-8`, 글자 `--font-base`(13px)·`--font-title`(16px) 등, 모서리 `--radius-xl`(16px)·`--radius-pill`
- 테두리 굵기·포커스 선도 토큰(`--border-width`, `--focus-width`) 사용. 투명도·애니메이션 시간은 토큰으로 만들지 않음
- 새 토큰이 필요하면 화면 CSS에 숫자를 쓰지 말고 `tokens.css`에 추가 (공통 파일이라 별도 PR)
> - 피그마에 배지 색 계열이 이전 버전(Badge 컴포넌트)과 확정 화면(Chip)에서 조금씩 달랐음. **확정 화면 기준으로 통일**하자고 합의 필요

---

# 문서 9. 공통 컴포넌트 🟥 (담당: 인서)

### 규칙
- 아래 목록은 인서가 만들고 승민님이 가져다 씀
- **props 인터페이스를 먼저 공유 → 빈 껍데기라도 첫날 머지** → 승민님이 바로 import 가능하게
- 공통 컴포넌트는 API를 직접 부르지 않음 (데이터는 props로만). 주소를 읽거나 사용자·단계 목록을 조립하는 일은 `layouts/`·`pages/Rehearsal/`의 틀이 함
- 아직 연결 안 된 것: `내 제안 ⌄`의 제안 이름 목록(`useProposalsQuery`가 생기면), `+ 새 제안`(새 제안 화면이 생기면), 프로필의 `내 정보`·`로그아웃`(로그인이 생기면), 헤더의 제안 이름·발주처 줄(제안 정보 API가 생기면)

### 세부
| 컴포넌트 | props (안) | 쓰는 화면 | 우선순위 |
| --- | --- | --- | --- |
| `Layout` | `children`, `subtitle?`, `actions?`, `tabs?` | 전체 (헤더 + 콘텐츠 영역) | 🟥 |
| `StepTabs` | `current`, `steps`, `onLockedClick` | 제안 안 상단 단계 탭 | 🟨 |
| `SplitPane` | `left`, `children` | 단계 화면 (왼쪽 패널 + 오른쪽 영역) | 🟥 |
| `PaneBody` | `children`, `footer?` | 단계 화면 오른쪽 (본문 + 아래 버튼 줄) | 🟥 |
| `Badge` | `level: BadgeLevel \| null`, `text` | 리포트 카드·회차 비교·개요 | 🟥 |
| `Card` | `title?`, `actions?`, `children` | 전체 | 🟥 |
| `Button` | `variant: 'primary' \| 'outline' \| 'ghost'`, `children`, `disabled?`, `onClick` | 전체 | 🟥 |
| `Tabs` | `items`, `value`, `onChange` | 리포트/회차 비교 탭, RFP 서브탭 | 🟨 |
| `Table` | `columns`, `rows` | 회차 비교·평가 기준·문서 상태 | 🟨 |
| `Modal` | `open`, `title`, `onClose`, `children` | 처리 중·확인 창 | 🟨 |
| `Toast` | `message` (띄우고 지우는 시점은 쓰는 쪽에서) | 잠긴 탭 안내·업로드 실패·복사 완료 | 🟨 |
| `Menu` / `MenuItem` | `label`, `triggerClassName`, `children`, `align?` / `to?`, `onClick?`, `tone?`, `isSelected?`, `disabled?` | 내 제안 ⌄·프로필 ⌄·다운로드 ⌄ | 🟨 |
| `ProfileChip` | `name`, `role`, `email` | 헤더 프로필 (값은 `layouts/HeaderProfile`이 넘김) | 🟨 |
| `Loading` | `label?` | 전체 | 🟥 |
| `EmptyState` / `ErrorState` | `message`, `action?` | 전체 | 🟨 |

```ts
// components/Badge.tsx — level로만 색을 정하는 배지
import type { BadgeLevel } from '@/types/api';

interface BadgeProps {
  level: BadgeLevel | null;
  text: string;
}
```

> 💬 **비판적으로 볼 점:** 공통 컴포넌트가 늦으면 승민님 화면이 다 막힘. 완성도보다 **"props 확정 + 대충 보이는 버전"을 첫날**에 올리고 스타일은 나중에 다듬는 게 맞음. 반대로 너무 범용으로 만들려고 하면(옵션 10개짜리 Table 등) 시간이 새니까, **지금 화면에 필요한 만큼만**.

---

# 문서 10. 화면 상태 표시 규칙 🟨

### 규칙
- 로딩·빈 값·에러·null을 모든 화면에서 같은 방식으로 표시
- null은 0으로 바꾸지 않음

### 세부
| 상황 | 표시 |
| --- | --- |
| 처음 불러오는 중 (`isPending`) | `Loading` 컴포넌트 |
| 다시 받는 중 (`isFetching`, 데이터는 있음) | 화면 유지 + 작은 표시만 (전체 로딩으로 바꾸지 않음) |
| 저장·업로드 중 (`mutation.isPending`) | 버튼 비활성화 + 버튼 안 로딩 표시 (중복 클릭 방지) |
| API 실패 | `ErrorState` + 다시 시도 버튼 |
| 목록이 비어 있음 | `EmptyState` + 다음 할 일 안내 |
| 값이 `null` (측정 못 함) | `—` 표시 |
| 아직 없는 기능 | 회색 "준비 중" (모호한 표현·슬라이드 읽기 등) |
| 판단 보류 (`type=hold`) | 회색 처리, 고칠 점으로 세지 않음 🔁 |
| 추정값 (`estimated: true`) | 작게 "추정" 표시 🔁 |
| 회차 status `FAILED` | 실패 이유(`error.message`) 표시 🔁 |
| 비교할 회차가 1개뿐 | 회차 비교 화면에 "회차가 2개 이상이면 비교할 수 있어요" |

> 💬 **비판적으로 볼 점:** 회차 비교에서 자료 버전이 바뀐 경우("자료 변경" 구분선)도 상태 중 하나인데, 중간점검에서는 자료 버전이 항상 1일 가능성이 큼. 화면은 만들어 두되 시연 데이터로는 안 보일 수 있다는 걸 알고 있기.

---

# 문서 11. 문구·숫자 표기 🟨

### 규칙
- 프론트가 쓰는 문구는 **해요체** (피그마 톤)
- 서버가 보낸 문구(`text`, `tip`, `deltaText`, `badge.text`)는 **수정·재조합하지 않고 그대로** 🔁
- 숫자·날짜 변환은 `utils/format.ts` 함수만 사용

### 세부
| 대상 | 표기 | 함수 (안) |
| --- | --- | --- |
| 점수 | `3.9 / 5` (소수 1자리) | `formatScore` |
| 비율 | `68%` (0~1 → %) | `formatPercent` |
| 날짜 | `10월 26일` | `formatDate` |
| 영상 위치 | `04:12` (mm:ss), 구간은 `04:12–05:01` | `formatTime` |
| 영상 길이 | `9분 48초` | `formatDuration` |
| 변화량 | 서버 `deltaText` 그대로 | — 🔁 |
| 음수 기호 | 서버 문구 그대로 | 🔁 아래 참고 |

> 💬 **비판적으로 볼 점:**
> - 명세 DTO 예시엔 `"−13"`(유니코드 마이너스)인데 피그마엔 `"-5회"`(하이픈)가 섞여 있음. 프론트가 직접 고치면 서버와 또 어긋나니, **백엔드에 하나로 정해 달라고 요청** 🔁
> - 회차 비교의 "느려짐·개선" 같은 판정 문구도 서버 값(`change`)이므로 프론트가 만들지 않음 🔁

---

# 문서 12. Git·협업 규칙 🟥

### 규칙
- `develop`·`main` 직접 push 금지, 작업 브랜치 → **`develop`으로 PR**
- **모든 작업은 최신 `develop`에서 새 브랜치를 만들어서** 진행
- **머지가 끝나면 그 브랜치는 바로 삭제** (원격·로컬 둘 다)
- 브랜치·커밋 형식 통일
- 공통 영역 수정은 별도 PR로 먼저

### 세부
| 항목 | 규칙 |
| --- | --- |
| 브랜치 | ✅ 팀 방식 — 기능은 **`feature/기능명`** (`feature/compare-page`), 그 외 `fix/`, `chore/` + 내용 |
| 커밋 | ✅ 팀 방식 — **`종류(영역): 내용`**, 프론트 영역은 `fe` (`feat(fe): 회차 비교 표 추가`). PR 제목도 같은 형식 |
| 종류 | `feat` 기능 / `fix` 버그 / `refactor` 구조 변경 / `style` 스타일 / `chore` 설정 / `docs` 문서 |
| PR 크기 | 화면 하나 또는 기능 하나 단위 |
| 리뷰 | ✅ **공통 영역 PR만 필수 리뷰**(상대 승인 후 머지). 각자 화면 PR은 셀프 머지 후 공유 |
| 머지 방식 | ✅ 팀 방식 — 일반 **`Merge pull request`** (Squash·Rebase 안 함) |
| 머지 버튼 | 리뷰 승인 후 **PR 올린 사람**이 누름 |
| 팀 공통 규칙 | `docs/backend-convention.md`와 다르면 **그 문서가 우선**, 이 문서를 맞춰 수정 |
| 동기화 | 하루 최소 1번 `develop` 받아서 내 브랜치에 반영 |
| 브랜치 수명 | 브랜치 하나 = PR 하나. 머지된 브랜치는 다시 쓰지 않음 (이어서 할 일은 새 브랜치) |
| 머지 후 삭제 | PR 머지 화면의 **Delete branch** 버튼으로 원격 삭제 → 로컬도 삭제 (아래 명령) |
| 레포 위치 | ✅ 팀 레포 하나에 같이 (`frontend/`) |
| `.github/` 자동 검사 | 레포 설정을 따름. 프론트 검사 추가가 필요하면 Infra 담당에게 요청 🔁 |

작업 순서

```bash
git switch develop && git pull                      # 1. 최신 develop 받기
git switch -c feature/compare-page                  # 2. 새 브랜치 만들기
git add . && git commit -m "feat(fe): 회차 비교 표 추가"   # 3. 작업 후 커밋
git push -u origin feature/compare-page             # 4. 원격에 올리고 develop으로 PR
```

머지 후 정리

```bash
git switch develop && git pull                      # 머지된 develop 받기
git branch -d feature/compare-page                  # 로컬 브랜치 삭제
git fetch --prune                                   # 원격에서 지워진 브랜치 목록 정리
```

- 일반 머지라 `git branch -d`로 바로 지워짐. "not fully merged"가 뜨면 **아직 머지 안 된 커밋이 있다는 뜻** → `-D`로 강제 삭제하지 말고 PR 상태부터 확인
- 원격 브랜치를 버튼 대신 명령으로 지울 땐 `git push origin --delete feature/compare-page`
- GitHub 레포 설정의 **"Automatically delete head branches"**를 켜면 머지 시 원격 브랜치가 자동 삭제됨 → 레포 관리자에게 요청 🔁

> 💬 **비판적으로 볼 점:** 남은 기간이 짧아서 리뷰를 엄격하게 하면 서로 기다리는 시간이 생김. **공통 영역 PR만 필수 리뷰, 각자 화면 PR은 셀프 머지 후 공유** 정도가 현실적.

---

# 문서 13. 환경 변수·보안 🟥

### 규칙
- `.env`는 커밋하지 않고 `.env.example`만 커밋
- **`VITE_`로 시작하는 값은 빌드 결과에 그대로 들어가서 브라우저에서 보임** → API 키·비밀번호 절대 금지
- LLM·엔진 키는 백엔드에만 둠 🔁

### 세부
```bash
# .env.example — 실제 값은 각자 .env에
VITE_API_BASE_URL=http://localhost:8080
VITE_USE_MOCK=false
```

| 변수 | 용도 |
| --- | --- |
| `VITE_API_BASE_URL` | Spring 주소 (proxy 쓰면 비워 둘 수 있음) |
| `VITE_USE_MOCK` | `true`면 개발 서버(`pnpm dev`)에서 문서 API 대신 `src/mocks` 예시를 씀. 빌드 결과에는 들어가지 않음 |
| (추가 시) | 둘이 합의 후 `.env.example`에도 같이 추가 |

---

# 문서 14. 품질 체크 🟨

### 규칙
- PR 올리기 전에 타입 검사 + lint 통과
- 테스트 코드는 ✅ **중간점검까지 작성하지 않음**. 이후 `utils/format.ts`부터 추가

### 세부
| 체크 | 명령 (안) |
| --- | --- |
| 타입 검사 | `pnpm exec tsc --noEmit` |
| lint | `pnpm lint` (TanStack Query ESLint 규칙 포함) |
| 빌드 | `pnpm build` (머지 전 한 번) |

> 💬 **비판적으로 볼 점:** 테스트를 지금 넣으면 일정이 밀림. 대신 **계산 없는 화면**을 만드는 게 원칙(문서 4·11)이라 버그 범위가 줄어듦. 중간점검 이후에 `utils/format.ts` 같은 작은 함수부터 테스트 추가 추천.

---

# 문서 15. 담당·주고받을 것

| 담당 | 화면 | 상대에게 줄 것 | 상대에게 받을 것 |
| --- | --- | --- | --- |
| 승민 | 내 제안 목록(메인), 발표 리포트 | 리포트 화면에서 쓰는 공통 컴포넌트 요구사항 | `Layout`·`Badge`·`Card`·`Button`·`Loading` |
| 인서 | 개요(문서 업로드), 회차 비교, 공통 컴포넌트·레이아웃·토큰 | 공통 컴포넌트 props, `tokens.css` | 회차 데이터 구조 확정 (Attempt) 🔁 |
| 같이 | `types/api.ts`, `api/client.ts`, `router.tsx`, 셋업 | — | — |

---

# 확정 사항 목록 ✅

| # | 항목 | 확정 |
| --- | --- | --- |
| 1 | 패키지 매니저 | **pnpm 11** |
| 2 | Node 버전 | **26 LTS** |
| 3 | 서버 데이터 관리 | **TanStack Query v5** (문서 5-1) |
| 4 | 스타일 방식 | **CSS Modules** + `tokens.css` |
| 5 | 타입 작성 | 중간점검까지 **손으로** (🔁 Swagger 여부 보고 이후 재검토) |
| 6 | 메인 경로 | **`/proposals`** (`/` 접속 시 이동) |
| 7 | 반응형 | **창 너비에 맞춰 줄어듦** (최소 360px, 기준 1100px·720px) |
| 8 | 리뷰 | **공통 영역 PR만 필수 리뷰**, 화면 PR은 셀프 머지 후 공유 |
| 9 | 머지 방식 | 팀 방식 **일반 Merge pull request**, PR 대상은 `develop`, 승인 후 작성자가 머지, **머지 후 브랜치 삭제** |
| 10 | `.vscode` 설정 | **커밋 안 함** (레포가 무시) — 각자 사용자 설정 |
| 11 | `components/index.ts` | **공통 컴포넌트에만** 사용 |
| 12 | 토큰 값 | 문서 8의 값으로 시작, 피그마와 다른 곳만 수정 |
| 13 | Prettier | 문서 1 설정 그대로 |
| 14 | 테스트 | 중간점검까지 **안 씀** |

> 바꾸고 싶은 항목이 생기면 둘이 합의한 뒤 이 표와 해당 문서를 같이 수정

# 백엔드 문서에서 확인할 것 🔁

- API 경로·메서드·요청/응답 DTO 최종본 (특히 문서 업로드, 내 제안 목록)
- 에러 응답 형식
- 필드가 없을 때 항상 `null`로 오는지 (필드 자체가 빠지는지)
- 날짜 형식 (ISO 문자열 여부)
- 음수 기호(`−` / `-`) 통일
- CORS 설정 vs Vite proxy
- Swagger(springdoc) 사용 여부
- 레포 구조 (모노레포 / 분리)
- 응답 본문 없는 API(204) 여부, 업로드 API의 multipart 필드 이름
- 폴링 간격 권장값 (🟩)

# 첫날 체크리스트 (11/10 오전)

- [ ] 둘 다 `node -v`(26), `pnpm -v`(11) 메이저 버전 확인, Node는 26 최신 패치로 업데이트
- [ ] `pnpm create vite`로 `react-ts` 프로젝트 생성, `.nvmrc`·`packageManager` 필드 고정
- [ ] `git switch develop && git pull` 후 `chore/frontend-setup` 브랜치에서 `frontend/` 생성 (인서)
- [ ] "라이브러리 버전" 표에 실제 설치된 버전 숫자 기록
- [ ] ESLint·Prettier·`strict`·`@/` 별칭 설정 후 첫 커밋, 각자 VS Code 저장 시 정렬 켜기
- [ ] 폴더 구조 생성
- [ ] `types/api.ts`에 명세 DTO 타입 옮기기
- [ ] `api/client.ts`, `.env.example`
- [ ] `tokens.css` + `Layout`·`Badge`·`Card`·`Button`·`Loading` 빈 버전 머지
- [ ] `mocks/*.ts`에 명세 DTO 예시 + null 들어간 예시 저장
- [ ] TanStack Query 공식 문서 Quick Start·Important Defaults 같이 읽기
- [ ] `lib/queryClient.ts`, `api/queryKeys.ts`, `main.tsx` Provider·Devtools 설정 머지
- [ ] ESLint에 `@tanstack/eslint-plugin-query` 추가
- [ ] 갱신표(문서 5-1 세부 4)에 각자 mutation 한 줄씩 적기
- [ ] 간격·모서리·글자 크기 토큰 값 피그마 보고 확정
