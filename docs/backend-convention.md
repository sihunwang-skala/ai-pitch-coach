# 백엔드 컨벤션 (v0.2)

> 작성: 임승민 · 2026-11-09 · 대상: 백엔드 코드를 쓰는 사람 모두
> v0.2 (11/14): 엔티티 생성 이름 규칙, @Builder 예외, 응답 코드별 반환 방식 추가
> 목적: 중간점검(11/11)까지 둘이 동시에 개발해도 코드 모양이 같고, 서로 파일이 덜 겹치게 하기.
> 바꾸고 싶은 규칙이 있으면 이 문서를 고치는 PR로 제안해 주세요.

## 0. 먼저 같이 정할 것 (인서님 확인)

| # | 제안 | 다른 선택지 |
|---|---|---|
| 1 | 패키지는 **도메인(기능)별**로 나눈다 (1절) | 계층별(controller/service/repository 폴더) |
| 2 | 성공 응답은 **DTO를 그대로** 보내고, 실패만 공통 형식 `{code, message}` (4절) | 모든 응답을 `{success, data, error}`로 감싸기 |
| 3 | 엔티티에 **@Setter 금지**, 값 변경은 메서드로 (3절) | @Setter 허용 |
| 4 | Git은 **팀 합의 규칙**을 따름 (8절) | — (확정) |

---

## 1. 패키지 구조: 도메인별

```txt
com.captainq.coach
├─ BackendApplication.java
├─ global/                 여러 도메인이 같이 쓰는 것
│  ├─ config/              SwaggerConfig, JpaConfig, RestClientConfig, SchedulingConfig
│  ├─ exception/           ErrorCode, BusinessException, ErrorResponse, GlobalExceptionHandler
│  ├─ entity/              BaseTimeEntity (createdAt, updatedAt)
│  ├─ health/              배포 상태 확인
│  ├─ storage/             ObjectStorage (영상·timeline 파일: 로컬 폴더 / 배포 S3)
│  ├─ transaction/         AfterCommit (커밋 뒤에 할 일: 파일 지우기 등)
│  └─ usage/               DailyUsageLimiter (팀 전체 하루 한도: 분석·메시지 자동 추출·AI 코치)
├─ auth/                   로그인 (이메일 가입·로그인, 구글 간편 로그인, 로그인 쿠키)
├─ engine/                 분석 엔진 호출만 (EngineClient, 엔진 응답 DTO)
├─ proposal/               제안 + 내 제안 목록(메인)
├─ home/                   제안 홈 (준비 단계 ①~④)
├─ document/               자료 올리기 (RFP·제안서·발표 자료)
├─ script/                 발표 스크립트 (장마다 글, AI로 고치기)
├─ keymessage/             꼭 전달할 메시지
├─ attempt/                회차 + 분석 시작·가져오기 + 발표 리포트(ReportView)
├─ video/                  영상 올리기·보관 (presigned 주소)
├─ compare/                회차 비교(CompareView)
├─ coach/                  AI 코치 (화면 오른쪽 아래 대화창)
├─ qa/                     질의응답 연습 (내가 추가한 질문)
└─ live/                   녹화 중 실시간 받아쓰기 → 꼬리질문(Q&A) 서버 중계, 질의응답 리포트
```

도메인 폴더 안은 파일을 바로 두고, DTO만 `dto/` 하위 폴더에 모읍니다.

```txt
attempt/
├─ Attempt.java              엔티티
├─ AttemptStatus.java        enum
├─ AttemptRepository.java
├─ AttemptService.java
├─ AttemptController.java
└─ dto/
   ├─ AttemptImportRequest.java
   ├─ AttemptImportResponse.java
   └─ ReportView.java
```

**도메인별로 나누는 이유:** 화면 단위로 일을 나눴기 때문에, 각자 자기 폴더에서만 작업하면 같은 파일을 고칠 일이 적습니다. 계층별로 나누면 둘 다 `controller/`, `service/` 폴더를 동시에 건드립니다.

**담당**

| 폴더 | 담당 |
|---|---|
| `global/`, `engine/`, `proposal/`(내 제안 목록), `home/`(제안 홈), `attempt/`(분석·발표 리포트·계산 규칙), `video/`(영상), `keymessage/`(꼭 전달할 메시지), `coach/`(AI 코치), `qa/`(내 질문), `live/`(실시간 받아쓰기 → Q&A 중계·질의응답 리포트) | 승민 |
| `auth/`(로그인), `document/`(자료 올리기), `script/`(발표 스크립트), `compare/`(회차 비교), 직전 회차 찾기(`AttemptRepository`의 조회 메서드 + `PreviousAttemptFinder`) | 인서 |
| `global/health/`, 배포 설정 | 지원 |

**공용 파일 규칙:** `global/` 아래 파일, `engine/EngineClient.java`(둘 다 엔진을 부름), `Attempt.java`는 같이 씁니다. 고치기 전에 단톡에 한 줄 남기고, 작은 PR로 먼저 develop에 합칩니다.

## 2. 이름 규칙

| 종류 | 규칙 | 예 |
|---|---|---|
| 컨트롤러 / 서비스 / 저장소 | `도메인 + Controller/Service/Repository` | `AttemptController` |
| 요청 DTO | `~Request` | `AttemptImportRequest` |
| 작은 응답 DTO | `~Response` | `AttemptImportResponse` |
| 화면 하나를 채우는 응답 DTO | `~View` (명세 이름 그대로) | `ReportView`, `CompareView`, `QaReportView` |
| enum | 단수 명사, 값은 대문자 | `AttemptStatus.DONE` |
| 메서드 | 동사로 시작 | `importFromEngine()`, `findPreviousComparable()` |
| DB 테이블·칸 | 자동 변환에 맡김 (자바 `engineReportId` → DB `engine_report_id`) | 직접 이름 붙이지 않기 |

### 2-1. 메서드 이름: 동사로 동작을 구분

| 동사 | 쓰는 곳 | 뜻 / 돌려주는 것 | 예 |
|---|---|---|---|
| `get~` | 서비스 | **반드시 있어야 하는 것** 조회. 없으면 `BusinessException`(NOT_FOUND)을 던짐. **null을 돌려주지 않음** | `getReport(attemptId)`, `getProposal(id)` |
| `find~` | 서비스·저장소 | **없을 수도 있는 것** 조회. `Optional`(하나) 또는 빈 `List`(여러 개) | `findPreviousComparable(attempt)` |
| `get~s` / `find~s` | 서비스 | 목록은 복수형. 없으면 빈 리스트(null 금지) | `getProposals()`, `getAttempts(proposalId)` |
| `findBy~`, `existsBy~`, `countBy~` | 저장소(Spring Data JPA) | 메서드 이름 규칙대로 쿼리 생성. 저장소에는 `get`을 쓰지 않음 | `existsByEngineReportId(id)` |
| `create~` | 서비스 | 새로 만들어 저장 | `createProposal(request)` |
| `import~` | 서비스 | 엔진에서 받아와 저장 | `importFromEngine(proposalId, request)` |
| `update~` | 서비스 | 사용자가 입력한 정보 수정 | `updateTitle(id, request)` |
| 의미 있는 동사 | 엔티티 | 상태 변경 (setter 대신) | `markFailed()`, `markDone()` |
| `delete~` | 서비스 | 삭제 | `deleteAttempt(id)` |
| `fetch~` | `EngineClient`만 | **외부(엔진) 호출**. 이름만 보고 네트워크를 탄다는 걸 알 수 있게 | `fetchReport(engineReportId)`, `fetchReports()`, `fetchProjectTexts(engineProjectId)` |
| `calculate~` | 계산 규칙 클래스 | 숫자를 계산 | `calculateDelta(current, previous)` |
| `decide~` | 계산 규칙 클래스 | 상태·등급을 판정 | `decideSlideStatus(slide)`, `decideBadge(card)` |
| `is~`, `has~`, `can~` | 어디서나 | `boolean`을 돌려주는 메서드 | `isComparableWith(other)`, `hasProject()` |
| `from`, `of` | DTO 변환 | 재료가 하나면 `from`, 여럿이면 `of` | `ReportView.from(attempt)`, `CardView.of(key, value, delta)` |
| 만든 경로·시작 상태가 드러나는 이름 | 엔티티의 정적 생성 메서드 | 어떻게 만들어졌는지(경로)나 어떤 상태로 시작하는지 이름에 드러나게. 경로마다 정해진 값(enum 등)은 인자로 받지 않고 안에서 넣음 | `Document.uploaded(...)`, `Attempt.uploaded(...)`, `Attempt.recorded(...)`, `Attempt.imported(...)` |

- 엔티티 → DTO 변환은 **DTO 쪽 `from()`**에 둡니다. 서비스에 변환 코드를 길게 쓰지 않습니다.
- 컨트롤러 메서드 이름은 부르는 서비스 메서드와 같게 맞춥니다.

### 2-2. 변수·필드 이름

| 규칙 | 예 | 이유 |
|---|---|---|
| 변수·필드는 `camelCase`, 상수(`static final`)는 `UPPER_SNAKE_CASE`, enum 값도 `UPPER_SNAKE_CASE` | `attemptNo`, `MAX_PRIORITIES`, `AttemptStatus.DONE` | 자바 표준 |
| 줄임말 금지. 허용: `id`, `url`, `json`, `dto` | `proposal` (O), `pres`·`att` (X) | 남이 읽을 때 추측하지 않게 |
| 목록은 복수형, Map은 `값ByKey` | `attempts`, `findings`, `attemptsByProposalId` | 하나인지 여럿인지 이름에서 보이게 |
| **단위가 있는 숫자는 이름에 단위** | `durationSec`, `timeLimitSec`, `speechRateSpm`, `gazeRatio`(0~1) | 초인지 밀리초인지, %인지 0~1인지 헷갈리는 버그 방지 |
| 우리 id는 `Long ~Id`, **엔진 id는 `String engine~Id`** | `attemptId`, `engineReportId`, `engineProjectId` | 우리 DB id와 엔진 id를 섞어 쓰는 실수 방지 |
| **DTO·엔티티의 boolean 필드는 `is`를 붙이지 않음**. 지역 변수·메서드는 `is` 사용 가능 | 필드 `estimated`, `inTotal` / 메서드 `isComparableWith()` | 필드를 `isEstimated`로 쓰면 JSON 칸 이름이 `estimated`로 바뀌거나 `isEstimated`가 되는 등 도구마다 달라짐. 명세의 JSON 이름(`estimated`, `inTotal`)과 그대로 맞추기 |
| 엔진 JSON(`snake_case`)을 받는 DTO는 자바 이름을 `camelCase`로 쓰고 `@JsonProperty("project_id")`로 연결 | `@JsonProperty("project_id") String projectId` | 우리 코드 안에서는 이름 규칙을 하나로 |
| 테스트 메서드는 한국어 허용 | `가져오기_발표건이_다르면_409()` | 테스트는 "무엇을 확인하는지"가 이름에 드러나는 게 중요 |

- 서비스는 **인터페이스 + Impl로 나누지 않습니다.** 구현이 하나뿐이라 파일만 늘어납니다.
- **DTO는 `record`**로 만듭니다. getter·생성자·equals가 자동으로 생기고, 값이 바뀌지 않습니다.

```java
public record AttemptImportRequest(@NotBlank String engineReportId) {}
```

## 3. 엔티티 규칙

```java
@Entity
@Getter
@NoArgsConstructor(access = AccessLevel.PROTECTED)   // JPA용 기본 생성자만, 밖에서 new 못 하게
public class Attempt extends BaseTimeEntity {

    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)                // 연관관계는 항상 LAZY
    @JoinColumn(name = "proposal_id", nullable = false)
    private Proposal proposal;

    @Enumerated(EnumType.STRING)                     // enum은 항상 STRING
    @Column(nullable = false)
    private AttemptStatus status;

    // 생성은 정적 메서드로: 무엇이 필수인지 이름으로 드러나게
    public static Attempt imported(Proposal p, int attemptNo, String engineReportId, String reportJson) { ... }

    // 변경은 의미 있는 메서드로 (@Setter 금지)
    public void markFailed() { this.status = AttemptStatus.FAILED; }
}
```

| 규칙 | 이유 |
|---|---|
| `@Setter` 금지, 변경은 `markFailed()`처럼 이름 있는 메서드로 | 어디서 값이 바뀌는지 검색 한 번으로 찾을 수 있음 |
| `@ManyToOne(fetch = LAZY)` | 기본값(EAGER)은 필요 없는 테이블까지 매번 같이 읽음 |
| `@Enumerated(EnumType.STRING)` | 기본값(ORDINAL)은 숫자로 저장돼서 enum 순서를 바꾸면 데이터가 꼬임 |
| **컨트롤러에서 엔티티를 그대로 반환하지 않음.** 항상 DTO로 바꿔서 | 엔티티를 고치면 API 응답 모양까지 바뀌고, LAZY 연관관계에서 에러가 남 |
| `createdAt`, `updatedAt`은 `BaseTimeEntity`를 상속 | 모든 테이블에 같은 방식으로 |
| 측정 못 한 값은 `0`이 아니라 `null` (기본형 `double` 대신 `Double`) | 명세 규칙. 0과 "측정 못 함"은 다른 뜻 |
| 선택 칸이 많은 폼 입력 엔티티(Proposal)만 `private` 생성자에 `@Builder` 허용 | 칸이 많고 대부분 선택이라 정적 메서드 인자가 너무 길어짐 |

## 4. API 규칙

**주소**
- `/api`로 시작, 복수 명사, 소문자, 단어 사이는 `-` (예: `/api/proposals/{id}/attempts/import`)
- 주소는 노션 명세 3절이 기준입니다. 새 API를 만들면 명세에도 한 줄 추가합니다.

**응답**
- 성공: DTO를 그대로 보냅니다. 감싸지 않습니다 (`200` 조회, `201` 생성).
- JSON 칸 이름은 `camelCase`, 날짜는 `"2026-11-09T11:45:00"` 형식(자바 `LocalDateTime` 기본값)입니다.
- 값이 없으면 칸을 빼지 않고 `null`로 보냅니다. 프론트가 "칸이 없음"과 "값이 없음"을 구분하지 않아도 되게.
- `200`은 컨트롤러에서 DTO를 바로 반환하고, `201`·`204`처럼 상태 코드를 바꿀 때만 `ResponseEntity`를 씁니다.

**실패: 모든 에러는 같은 모양**

```json
{ "code": "REPORT_PROJECT_MISMATCH", "message": "다른 발표 건의 리포트예요" }
```

- 에러 종류는 `ErrorCode` enum 한 곳에 모읍니다. 새 에러가 필요하면 여기에 추가합니다.

```java
public enum ErrorCode {
    PROPOSAL_NOT_FOUND(HttpStatus.NOT_FOUND, "제안을 찾을 수 없어요"),
    ATTEMPT_NOT_FOUND(HttpStatus.NOT_FOUND, "회차를 찾을 수 없어요"),
    ATTEMPT_ALREADY_IMPORTED(HttpStatus.CONFLICT, "이미 가져온 리포트예요"),
    REPORT_PROJECT_MISMATCH(HttpStatus.CONFLICT, "다른 발표 건의 리포트예요"),
    REPORT_PROJECT_MISSING(HttpStatus.BAD_REQUEST, "엔진에서 발표 건을 고른 뒤 분석해 주세요"),
    UNSUPPORTED_SCHEMA(HttpStatus.UNPROCESSABLE_ENTITY, "지원하지 않는 리포트 형식이에요"),
    ENGINE_UNAVAILABLE(HttpStatus.BAD_GATEWAY, "분석 엔진에 연결할 수 없어요"),
    INVALID_INPUT(HttpStatus.BAD_REQUEST, "입력값을 확인해 주세요");
    // status, message 필드 + 생성자
}
```

- 서비스에서는 `throw new BusinessException(ErrorCode.ATTEMPT_NOT_FOUND);`만 하고, 응답 변환은 `GlobalExceptionHandler`(`@RestControllerAdvice`) 한 곳에서 합니다.
- 컨트롤러에서 try-catch로 에러를 직접 응답으로 만들지 않습니다.

**Swagger**
- 컨트롤러에 `@Tag(name = "회차")`, 메서드에 `@Operation(summary = "엔진 리포트 가져오기")`를 한국어로 답니다. 프론트가 Swagger 화면만 보고 쓸 수 있게.
- 주소: http://localhost:8080/swagger-ui.html

## 5. 서비스·트랜잭션

- 서비스 클래스에 `@Transactional(readOnly = true)`, 저장·수정하는 메서드에만 `@Transactional`을 다시 붙입니다.
- **엔진 호출은 트랜잭션 밖에서 먼저** 합니다. 엔진이 느리면 그동안 DB 연결을 붙잡고 있게 되기 때문입니다. (가져오기: 엔진에서 받기 → 검사 → 저장(트랜잭션))
- 계산 규칙(슬라이드 상태, 배지, 우선순위 Top 3)은 서비스 안에 길게 쓰지 말고 **계산만 하는 클래스**로 뺍니다 (예: `attempt/ReportAssembler`, `attempt/PriorityRule`). 테스트하기 쉽고 서로 덜 겹칩니다.
- **직전 회차**(비교 대상)는 같은 제안에서 `DONE`이고 `rubricVersion`이 같은 회차 중 바로 앞 회차입니다. 없으면 비교하지 않습니다(평가 기준이 바뀐 뒤 첫 회차 등). `attempt/PreviousAttemptFinder`, 단위 테스트 대상.
- 엔티티의 상태 변경 메서드는 **허용되는 현재 상태를 먼저 검사**하고, 아니면 `BusinessException`(예: `ATTEMPT_INVALID_STATUS`, 409)을 던집니다. 엔진 콜백이 중복·지연돼도 끝난 상태가 뒤집히지 않게.

## 6. 엔진 호출

- 엔진은 **`engine/EngineClient`를 통해서만** 부릅니다. 다른 곳에서 엔진 주소를 직접 쓰지 않습니다.
- 엔진 주소는 `application.yaml`의 `engine.base-url`에서 읽습니다. 코드에 `localhost:8000`을 쓰지 않습니다.
- 엔진이 꺼져 있거나 에러를 주면 `ENGINE_UNAVAILABLE`로 바꿔서 던집니다.
- report.json 원본은 `String`으로 받아 jsonb 칸에 그대로 저장하고, 필요한 값만 꺼내 씁니다.

## 7. 로그·보안

- `System.out.println` 대신 `@Slf4j`의 `log.info / warn / error`
- **report.json 전체, 전사문, 영상 경로를 로그에 찍지 않습니다.** 팀원 발표 내용이 들어 있습니다(보안 수칙). id 정도만 찍습니다.
- 비밀번호·키는 코드와 `application.yaml`에 쓰지 않고 `${환경변수:로컬기본값}`으로만 둡니다. 실제 영상·음성 파일은 커밋하지 않습니다.

## 8. Git

팀 합의 규칙(전체 공통)을 그대로 따릅니다.

| 브랜치 | 용도 | 병합 대상 |
| --- | --- | --- |
| `main` | 배포 가능한 안정 버전 | — |
| `develop` | 개발 기능 통합 | 릴리스 시 main |
| `feature/기능명` | develop에서 생성하여 기능 개발 | develop |
| `release/버전` | develop에서 생성하여 배포 준비 | main, develop |
| `hotfix/기능명` | main에서 생성하여 긴급 수정 | main, develop |

- 백엔드 브랜치 예: `feature/attempt-import`, `feature/report-view`, `feature/compare-api`
- 커밋: `종류(범위): 한국어 요약`
  - 종류: `feat`, `fix`, `refactor`, `test`, `docs`, `ci`, `chore`
  - 범위: `be`, `fe`, `ai`, `infra`, `common`
  - 예: `feat(be): 엔진 리포트 가져오기 API 구현`, `test(be): 개선 우선순위 계산 테스트 추가`, `chore(common): docker-compose에 PostgreSQL 추가`
- PR: base는 **`develop`**, 상대 한 명 확인 후 합치기. PR은 작게(기능 하나) 자주.
- 합치기 전에 내 브랜치에 develop을 먼저 합쳐 보고, 서버가 뜨는지 확인합니다.

## 9. 코드 스타일·테스트

- IntelliJ 기본 포맷터(들여쓰기 4칸). 커밋 전에 `⌥⌘L`(정렬), `⌃⌥O`(안 쓰는 import 정리)
- `import ...*` 처럼 한꺼번에 가져오기 대신 하나씩 import
- 테스트는 중간점검까지 **계산 규칙 클래스만** 단위 테스트를 씁니다 (배지·우선순위·직전 회차 찾기). 입력이 같으면 결과가 같아야 하는 부분이라 테스트 효과가 큽니다.

## 10. DB 스키마 바꾸기

- 표·칼럼·인덱스·제약이 바뀌면 엔티티와 같은 변경에 Flyway SQL(`backend/src/main/resources/db/migration/V{번호}__{설명}.sql`)을 포함합니다. Flyway가 먼저 적용되고 Hibernate는 `validate`로 매핑을 검사합니다. enum에 값을 더할 때는 PostgreSQL CHECK 제약도 함께 변경합니다.
- V5는 제안 삭제 후 정리 작업을 저장하는 `proposal_cleanup_task` 테이블을 만듭니다. V6는 빈 DB에 기존 Hibernate 관리 업무 테이블을 생성하고 기존 테이블은 보존합니다. **운영에는 V5와 V6를 이 순서로 적용합니다.**
  1. [제안 삭제 후 정리 작업 PR #256](https://github.com/Skala4FinalG3-1/Skala4FinalG3-1/pull/256)을 먼저 `develop`에 병합합니다. 그다음 V6 변경을 병합하고 후보 이미지 안에 `V5__proposal_cleanup_task.sql`과 `V6__create_presentation_tables.sql`이 모두 포함됐는지 확인합니다. V6만 먼저 적용하면 후속 배포의 V5는 이미 적용된 버전보다 낮아집니다.
  2. 운영과 같은 PostgreSQL 버전에 격리된 스키마 복제본을 준비합니다. 업무 스키마와 현재 Flyway 이력·체크섬을 포함합니다.
  3. 복제본에서 후보 이미지를 `SPRING_JPA_HIBERNATE_DDL_AUTO=validate`로 시작합니다. V5와 V6의 성공 이력, `proposal_cleanup_task`의 테이블·인덱스, 재시작을 확인합니다. 빈 DB에 같은 이미지로 만든 구조와 칼럼·PK·FK·UNIQUE·CHECK·인덱스를 대조하고 차이가 있으면 새 마이그레이션에서 보정합니다.
  4. 대조가 끝나면 운영 매니페스트의 기존 `update` 재정의를 제거하고 검증한 이미지를 배포합니다. 이전 이미지는 자체 기본값을 사용하고, 새 이미지는 Hibernate 스키마 검증을 사용합니다.
- 이미 머지된 마이그레이션 파일은 고치지 않습니다(Flyway가 체크섬으로 막음). 바꿀 게 있으면 다음 번호로 새 파일.
- 마이그레이션은 Testcontainers 시험(임시 PostgreSQL, Docker 필요)으로 옛 DB·새 DB·다시 켜기를 확인합니다 (`AttemptFailReasonMigrationTest`).
