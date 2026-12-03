// pages/Qa/QaStartPage.tsx — 질의응답 연습 · 시작 전 (피그마 v4 '질의응답 연습 — 시작 전')
// 위: 진행 방법 세 단계 / 아래: 내가 추가한 질문 (입력 줄 + 목록) / 맨 아래 오른쪽: 연습하러 가기
// AI가 만든 질문 목록은 보여 주지 않음 — 미리 보면 외워서 답하게 됨 (11/24)
// 제안서가 없으면 연습하러 가기 대신 안내 + 자료 올리기 버튼 (시작해도 접속권 API가 409 QA_NEEDS_PROPOSAL로 막음)
import { useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { PageHero } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import { getProposalNotice, getProposalReadingNotice } from '@/pages/Documents/documentRows';
import { useRequirementContext } from '@/pages/Documents/useRequirementContext';
import { useAttemptsQuery } from '@/queries/attempts';
import { useDocumentsQuery } from '@/queries/documents';
import { useMyQuestionsQuery, useSaveMyQuestionsMutation } from '@/queries/myQuestions';
import { useProposalQuery } from '@/queries/proposals';
import type { MyQuestion } from '@/types/api';
import { parseId } from '@/utils/params';
import { QaLocked } from './components/QaLocked';
import { QaStartSkeleton, QuestionRowsSkeleton } from './components/QaStartSkeleton';
import styles from './QaStartPage.module.css';
import {
  MAX_QUESTION_LENGTH,
  MAX_QUESTIONS,
  withAdded,
  withEdited,
  withRemoved,
} from './myQuestionList';
import { EVALUATORS, getPracticeMin, getShortName } from './qaConfig';
import { isQaLocked } from './qaLock';

// 진행 방법 — 화면에 보이는 순서 그대로
const STEPS = [
  { title: '연습 시작하기를 눌러요', text: '3초 뒤 AI 평가위원이 첫 질문을 해요' },
  { title: '질문이 끝나면 바로 답해요', text: '버튼 없이 곧바로 녹음이 시작돼요' },
  { title: '다 말하면 답변 끝내기', text: '꼬리질문이나 다음 질문으로 넘어가요' },
];

// 평가위원 이름에서 '평가위원'을 뗀 짧은 이름 (보안 · 기술 · 사업 · 가격)
const EVALUATOR_NAMES = EVALUATORS.map(getShortName).join(' · ');

export function QaStartPage() {
  const params = useParams();
  const proposalId = parseId(params.proposalId);
  if (proposalId === null) return <NotFoundPage />;
  return <QaStart key={proposalId} proposalId={proposalId} />;
}

function QaStart({ proposalId }: { proposalId: number }) {
  const navigate = useNavigate();
  const myQuestions = useMyQuestionsQuery(proposalId); // 서버에 저장된 목록
  const save = useSaveMyQuestionsMutation(proposalId); // 목록을 통째로 저장
  const questions = myQuestions.data ?? []; // 받기 전에는 빈 목록
  const isFull = questions.length >= MAX_QUESTIONS;
  const proposalQuery = useProposalQuery(proposalId);
  const proposal = proposalQuery.data;
  const attempts = useAttemptsQuery(proposalId); // 끝낸 발표가 있는지 보려고 받음 (잠김 판단)
  const documents = useDocumentsQuery(proposalId); // 제안서를 올렸는지 보려고 받음
  // 제안서가 없을 때 안내. 목록을 받는 중이거나 못 받았으면 막지 않음 (서버 409 안내는 Q&A #272부터 안 오지만 안전망으로 남겨 둠)
  const requirement = useRequirementContext(proposalId); // 제안 전략마다 필수 자료가 다름 (12/3)
  const proposalNotice =
    documents.data === undefined || requirement.isPending
      ? null
      : getProposalNotice(documents.data, requirement.context);
  // 제안서를 읽는 중이면 막지는 않고 알려만 줌
  const readingNotice =
    documents.data === undefined ? null : getProposalReadingNotice(documents.data);
  const practiceMin = getPracticeMin(proposal?.qaMinutes); // 제안에 정한 질의응답 시간
  const [draft, setDraft] = useState(''); // 새 질문 입력 칸에 적은 글
  const [editingId, setEditingId] = useState<number | null>(null); // 지금 고치는 질문 (없으면 null)
  const [editText, setEditText] = useState(''); // 고치는 중인 글
  // 한 줄을 고치는 중인지. 고치는 동안에는 질문 추가와 다른 줄의 수정·삭제를 꺼 둠
  // (저장할 때마다 서버가 id를 새로 매겨서, 그때 다른 줄을 저장하면 고치던 칸과 적던 글이 사라짐)
  const isEditing = editingId !== null && questions.some((question) => question.id === editingId);
  const canSave = myQuestions.isSuccess && !save.isPending;
  const expectedIds = questions.map((question) => question.id);

  // 새 질문 추가 (입력 칸에서 Enter를 누르거나 '질문 추가'를 눌렀을 때)
  function handleAdd() {
    const text = draft.trim();
    if (!canSave || text === '' || isFull || isEditing) return;
    save.mutate(
      { expectedIds, questions: withAdded(questions, text) },
      { onSuccess: () => setDraft('') },
    );
  }

  // 새 질문 입력 칸의 글이 바뀔 때. 지난 저장 실패 문구가 남아 있으면 지움
  function handleDraftChange(value: string) {
    setDraft(value);
    if (save.isError) save.reset();
  }

  // '수정'을 눌렀을 때: 그 줄을 입력 칸으로 바꿈
  function handleStartEdit(question: MyQuestion) {
    setEditingId(question.id);
    setEditText(question.text);
  }

  // 고치던 줄에서 '저장'을 눌렀을 때
  function handleSaveEdit() {
    if (!canSave || !isEditing || editingId === null) return;
    const text = editText.trim();
    if (text === '') return;
    save.mutate(
      { expectedIds, questions: withEdited(questions, editingId, text) },
      { onSuccess: () => setEditingId(null) },
    );
  }

  // 고치던 줄에서 '취소'를 눌렀을 때. 지난 저장 실패 문구도 같이 지움
  function handleCancelEdit() {
    setEditingId(null);
    save.reset();
  }

  // '삭제'를 눌렀을 때
  function handleRemove(question: MyQuestion) {
    if (!canSave) return;
    save.mutate({ expectedIds, questions: withRemoved(questions, question.id) });
  }

  // 위 제목 줄은 받는 중에도 그대로 보여 줌
  const hero = {
    eyebrow: <ProposalSwitch proposalId={proposalId} />,
    title: '질의응답 연습',
    subtitle: 'AI 평가위원이 음성으로 묻고, 발표자가 음성으로 답해요.',
  };

  // 회차 목록을 받는 동안에는 카드 자리를 회색으로 — 시작 전 화면이 잠깐 보였다가 잠김 화면으로 바뀌지 않게
  // 문서 목록·제안도 기다림 (12/3 테스트 피드백): 안 기다리면 회색 없이 화면이 먼저 뜬 뒤 연습 시간(분)이 바뀌고
  // 제안서 안내 줄이 늦게 끼어들어 화면이 흔들림
  if (attempts.isPending || documents.isPending || proposalQuery.isPending) {
    return (
      <PageHero {...hero}>
        <QaStartSkeleton />
      </PageHero>
    );
  }
  // 끝낸 발표 리허설이 없으면 시작 전 화면 대신 잠김 화면 (판단은 qaLock.ts)
  if (isQaLocked(attempts.data)) return <QaLocked proposalId={proposalId} />;

  return (
    <PageHero {...hero}>
      <div className={styles.page}>
        {/* 진행 방법 */}
        <section className={styles.card}>
          <header className={styles.head}>
            <h2 className={styles.title}>질의응답 연습은 이렇게 진행돼요</h2>
            <p className={styles.sub}>
              실제 평가 자리처럼 AI 평가위원이 목소리로 묻고, 질문이 끝나면 바로 목소리로 답하는
              연습이에요.
            </p>
          </header>
          <ol className={styles.steps}>
            {STEPS.map((step, index) => (
              <li key={step.title} className={styles.step}>
                <span className={styles.stepNo} aria-hidden="true">
                  {index + 1}
                </span>
                <span className={styles.stepBody}>
                  <strong className={styles.stepTitle}>{step.title}</strong>
                  <span className={styles.sub}>{step.text}</span>
                </span>
              </li>
            ))}
          </ol>
          <p className={styles.sub}>
            AI 평가위원 {EVALUATORS.length}명({EVALUATOR_NAMES}) 중 발표 내용과 관련 있는 위원이
            질문해요 · 연습 시간 {practiceMin}분
          </p>
        </section>

        {/* 내가 추가한 질문 */}
        <section className={styles.card}>
          <header className={styles.head}>
            <h2 className={styles.title}>내가 추가한 질문</h2>
            <p className={styles.sub}>
              추가한 질문은 연습 중에 꼭 물어봐요. 추가하지 않아도 AI 평가위원이 올린 자료에서
              질문해요.
            </p>
          </header>

          {/* 질문을 적는 곳 */}
          <form
            className={styles.addForm}
            onSubmit={(event) => {
              event.preventDefault(); // 화면이 새로 열리는 원래 동작을 막음
              handleAdd();
            }}
          >
            <input
              className={styles.input}
              value={draft}
              onChange={(event) => handleDraftChange(event.target.value)}
              placeholder="연습 중에 꼭 받고 싶은 질문을 적어 주세요. 예) 전담 PM의 유사 사업 경험은 몇 건인가요?"
              disabled={!myQuestions.isSuccess}
              aria-label="추가할 질문"
              maxLength={MAX_QUESTION_LENGTH}
            />
            <button
              type="submit"
              className={shared.primary}
              disabled={!canSave || draft.trim() === '' || isFull || isEditing}
            >
              질문 추가
            </button>
          </form>

          {/* 추가된 목록 */}
          <div className={styles.list}>
            <p className={styles.listHead}>
              추가한 질문 {questions.length}개
              {isFull && ` · 질문은 ${MAX_QUESTIONS}개까지 추가할 수 있어요`}
            </p>
            {/* 목록을 못 받았을 때 / 저장을 못 했을 때 (서버가 준 문장을 그대로 보여 줌) */}
            {myQuestions.isError && (
              <p className={shared.error} role="alert">
                {myQuestions.error.message}{' '}
                <button
                  type="button"
                  className={shared.outline}
                  onClick={() => void myQuestions.refetch()}
                >
                  다시 불러오기
                </button>
              </p>
            )}
            {save.isError && (
              <p className={shared.error} role="alert">
                {save.error.message}
              </p>
            )}
            {/* 받는 중: 질문 줄 자리를 회색으로 */}
            {myQuestions.isPending && <QuestionRowsSkeleton />}
            {myQuestions.isSuccess && questions.length === 0 && (
              <p className={styles.empty}>아직 추가한 질문이 없어요.</p>
            )}
            <ul className={styles.rows}>
              {questions.map((question) => (
                <li key={question.id} className={styles.row}>
                  {editingId === question.id ? (
                    // 고치는 중: 입력 칸 + 취소(✕) → 저장(✓). 보통 줄의 연필·휴지통과 같은 아이콘 버튼
                    <form
                      className={styles.editForm}
                      onSubmit={(event) => {
                        event.preventDefault(); // 화면이 새로 열리는 원래 동작을 막음
                        handleSaveEdit();
                      }}
                    >
                      <input
                        className={styles.editInput}
                        value={editText}
                        onChange={(event) => setEditText(event.target.value)}
                        // Esc를 누르면 고치기를 그만둠
                        onKeyDown={(event) => {
                          if (event.key === 'Escape') handleCancelEdit();
                        }}
                        aria-label="질문 고치기"
                        maxLength={MAX_QUESTION_LENGTH}
                        autoFocus
                      />
                      <div className={styles.icons}>
                        <button
                          type="button"
                          className={styles.iconButton}
                          aria-label="고치기 취소"
                          title="취소"
                          onClick={handleCancelEdit}
                        >
                          <CloseIcon />
                        </button>
                        <button
                          type="submit"
                          className={`${styles.iconButton} ${styles.save}`}
                          aria-label="고친 질문 저장"
                          title="저장"
                          disabled={!canSave || editText.trim() === ''}
                        >
                          <CheckIcon />
                        </button>
                      </div>
                    </form>
                  ) : (
                    <>
                      <span className={styles.question}>{question.text}</span>
                      <div className={styles.icons}>
                        <button
                          type="button"
                          className={styles.iconButton}
                          aria-label="질문 수정"
                          title="수정"
                          onClick={() => handleStartEdit(question)}
                          disabled={!canSave || isEditing}
                        >
                          <EditIcon />
                        </button>
                        <button
                          type="button"
                          className={`${styles.iconButton} ${styles.danger}`}
                          aria-label="질문 삭제"
                          title="삭제"
                          disabled={!canSave || isEditing}
                          onClick={() => handleRemove(question)}
                        >
                          <TrashIcon />
                        </button>
                      </div>
                    </>
                  )}
                </li>
              ))}
            </ul>
          </div>
        </section>

        <div className={styles.cta}>
          {readingNotice !== null && (
            <p className={styles.notice} role="status">
              {readingNotice}
            </p>
          )}
          {proposalNotice === null ? (
            <button
              type="button"
              className={`${shared.primary} ${styles.go}`}
              // 문서 목록을 받는 동안은 제안서가 있는지 몰라서 잠깐 꺼 둠
              disabled={documents.isPending}
              onClick={() => navigate(paths.qaPractice(proposalId))}
            >
              연습하러 가기
            </button>
          ) : (
            // 제안서가 없음: 시작하면 오류가 나서 버튼 대신 안내와 자료 올리기로 가는 버튼
            <>
              <p className={styles.notice} role="status">
                {proposalNotice}
              </p>
              <button
                type="button"
                className={`${shared.primary} ${styles.go}`}
                onClick={() => navigate(paths.documents(proposalId))}
              >
                자료 올리기로 가기
              </button>
            </>
          )}
        </div>
      </div>
    </PageHero>
  );
}

// 연필 (수정) — 피그마 '내 질문 줄'의 16px 아이콘. 색은 버튼의 글자 색을 따름
function EditIcon() {
  return (
    <svg viewBox="0 0 16 16" width="16" height="16" fill="none" aria-hidden="true">
      <path
        d="M10.5 2.5L13.5 5.5L5.5 13.5H2.5V10.5L10.5 2.5Z"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path d="M9 4L12 7" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

// 휴지통 (삭제)
function TrashIcon() {
  return (
    <svg viewBox="0 0 16 16" width="16" height="16" fill="none" aria-hidden="true">
      <path d="M2.5 4H13.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      <path d="M6 4V2.5H10V4" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
      <path
        d="M3.8 4L4.6 13.5H11.4L12.2 4"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path
        d="M6.6 6.8V11M9.4 6.8V11"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}

// 체크 (저장)
function CheckIcon() {
  return (
    <svg viewBox="0 0 16 16" width="16" height="16" fill="none" aria-hidden="true">
      <path
        d="M3 8.5L6.5 12L13 4.5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

// 가위표 (취소)
function CloseIcon() {
  return (
    <svg viewBox="0 0 16 16" width="16" height="16" fill="none" aria-hidden="true">
      <path
        d="M4 4L12 12M12 4L4 12"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}
