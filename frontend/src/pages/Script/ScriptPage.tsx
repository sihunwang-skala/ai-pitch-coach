// pages/Script/ScriptPage.tsx — 발표 스크립트 (피그마 v4 · 발표 스크립트)
// 왼쪽: 장표 목록 / 가운데: 큰 장표 + 스크립트 입력 / 오른쪽: 키워드 반영 + AI 코치(늘 열려 있음) / 아래: 발표 리허설로 가는 버튼
// AI 코치는 다른 화면의 오른쪽 아래 창과 같은 기능 (components/CoachChat) — 여기서는 카드로 늘 열려 있음
// 키워드 반영 카드의 [빠진 키워드 한 번에 넣기]는 빠진 키워드마다 AI 코치에게 넣을 장과 문장을 물어 차례로 넣음. 추천이 없으면 틀 문장 (keywordCheck.ts)
import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { Menu, MenuItem, PageHero } from '@/components';
import { queryKeys } from '@/api/queryKeys';
import { CoachChat } from '@/components/CoachChat/CoachChat';
import { findLatestDone } from '@/components/CoachChat/coachRules';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { scriptDataNotice } from '@/lib/aiDataNotice';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import { useAttemptsQuery } from '@/queries/attempts';
import {
  useDraftBlankSlidesMutation,
  useRewriteSlideMutation,
  useSaveSlideScriptMutation,
  useScriptQuery,
  type DraftProgress,
} from '@/queries/script';
import { useIsMutating, useQueryClient } from '@tanstack/react-query';
import { askCoach } from '@/api/coach';
import {
  insertSuggestionInto,
  insertSuggestionKey,
  useInsertSuggestionMutation,
} from '@/queries/coach';
import type { ScriptRewriteMode, ScriptView } from '@/types/api';
import { parseId } from '@/utils/params';
import { CoachingPlanSection } from './components/CoachingPlanSection';
import { EditorCard, type InsertedText } from './components/EditorCard';
import { KeywordCheckCard, type InsertAllProgress } from './components/KeywordCheckCard';
import { getInsertBlockReason } from './insertGuard';
import { describeInsertAll } from './keywordCheck';
import { missingKeywords, runInsertAll } from './insertAll';
import { ScriptLoading } from './components/ScriptLoading';
import { SlideList } from './components/SlideList';
import { MAX_DRAFT_SLIDES, describeDraft } from './draftBlank';
import { buildExportText, downloadText, printAsPdf } from './scriptExport';
import { PendingSaves } from './pendingSaves';
import {
  findSlide,
  getNextSlideNo,
  getRewriteNotice,
  isAllBlank,
  isBlankSlide,
  type RewriteOutcome,
} from './scriptSlides';
import styles from './ScriptPage.module.css';

// 화면 머리의 제목·부제 — 받는 중 화면과 받은 뒤 화면이 같이 씀 (#262 승민 님)
const HERO = {
  title: '발표 스크립트',
  subtitle: 'PPT로 쓴 초안이에요. 내 말투로 고쳐 쓰세요.',
};

const IMAGE_REFETCH_GAP_MS = 10000; // 장표 그림 때문에 스크립트를 다시 받는 최소 간격

// 받는 동안의 화면 — 머리(제목)는 그대로, 카드 자리는 회색. 필수 자료 확인 틀(RequireDocuments)도 이걸 그려서
// 확인 → 스크립트 받기로 넘어가는 동안 도는 표시 없이 같은 회색 자리가 이어짐 (12/3 인서 님)
export function ScriptPageSkeleton({ proposalId }: { proposalId: number }) {
  return (
    <PageHero
      eyebrow={<ProposalSwitch proposalId={proposalId} />}
      title={HERO.title}
      subtitle={HERO.subtitle}
    >
      <ScriptLoading />
    </PageHero>
  );
}

export function ScriptPage() {
  const proposalId = parseId(useParams().proposalId);
  if (proposalId === null) return <NotFoundPage />;
  // 제안이 바뀌면 새로 그림 — 앞 제안에서 가던 일(빠진 키워드 한 번에 넣기)이 뒤 제안 화면에 이어지지 않게 (#414 지원 님 1)
  return <Script key={proposalId} proposalId={proposalId} />;
}

function Script({ proposalId }: { proposalId: number }) {
  const navigate = useNavigate();
  const { data: script, error, isPending, refetch } = useScriptQuery(proposalId);

  // 장표 그림을 못 불러오면(주소가 1시간쯤 뒤 만료됨) 스크립트를 다시 받아 새 주소를 얻음
  // 그림 여러 장이 한꺼번에 실패해도 한 번만 받게, 마지막으로 받은 때를 기억함
  const lastImageRefetchAt = useRef(0);
  function handleImageError() {
    const now = Date.now();
    if (now - lastImageRefetchAt.current < IMAGE_REFETCH_GAP_MS) return;
    lastImageRefetchAt.current = now;
    void refetch();
  }
  const saveSlide = useSaveSlideScriptMutation(proposalId);
  // AI 코치의 근거 회차: 마지막으로 분석이 끝난 회차. 없으면 올린 자료만 (오른쪽 아래 창과 같은 규칙)
  const attempts = useAttemptsQuery(proposalId);
  const coachBasis = findLatestDone(attempts.data ?? []);
  // 보낸 저장들 — AI 코치가 [스크립트에 넣기]를 하기 전에 모두 끝나기를 기다림 (pendingSaves.ts)
  const [pendingSaves] = useState(() => new PendingSaves());
  // 마지막으로 보낸 저장 — 저장은 하나씩 차례로 보냄. 멈출 때마다 저장해서 같은 장 저장이 겹칠 수 있는데,
  // 겹쳐 보내면 늦게 보낸 글보다 먼저 보낸 글이 나중에 저장될 수 있음
  const lastSave = useRef<Promise<unknown>>(Promise.resolve());
  const rewrite = useRewriteSlideMutation(proposalId);
  // 빠진 키워드 넣기 — AI 코치에게 넣을 장과 문장을 묻고(오른쪽 코치 카드와 같은 근거 회차), 넣는 길은 코치의 [스크립트에 넣기]와 같음
  // (최신 글을 받아 after 뒤 또는 장 끝에 넣고 저장). 하루 한도는 AI 코치 질문과 같이 셈
  const insertKeyword = useInsertSuggestionMutation(proposalId);
  // 방금 키워드 카드에서 넣은 문장 — 그 장 입력 칸이 커서를 넣은 문장 끝에 둠. polish면 '다듬어 주세요' 한 줄도 (EditorCard)
  // id: 같은 문장을 또 넣어도 다시 커서를 옮기게. 다른 장으로 가면 지움
  const [inserted, setInserted] = useState<InsertedText | null>(null);
  // 빠진 키워드 한 번에 넣기 진행 (넣기 전 저장을 기다리는 동안도 0/N). 가는 동안 다른 넣기를 막으려고 ref로도 들고 있음
  const [insertAll, setInsertAll] = useState<InsertAllProgress | null>(null);
  const insertingAll = useRef(false);
  // 이 화면이 떠 있는지 — 떠나면(다른 화면 · 다른 제안) 한 번에 넣기는 온 답을 버리고 멈춤
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  const [insertAllResult, setInsertAllResult] = useState<string | null>(null);
  // 넣기(코치 · 키워드)가 겹치지 않게 (#257 은주 님 2) — 가는 중인 넣기 수(화면을 다시 그릴 때)와,
  // 코치 넣기가 저장을 기다리는 동안(handleBeforeCoachInsert)을 ref로. 막을 때는 queryClient에서 바로 셈
  const queryClient = useQueryClient();
  const runningInserts = useIsMutating({ mutationKey: insertSuggestionKey(proposalId) });
  const coachPreparing = useRef(false);
  const [keywordError, setKeywordError] = useState<string | null>(null); // 넣기 전 저장이 실패했을 때 문구

  // 지금 쓰는 장의 번호. null = 아직 안 골랐음 → 아래에서 첫 장을 보여 줌
  const [selectedNo, setSelectedNo] = useState<number | null>(null);

  // AI로 고치는 중 (고치기 전에 하는 저장까지). 이 동안은 다른 장으로 못 가게 막음 — 답이 안 보이는 장에 들어가지 않게
  // 빈 장 AI 초안 쓰기 중에도 켬 (그동안 글을 고치면 초안이 덮어씀)
  const [isRewriting, setIsRewriting] = useState(false);

  // 빈 장 AI 초안 쓰기 (12/3) — 진행(몇 장 중 몇 장째), 실패 문구, 끝날 때마다 늘려 입력 칸을 새 글로 다시 그림
  const [draftProgress, setDraftProgress] = useState<DraftProgress | null>(null);
  const [draftError, setDraftError] = useState<string | null>(null);
  const [draftRound, setDraftRound] = useState(0);
  const draftBlank = useDraftBlankSlidesMutation(proposalId, setDraftProgress);

  function handleSelect(slideNo: number) {
    if (isRewriting) return;
    // 앞 장의 저장이 아직 가는 중이면 그대로 둠 → 코치가 넣을 때 끝나기를 기다림 (#195 승민 님 1)
    // 이미 실패한 저장만 치움: 장을 옮기면 쓰던 글은 버려져서, 그 실패가 코치의 넣기를 계속 막을 이유가 없음
    pendingSaves.leave();
    setInserted(null);
    setSelectedNo(slideNo);
  }

  // 훅을 모두 부른 뒤에 돌려줌 (받는 중 · 못 받음)
  // 받는 동안: 도는 표시 대신 머리(제목)와 카드 자리를 회색으로 — 받고 나면 같은 자리에 카드가 들어옴
  if (isPending) return <ScriptPageSkeleton proposalId={proposalId} />;
  if (error) return <p className={shared.error}>{error.message}</p>;

  const { slides, keywords } = script;
  const current = findSlide(slides, selectedNo) ?? slides[0]; // 안 골랐으면 첫 장. 장이 없으면 undefined
  const nextNo = current === undefined ? null : getNextSlideNo(slides, current.slideNo);

  function handleSave(text: string) {
    if (current === undefined) return;
    // 실패 문구는 saveError가 보여 줌. 실패를 언제 치울지는 pendingSaves가 정함
    const slideNo = current.slideNo;
    const save = lastSave.current
      .catch(() => undefined) // 앞 저장이 실패해도 이 저장은 보냄
      .then(() => saveSlide.mutateAsync({ slideNo, text }));
    lastSave.current = save;
    pendingSaves.add(save);
  }

  // AI 코치가 추천 문장을 넣기 직전 — 쓰던 글이 먼저 저장돼 있어야 넣은 글과 서로 덮어쓰지 않음
  // [스크립트에 넣기]를 누르면 입력 칸에서 나가면서 저장이 시작됨 → 그 저장과 앞 장들의 가는 중인 저장이 모두 끝나기를 기다림
  // 다른 넣기(코치 · 키워드)가 가는 중이면 막음 — 둘 다 "최신 글 받기 → 저장"이라 늦게 끝난 쪽이 앞 문장을 덮음 (#257 은주 님 2)
  // 빠진 키워드 한 번에 넣기도 시작할 때 이 함수를 거침 (가는 동안은 insertingAll로 다른 넣기를 막음)
  async function handleBeforeCoachInsert() {
    const isInserting =
      coachPreparing.current ||
      insertingAll.current ||
      queryClient.isMutating({ mutationKey: insertSuggestionKey(proposalId) }) > 0;
    const blocked = getInsertBlockReason(isRewriting, isInserting);
    if (blocked !== null) throw new Error(blocked);
    coachPreparing.current = true;
    try {
      if (!(await pendingSaves.settle())) {
        throw new Error('쓰던 스크립트를 저장하지 못해서 넣지 않았어요. 다시 시도해 주세요.');
      }
    } finally {
      coachPreparing.current = false; // 바로 뒤에 넣기(mutation)가 시작돼서 그때부터는 runningInserts가 셈
    }
  }

  // '키워드 반영' 카드의 [빠진 키워드 한 번에 넣기] (12/4 QA 3번) — 빠진 키워드마다 차례로 코치에게 묻고 넣음
  // 쓰던 글을 먼저 저장한 뒤 시작. 넣는 동안은 입력 칸을 읽기 전용으로 두어(EditorCard isInserting) 넣은 글을 덮지 않게
  // 추천 문장이 없거나 키워드가 빠졌거나 묻기에 실패하면 틀 문장 (pickKeywordInsert). 넣기 길은 코치의 [스크립트에 넣기]와 같음
  async function handleInsertAll() {
    if (insertingAll.current || isRewriting) return;
    const startId = proposalId; // 시작한 제안 — 묻기·저장은 끝까지 이 제안에만 (#414 지원 님 1)
    const attemptId = coachBasis?.attemptId ?? null;
    const scriptKey = queryKeys.script(startId);
    const loaded = script;
    if (loaded === undefined) return;
    const latest = () => queryClient.getQueryData<ScriptView>(scriptKey) ?? loaded;
    if (missingKeywords(latest()).length === 0) return;
    setKeywordError(null);
    setInsertAllResult(null);
    insertKeyword.reset();
    setInsertAll({ done: 0, total: missingKeywords(latest()).length }); // 버튼을 바로 끔 (저장을 기다리는 동안 두 번 눌리지 않게)
    try {
      await handleBeforeCoachInsert();
    } catch (cause) {
      if (alive.current) {
        setInsertAll(null);
        setKeywordError(cause instanceof Error ? cause.message : '키워드를 넣지 못했어요.');
      }
      return;
    }
    if (!alive.current) return;
    insertingAll.current = true;
    try {
      // 쓰던 글의 저장이 끝난 뒤의 최신 스크립트로 빠진 키워드를 다시 셈 (runInsertAll 안에서)
      const outcome = await runInsertAll({
        latest,
        ask: (question) => askCoach(startId, attemptId, question),
        insert: async (suggestion) => {
          await queryClient.cancelQueries({ queryKey: scriptKey });
          const saved = await insertSuggestionInto(startId, suggestion);
          queryClient.setQueryData(scriptKey, saved);
          return saved;
        },
        isCancelled: () => !alive.current,
        currentNo: current?.slideNo ?? 1,
        onProgress: (done, total) => setInsertAll({ done, total }),
      });
      if (outcome.cancelled) return;
      setInsertAllResult(describeInsertAll(outcome.result));
      // 처음 넣은 장을 보여 주고 넣은 문장 끝에 커서를 둠 (틀 문장이면 '다듬어 주세요')
      if (outcome.first !== null) {
        handleSelect(outcome.first.slideNo);
        setInserted({ ...outcome.first, id: Date.now() });
      }
    } finally {
      insertingAll.current = false;
      if (alive.current) setInsertAll(null);
    }
  }

  // 넣는 중 (키워드 넣기 준비 · 코치나 키워드 넣기가 가는 중) — 'AI로 고치기'와 키워드 넣기 버튼을 끔 (#257 은주 님 1)
  const isInsertBusy = insertAll !== null || runningInserts > 0;

  // 서버는 저장된 글을 고침 → 쓰던 글이 저장 전이면 먼저 저장하고 고침. 고친 글은 저장하지 않고 돌려주기만 함
  // 실패하면 null (문구는 아래 errorMessage가 보여 줌). 잘렸거나 거의 안 줄었으면 안내(notice)를 같이 줌
  async function handleRewrite(
    mode: ScriptRewriteMode,
    draft: string,
  ): Promise<RewriteOutcome | null> {
    if (current === undefined || isRewriting || isInsertBusy) return null; // 넣는 중에 고치면 넣은 문장이 덮임
    const slideNo = current.slideNo;
    setIsRewriting(true);
    try {
      if (draft !== current.text) await saveSlide.mutateAsync({ slideNo, text: draft });
      const result = await rewrite.mutateAsync({ slideNo, mode });
      return { text: result.text, notice: getRewriteNotice(result) };
    } catch {
      return null;
    } finally {
      setIsRewriting(false);
    }
  }

  // 실패 문구는 그 장에서만 보여 줌 (다른 장으로 가도 남아 있지 않게)
  const saveError = saveSlide.variables?.slideNo === current?.slideNo ? saveSlide.error : null;
  const rewriteError = rewrite.variables?.slideNo === current?.slideNo ? rewrite.error : null;

  function handleNext() {
    if (nextNo !== null) handleSelect(nextNo);
  }

  // 빈 장마다 AI가 장표·제안서·RFP를 읽고 초안을 씀. 쓰던 글을 먼저 저장하고, 저장된 최신 글로 빈 장을 다시 셈
  const blankCount = slides.filter(isBlankSlide).length;
  async function handleDraftBlank() {
    if (isRewriting || isInsertBusy || blankCount === 0) return;
    // 장마다 팀 하루 한도를 한 번씩 써서 먼저 물어봄. 한 번에 MAX_DRAFT_SLIDES장까지 (#306 승민 님·은주 님)
    const count = Math.min(blankCount, MAX_DRAFT_SLIDES);
    const ok = window.confirm(
      `빈 장 ${count}장에 AI 초안을 써요. 장마다 팀의 하루 'AI로 고치기' 횟수를 1번씩 써요 (이번에 ${count}번).` +
        (blankCount > count
          ? ` 한 번에 ${MAX_DRAFT_SLIDES}장까지라 나머지 ${blankCount - count}장은 다시 눌러 주세요.`
          : '') +
        ` ${scriptDataNotice} 계속할까요?`,
    );
    if (!ok) return;
    setDraftError(null);
    setIsRewriting(true);
    try {
      if (!(await pendingSaves.settle())) {
        setDraftError('쓰던 스크립트를 저장하지 못해서 초안을 쓰지 않았어요. 다시 시도해 주세요.');
        return;
      }
      const latest =
        queryClient.getQueryData<ScriptView>(queryKeys.script(proposalId))?.slides ?? slides;
      const blankNos = latest.filter(isBlankSlide).map((slide) => slide.slideNo);
      const targets = blankNos.slice(0, MAX_DRAFT_SLIDES);
      const result = await draftBlank.mutateAsync(targets);
      // 앞 장들은 이미 저장됨. 건너뛴 장·멈춘 이유·남은 장을 한 줄로
      setDraftError(describeDraft(result, blankNos.length - targets.length));
    } catch (cause) {
      setDraftError(cause instanceof Error ? cause.message : 'AI 초안을 쓰지 못했어요.');
    } finally {
      setIsRewriting(false);
      setDraftProgress(null);
      setDraftRound((round) => round + 1);
    }
  }

  const exportTitle = '발표 스크립트';
  function handleExportText() {
    downloadText(`${exportTitle}.txt`, buildExportText(slides));
  }

  return (
    <PageHero
      eyebrow={<ProposalSwitch proposalId={proposalId} />}
      title={HERO.title}
      subtitle={HERO.subtitle}
      actionsAtBottom
      actions={
        <div className={styles.heroActions}>
          <button
            type="button"
            className={styles.exportButton}
            disabled={blankCount === 0 || isRewriting || isInsertBusy}
            onClick={() => void handleDraftBlank()}
          >
            {draftProgress === null
              ? `빈 장 AI 초안 쓰기${blankCount > 0 ? ` (${blankCount}장)` : ''}`
              : `AI 초안 쓰는 중… ${draftProgress.done}/${draftProgress.total}장`}
          </button>
          <Menu label="스크립트 내보내기" triggerClassName={styles.exportButton}>
            <MenuItem
              disabled={slides.length === 0}
              onClick={() => printAsPdf(exportTitle, slides)}
            >
              PDF로 저장
            </MenuItem>
            <MenuItem disabled={slides.length === 0} onClick={handleExportText}>
              글 파일(.txt)로 저장
            </MenuItem>
          </Menu>
        </div>
      }
    >
      {/* 처음 글은 pptx 발표자 노트. 노트가 없는 자료(노트 없는 pptx · pdf)면 모든 장이 비어서 AI 초안·대본 올리기를 알려 줌 */}
      {isAllBlank(slides) && draftProgress === null && (
        <p className={`${shared.text} ${styles.notice}`} role="status">
          올린 발표 자료에 발표자 노트가 없어서 스크립트가 비어 있어요. 위의 ‘빈 장 AI 초안 쓰기’를
          누르면 AI가 장표와 제안서를 읽고 장마다 초안을 써 드려요. 발표 대본 파일이 있으면 자료
          올리기에서 ‘발표 대본’으로 올려도 돼요.
        </p>
      )}
      {draftProgress !== null && (
        <p className={`${shared.text} ${styles.notice}`} role="status">
          AI가 빈 장의 초안을 쓰는 중이에요 ({draftProgress.done}/{draftProgress.total}장). 다 쓸
          때까지 글을 고칠 수 없어요.
        </p>
      )}
      {draftError !== null && (
        <p className={`${shared.error} ${styles.notice}`} role="alert">
          {draftError}
        </p>
      )}
      {current === undefined ? (
        <p className={shared.text}>발표 자료를 올리면 스크립트 초안이 여기에 보여요.</p>
      ) : (
        <div className={styles.row}>
          <SlideList
            slides={slides}
            currentNo={current.slideNo}
            disabled={isRewriting}
            onSelect={handleSelect}
            onImageError={handleImageError}
          />
          <EditorCard
            key={`${current.slideNo}-${draftRound}`}
            slide={current}
            total={slides.length}
            isSaving={saveSlide.isPending}
            isSaveFailed={saveError !== null}
            isRewriting={isRewriting}
            isInserting={isInsertBusy}
            errorMessage={saveError?.message ?? rewriteError?.message ?? null}
            hasNext={nextNo !== null}
            onSave={handleSave}
            onRewrite={handleRewrite}
            onNext={handleNext}
            onImageError={handleImageError}
            inserted={inserted?.slideNo === current.slideNo ? inserted : null}
            coaching={
              <CoachingPlanSection proposalId={proposalId} slide={current} keywords={keywords} />
            }
          />
          <div className={styles.side}>
            <KeywordCheckCard
              keywords={keywords}
              hasReport={coachBasis !== null}
              progress={insertAll}
              isBusy={isInsertBusy || isRewriting}
              resultMessage={insertAllResult}
              errorMessage={keywordError}
              onInsertAll={() => void handleInsertAll()}
            />
            {/* AI 코치 카드 자리 — 가운데 카드 높이에 맞춰 남는 만큼. 회차 목록을 받은 뒤에 그림 (근거 회차가 바뀌면 대화가 새로 시작돼서) */}
            <div className={styles.coach}>
              {!attempts.isPending && (
                <CoachChat
                  key={coachBasis?.attemptId ?? 'materials'}
                  docked
                  proposalId={proposalId}
                  attemptId={coachBasis?.attemptId ?? null}
                  intro={
                    coachBasis === null
                      ? '올린 자료를 근거로 답해요. 대화는 저장되지 않아요.'
                      : `${coachBasis.attemptNo}회차 리포트를 근거로 답해요. 대화는 저장되지 않아요.`
                  }
                  placeholder="이 제안에 대해 물어보기"
                  onBeforeInsert={handleBeforeCoachInsert}
                  onInserted={handleSelect}
                />
              )}
            </div>
          </div>
        </div>
      )}

      <footer className={styles.footer}>
        <button
          type="button"
          className={`${shared.outline} ${styles.liveButton}`}
          onClick={() => navigate(paths.rehearsalLive(proposalId))}
        >
          <span className={styles.recDot} aria-hidden="true" />
          실시간 발표
        </button>
        <button
          type="button"
          className={shared.primary}
          onClick={() => navigate(paths.rehearsalUpload(proposalId))}
        >
          발표 영상 올리러 가기
        </button>
      </footer>
    </PageHero>
  );
}
