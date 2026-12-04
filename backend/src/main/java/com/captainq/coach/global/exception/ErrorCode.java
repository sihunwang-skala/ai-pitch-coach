package com.captainq.coach.global.exception;

import lombok.Getter;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;

@Getter
@RequiredArgsConstructor
public enum ErrorCode {
    PROPOSAL_NOT_FOUND(HttpStatus.NOT_FOUND, "제안을 찾을 수 없어요"),
    PROPOSAL_ANALYZING(HttpStatus.CONFLICT, "분석 중인 회차가 있어 지금 지울 수 없어요. 분석이 끝난 뒤 다시 시도해 주세요"),
    DOCUMENT_NOT_FOUND(HttpStatus.NOT_FOUND, "문서를 찾을 수 없어요"),
    DOCUMENT_INVALID_FORMAT(HttpStatus.BAD_REQUEST, "올릴 수 없는 파일 형식이에요"),
    DOCUMENT_PROCESSING_BUSY(HttpStatus.TOO_MANY_REQUESTS, "다른 문서를 처리하고 있어요. 잠시 뒤에 다시 시도해 주세요"),
    DOCUMENT_BROKEN(HttpStatus.BAD_REQUEST, "파일을 열지 못했어요. 망가졌거나 암호가 걸린 파일이 아닌지 확인해 주세요"),
    DOCUMENT_UPLOAD_FAILED(HttpStatus.INTERNAL_SERVER_ERROR, "파일을 저장하지 못했어요"),
    DOCUMENT_READ_FAILED(HttpStatus.INTERNAL_SERVER_ERROR, "파일을 읽지 못했어요"),
    // 업로드 완료를 불렀는데 저장소(S3)에 파일이 없음 — 브라우저의 PUT이 실패했거나 아직 안 끝남. 다시 올리면 됨
    DOCUMENT_UPLOAD_INCOMPLETE(HttpStatus.CONFLICT, "파일이 끝까지 올라가지 않았어요. 다시 올려 주세요"),
    DOCUMENT_TEXT_UNREADABLE(HttpStatus.UNPROCESSABLE_ENTITY, "파일에서 글자를 읽지 못했어요. 스캔한 PDF나 깨진 파일이 아닌지 확인해 주세요"),
    // 엔진에 발표 자료·스크립트가 없음: 안 올렸거나, 올린 파일을 엔진이 읽지 못함(망가진 파일·글꼴이 깨진 PDF)
    KEY_MESSAGE_NEEDS_SLIDES(HttpStatus.CONFLICT, // 이름은 그대로 두고(화면이 이 코드로 나눔) 문구만 넓힘: 제안서만 있어도 뽑음 (엔진 #131)
            "메시지를 뽑을 자료가 없어요. 발표 자료·스크립트·제안서 중 하나를 먼저 올려 주세요 (RFP만으로는 뽑을 수 없어요)"),
    KEY_MESSAGE_SOURCE_TOO_LONG(HttpStatus.CONTENT_TOO_LARGE,
            "자료가 길어서 메시지를 뽑지 못했어요. 슬라이드·대본·제안서를 줄여서 다시 올려 주세요"),
    SCRIPT_SLIDE_NOT_FOUND(HttpStatus.NOT_FOUND, "스크립트에서 그 장을 찾을 수 없어요"),
    // 문장별 사전 코칭 (W3 C9, W-B8). 메시지 ID가 이 제안의 지금 메시지가 아님(지운 메시지·다른 제안 메시지·엔진에 아직 없음)
    COACHING_MESSAGE_NOT_FOUND(HttpStatus.NOT_FOUND, "그 메시지를 찾을 수 없어요. 메시지 목록을 다시 불러와 주세요"),
    // 고를 때 본 판본과 지금 자료·대본이 다름 (C9 "자료나 대본이 바뀌면 409와 새로 선택하라는 안내") — 화면은 이 문구 그대로
    QA_QUESTIONS_CHANGED(HttpStatus.CONFLICT, "다른 곳에서 질문 목록을 바꿨어요. 최신 목록을 확인한 뒤 다시 저장해 주세요"),
    COACHING_PLAN_STALE(HttpStatus.CONFLICT, "자료나 대본이 바뀌었어요. 추천을 다시 보고 새로 골라 주세요"),
    // AI로 고치기 (엔진 POST /api/projects/{id}/script/rewrite). 엔진 403·503·연결 실패·주소 없음(엔진 배포 전) 모두 "잠시 뒤 다시"
    SCRIPT_REWRITE_UNAVAILABLE(HttpStatus.SERVICE_UNAVAILABLE, "AI가 지금 스크립트를 고치지 못했어요. 잠시 뒤 다시 시도해 주세요"),
    // 엔진이 한 번 다시 고쳐도 근거(자료·지금 글)에 없는 숫자가 남음 → 고친 글을 버림 (숫자를 지어낸 글을 화면에 넣지 않게)
    SCRIPT_REWRITE_UNVERIFIED_NUMBER(HttpStatus.SERVICE_UNAVAILABLE,
            "AI가 자료에 없는 숫자를 넣어서 고친 글을 쓰지 않았어요. 다시 시도해 주세요"),
    // 엔진이 한 번 다시 고쳐도 지금 글의 [동작] 표시·끊어 읽기(/ · //)가 빠짐 → 리허설 동작 판정이 없어지지 않게 버림
    SCRIPT_REWRITE_MISSING_MARKS(HttpStatus.SERVICE_UNAVAILABLE,
            "AI가 동작·끊어 읽기 표시를 빠뜨려서 고친 글을 쓰지 않았어요. 다시 시도해 주세요"),
    // 엔진이 한 번 다시 고쳐도 숫자의 조건·뜻이 바뀜(changed_conditions, W3 C7) → 고친 글을 버림. 문구는 C7 그대로
    SCRIPT_REWRITE_CHANGED_MEANING(HttpStatus.SERVICE_UNAVAILABLE,
            "AI 수정안이 숫자의 조건이나 뜻(예: 기준 → 달성, 이상 → 미만)을 바꿔서 쓰지 않았어요. 다시 시도해 주세요."),
    SCRIPT_REWRITE_EMPTY(HttpStatus.BAD_REQUEST, "고칠 글이 없어요. 글을 먼저 쓰거나 '이 장 다시 쓰기'를 눌러 주세요"),
    // 엔진 400: 엔진이 요청을 받지 않음(글 길이·빈 글·mode 확인에 걸림). "잠시 뒤 다시"로는 안 풀려서 따로 (#267 은주 재리뷰)
    SCRIPT_REWRITE_REJECTED(HttpStatus.BAD_REQUEST, "AI가 이 장의 글을 고칠 수 없어요. 글이 비었거나 너무 길지 않은지 확인해 주세요"),
    SCRIPT_REWRITE_TOO_LONG(HttpStatus.CONTENT_TOO_LARGE, "스크립트가 AI가 한 번에 읽을 수 있는 길이를 넘었어요. 글을 줄여 주세요"),
    // 발표 대본 올리기 (12/3): 장을 나눌 발표 자료가 없음 · 읽을 수 없는 형식 · 글이 없음
    SCRIPT_SOURCE_CHANGED(HttpStatus.CONFLICT, "발표 자료가 바뀌었어요. 화면을 새로 열고 다시 저장해 주세요"),
    SCRIPT_SLIDES_NOT_READY(HttpStatus.CONFLICT, "발표 자료의 장을 아직 준비하지 못했어요. 자료를 확인한 뒤 대본을 다시 올려 주세요"),
    SCRIPT_IMPORT_NO_SLIDES(HttpStatus.CONFLICT, "발표 자료(PPT·PDF)를 먼저 올려 주세요. 대본을 장마다 나눠 넣으려면 장 수가 필요해요"),
    SCRIPT_IMPORT_UNSUPPORTED(HttpStatus.BAD_REQUEST, "발표 대본은 txt · docx · pdf 파일만 올릴 수 있어요"),
    SCRIPT_IMPORT_EMPTY(HttpStatus.BAD_REQUEST, "대본 파일에서 글을 찾지 못했어요. 글자가 들어 있는 파일인지 확인해 주세요"),
    // 문서 크기 한도는 종류마다 다름. 숫자는 DocumentStorage.MAX_TEXT_DOCUMENT_BYTES · MAX_SLIDES_BYTES · 프론트 MAX_DOCUMENT_MB와 같이 바꾸기
    TEXT_DOCUMENT_TOO_LARGE(HttpStatus.CONTENT_TOO_LARGE, "파일이 너무 커요. RFP·제안서는 300MB까지 올릴 수 있어요"), // 엔진 글 뽑기 한도(320MB)보다 작게
    SLIDES_TOO_LARGE(HttpStatus.CONTENT_TOO_LARGE, "파일이 너무 커요. 발표 자료는 300MB까지 올릴 수 있어요"),
    // 백엔드로 바로 보내는 multipart(예전 문서 올리기·분석 시작의 timeline)가 application.yaml 한도(50MB)를 넘음.
    // 문서 올리기 한도(300MB)와 숫자가 달라서 문서 크기 오류와 따로 둠 (화면의 문서 올리기는 S3로 바로 가서 여기 안 걸림)
    UPLOAD_SIZE_MISMATCH(HttpStatus.PAYLOAD_TOO_LARGE, "발급된 업로드 용량을 초과했어요"),
    MULTIPART_UPLOAD_BUSY(HttpStatus.TOO_MANY_REQUESTS, "다른 업로드를 받고 있어요. 잠시 뒤에 다시 시도해 주세요"),
    MULTIPART_TOO_LARGE(HttpStatus.CONTENT_TOO_LARGE, "보낸 파일이 너무 커요. 서버로 바로 보내는 파일은 50MB까지예요"),
    // 로그인 (12/2). 문구는 프론트가 그대로 보여 줌
    UNAUTHORIZED(HttpStatus.UNAUTHORIZED, "로그인이 필요해요"),
    LOGIN_ATTEMPTS_LIMIT(HttpStatus.TOO_MANY_REQUESTS, "로그인 시도가 많아요. 잠시 뒤 다시 시도해 주세요"),
    INVALID_CREDENTIALS(HttpStatus.UNAUTHORIZED, "이메일 또는 비밀번호가 맞지 않아요"),
    EMAIL_ALREADY_EXISTS(HttpStatus.CONFLICT, "이미 가입한 이메일이에요"),
    FORBIDDEN_ORIGIN(HttpStatus.FORBIDDEN, "허용되지 않은 곳에서 온 요청이에요"), // CSRF 막기 (OriginCheckFilter)
    LOGIN_RATE_LIMIT(HttpStatus.TOO_MANY_REQUESTS, "잠시 뒤 다시 로그인해 주세요"),
    DOCUMENT_UPLOAD_LIMIT(HttpStatus.TOO_MANY_REQUESTS, "문서 업로드 예약 한도에 도달했어요"),
    SIGNUP_DISABLED(HttpStatus.FORBIDDEN, "지금은 새로 가입할 수 없어요"), // 운영에서 가입을 꺼 둠 (auth.signup-enabled)
    // 계정 설정 (QA 피드백 16번). 비밀번호 확인 실패는 401이 아니라 400 — 프론트가 401을 '로그인이 끝남'으로 읽지 않게
    PASSWORD_MISMATCH(HttpStatus.BAD_REQUEST, "비밀번호가 맞지 않아요"),
    PASSWORD_NOT_SET(HttpStatus.CONFLICT, "구글로 가입한 계정은 비밀번호를 바꿀 수 없어요"),
    ACCOUNT_ANALYZING(HttpStatus.CONFLICT, "분석 중인 회차가 있어 지금 탈퇴할 수 없어요. 분석이 끝난 뒤 다시 시도해 주세요"),
    INVALID_INPUT(HttpStatus.BAD_REQUEST, "입력값을 확인해 주세요"),
    INTERNAL_ERROR(HttpStatus.INTERNAL_SERVER_ERROR, "잠시 후 다시 시도해 주세요"),
    ATTEMPT_NOT_FOUND(HttpStatus.NOT_FOUND, "회차를 찾을 수 없어요"),
    REPORT_NOT_READY(HttpStatus.CONFLICT, "아직 분석 중이에요. 잠시 후 다시 확인해 주세요"),
    ATTEMPT_ANALYSIS_FAILED(HttpStatus.CONFLICT, "분석에 실패한 회차예요. 영상을 다시 올려 주세요"),
    ATTEMPT_INVALID_STATUS(HttpStatus.CONFLICT, "지금 상태에서는 할 수 없는 작업이에요"),
    // 분석 시작의 접수 확정이 늦음: 잡아 둔 시간(5분)이 지났거나 다른 요청이 넘겨받음/먼저 시작함 (#139 지원 님).
    // 영상은 이미 올라가 있어서 회차를 지우지 말고 같은 회차·영상으로 분석 시작만 다시 → 같은 멱등 키라 엔진은 처음 작업을 돌려줌
    // 다른 409(ATTEMPT_INVALID_STATUS)와 화면에서 구분하려고 따로 둠
    ANALYSIS_START_RETRY(HttpStatus.CONFLICT, "분석 시작이 늦어졌어요. 같은 영상으로 다시 시작해 주세요"),
    ATTEMPT_ALREADY_IMPORTED(HttpStatus.CONFLICT, "이미 가져온 리포트예요"),
    ATTEMPT_IMPORT_CONFLICT(HttpStatus.CONFLICT, "다른 가져오기와 겹쳤어요. 다시 시도해 주세요"),
    ATTEMPT_CREATE_CONFLICT(HttpStatus.CONFLICT, "다른 요청과 겹쳤어요. 다시 시도해 주세요"),
    ANALYSIS_QUEUE_FULL(HttpStatus.TOO_MANY_REQUESTS, "지금 분석이 밀려 있어요. 잠시 뒤에 다시 시도해 주세요"),
    // 하루 한도 (팀 전체, 한국 시간 자정에 다시 채워짐). "잠시 뒤 다시"와 화면에서 구분하려고 코드를 나눔
    ANALYSIS_DAILY_LIMIT(HttpStatus.TOO_MANY_REQUESTS, "오늘 쓸 수 있는 영상 분석 횟수를 다 썼어요. 내일 다시 시도해 주세요"),
    KEY_MESSAGE_DAILY_LIMIT(HttpStatus.TOO_MANY_REQUESTS, "오늘 쓸 수 있는 메시지 자동 추출 횟수를 다 썼어요. 내일 다시 시도해 주세요"),
    COACH_DAILY_LIMIT(HttpStatus.TOO_MANY_REQUESTS, "오늘 쓸 수 있는 AI 코치 질문 횟수를 다 썼어요. 내일 다시 물어봐 주세요"),
    SCRIPT_REWRITE_DAILY_LIMIT(HttpStatus.TOO_MANY_REQUESTS, "오늘 쓸 수 있는 AI로 고치기 횟수를 다 썼어요. 내일 다시 시도해 주세요"),
    REPORT_NOT_DONE(HttpStatus.CONFLICT, "분석이 끝난 리포트만 가져올 수 있어요"),
    ENGINE_PROJECT_NOT_LINKED(HttpStatus.CONFLICT, "이 제안은 아직 엔진 발표 건에 연결되지 않았어요"),
    REPORT_ID_MISMATCH(HttpStatus.CONFLICT, "요청한 리포트와 응답의 ID가 달라요"),
    REPORT_PROJECT_MISMATCH(HttpStatus.CONFLICT, "다른 발표 건의 리포트예요"),
    UNSUPPORTED_SCHEMA(HttpStatus.UNPROCESSABLE_ENTITY, "지원하지 않는 리포트 형식이에요"),
    REPORT_CURSOR_INVALID(HttpStatus.BAD_REQUEST, "목록 위치가 만료됐어요. 첫 페이지부터 다시 조회해 주세요"),
    ENGINE_REPORT_TOO_LARGE(HttpStatus.BAD_GATEWAY, "엔진 리포트가 조회할 수 있는 크기 한도를 넘었어요"),
    ENGINE_REPORT_NOT_FOUND(HttpStatus.NOT_FOUND, "엔진에서 리포트를 찾을 수 없어요"),
    COACH_UNAVAILABLE(HttpStatus.SERVICE_UNAVAILABLE, "AI 코치가 지금 답하지 못했어요. 잠시 뒤 다시 물어봐 주세요"),
    COACH_INPUT_TOO_LONG(HttpStatus.CONTENT_TOO_LARGE, "리포트와 질문이 AI가 한 번에 읽을 수 있는 길이를 넘었어요. 질문을 줄여 주세요"),
    NOT_FOUND(HttpStatus.NOT_FOUND, "요청한 주소를 찾을 수 없어요"),
    METHOD_NOT_ALLOWED(HttpStatus.METHOD_NOT_ALLOWED, "지원하지 않는 요청 방식이에요"),
    ENGINE_UNAVAILABLE(HttpStatus.BAD_GATEWAY, "분석 엔진에 연결할 수 없어요"),
    ENGINE_BUSY(HttpStatus.SERVICE_UNAVAILABLE, "분석 엔진이 다른 분석을 하고 있어요. 잠시 뒤 다시 시도해 주세요"),
    // 엔진 AI가 2분 안에 답을 못 줌. 엔진은 끝까지 만들고 있어서 하루 한도에서 돌려주지 않음 (#139 인서 님 2)
    ENGINE_TIMEOUT(HttpStatus.GATEWAY_TIMEOUT, "AI가 답을 만드는 데 오래 걸려 기다리지 못했어요. 잠시 뒤 다시 시도해 주세요"),
    // 실시간 받아쓰기 (Q&A 연동)
    EXTERNAL_AI_CONSENT_REQUIRED(HttpStatus.BAD_REQUEST, "이 작업에 외부 AI 처리를 허용해 주세요"),
    QA_ACCOUNT_LIMIT(HttpStatus.TOO_MANY_REQUESTS, "계정의 질의응답 발표 한도에 도달했어요. 잠시 뒤에 다시 시도해 주세요"),
    LIVE_SESSION_LIMIT(HttpStatus.TOO_MANY_REQUESTS, "실시간 받아쓰기 사용 한도에 도달했어요. 녹화만 하거나 잠시 뒤에 시도해 주세요"),
    LIVE_SESSION_NOT_FOUND(HttpStatus.NOT_FOUND, "실시간 받아쓰기를 찾을 수 없어요"),
    LIVE_SESSION_ENDED(HttpStatus.CONFLICT, "이미 끝난 실시간 받아쓰기예요"),
    // 질의응답 음성 접속권 (Q&A 서버)
    QA_UNAVAILABLE(HttpStatus.SERVICE_UNAVAILABLE, "질의응답 서버에 연결할 수 없어요. 잠시 뒤 다시 시도해 주세요"),
    QA_TALK_NOT_READY(HttpStatus.CONFLICT, "발표 리허설을 한 번 하고, 분석이 끝나거나 발표 대본이 있어야 질의응답을 시작할 수 있어요"),
    // #272부터 Q&A가 제안서 없이도 시작해서 백엔드는 안 던짐. 화면 안내(qa.ts·연습 화면)가 이 이름을 봐서 남겨 둠
    QA_NEEDS_PROPOSAL(HttpStatus.CONFLICT, "질의응답에는 제안서가 필요해요. 자료 올리기에서 제안서를 올려 주세요"),
    QA_REPORT_NOT_FOUND(HttpStatus.NOT_FOUND, "그 질의응답 연습의 리포트를 찾을 수 없어요"),
    QA_TALK_CHANGED(HttpStatus.CONFLICT, "발표가 바뀌었어요. 새 질의응답 리포트를 열고 다시 시도해 주세요"),
    QA_TALK_GONE(HttpStatus.CONFLICT, "질의응답 서버가 다시 켜져 이 연습을 잊었어요. 질의응답 연습을 한 번 더 시작하면 다음 연습 질문을 고를 수 있어요"),
    LIVE_AUDIO_TOO_LARGE(HttpStatus.CONTENT_TOO_LARGE, "음성 조각은 최대 34초까지 보낼 수 있어요"),
    LIVE_AUDIO_INVALID(HttpStatus.BAD_REQUEST, "음성 조각 모양이 맞지 않아요 (16kHz 모노 PCM16, 0.2~34초)"),
    VIDEO_NOT_FOUND(HttpStatus.NOT_FOUND, "영상을 찾을 수 없어요"),
    VIDEO_INVALID_FORMAT(HttpStatus.BAD_REQUEST, "올릴 수 없는 영상 형식이에요 (mp4, webm, mov)"),
    VIDEO_TOO_LARGE(HttpStatus.CONTENT_TOO_LARGE, "영상은 3GB까지 올릴 수 있어요"),
    VIDEO_UPLOAD_LIMIT(HttpStatus.TOO_MANY_REQUESTS, "영상 업로드가 진행 중이에요. 기존 업로드를 마치거나 잠시 후 다시 시도해 주세요"),
    VIDEO_UPLOAD_INCOMPLETE(HttpStatus.CONFLICT, "영상이 끝까지 올라가지 않았어요. 다시 올려 주세요"),
    VIDEO_NOT_UPLOADED(HttpStatus.CONFLICT, "아직 올리기가 끝나지 않은 영상이에요"),

    // 부분 연습 (이 문장 다시 말하기, W-B5 C6)
    PRACTICE_NOT_FOUND(HttpStatus.NOT_FOUND, "부분 연습을 찾을 수 없어요"),
    PRACTICE_MESSAGE_NOT_FOUND(HttpStatus.NOT_FOUND, "이 회차 리포트에 없는 메시지예요"),
    PRACTICE_AUDIO_INVALID(HttpStatus.BAD_REQUEST, "올릴 수 없는 녹음이에요 (webm, ogg, mp4, wav · 10MB까지)"),
    PRACTICE_AUDIO_NOT_UPLOADED(HttpStatus.CONFLICT, "녹음이 아직 다 올라가지 않았어요. 다시 올려 주세요"),
    PRACTICE_LIMIT(HttpStatus.CONFLICT, "이 메시지의 부분 연습은 세 번까지 할 수 있어요"),
    PRACTICE_TRY_LIMIT(HttpStatus.CONFLICT, "이 문장은 이 회차에서 더 연습할 수 없어요. 새 리허설 회차에서 다시 연습해 주세요"),
    // 엔진 보관함(/internal/engine-archive, #198) — 엔진만 부르는 내부 주소라 문장은 짧게
    ENGINE_ARCHIVE_FORBIDDEN(HttpStatus.FORBIDDEN, "보관함 토큰이 없거나 맞지 않아요"),
    ENGINE_ARCHIVE_TOO_LARGE(HttpStatus.CONTENT_TOO_LARGE, "보관할 파일 크기가 0이거나 한도를 넘었어요"),
    STORAGE_OBJECT_NOT_FOUND(HttpStatus.NOT_FOUND, "파일을 찾을 수 없어요"),
    STORAGE_UNAVAILABLE(HttpStatus.BAD_GATEWAY, "파일 저장소에 연결할 수 없어요");

    private final HttpStatus status;
    private final String message;
}
