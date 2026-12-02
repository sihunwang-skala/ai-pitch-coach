// pages/Script/ScriptPage.tsx — 발표 스크립트 (피그마 v4 · 발표 스크립트)
// 왼쪽: 장표 목록 / 가운데: 큰 장표 + 스크립트 입력 / 오른쪽: 키워드 반영 + AI 코치(늘 열려 있음) / 아래: 발표 리허설로 가는 버튼
// AI 코치는 다른 화면의 오른쪽 아래 창과 같은 기능 (components/CoachChat) — 여기서는 카드로 늘 열려 있음
// ※ 피그마의 '빠진 키워드 넣을 위치 추천'은 API 모양이 아직 없어서 꺼 둠
import { useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { Loading, PageHero } from '@/components';
import { CoachChat } from '@/components/CoachChat/CoachChat';
import { findLatestDone } from '@/components/CoachChat/coachRules';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import { useAttemptsQuery } from '@/queries/attempts';
import {
  useRewriteSlideMutation,
  useSaveSlideScriptMutation,
  useScriptQuery,
} from '@/queries/script';
import type { ScriptRewriteMode } from '@/types/api';
import { parseId } from '@/utils/params';
import { EditorCard } from './components/EditorCard';
import { KeywordCheckCard } from './components/KeywordCheckCard';
import { SlideList } from './components/SlideList';
import { buildExportText, downloadText } from './scriptExport';
import { findSlide, getNextSlideNo } from './scriptSlides';
import styles from './ScriptPage.module.css';

const IMAGE_REFETCH_GAP_MS = 10000; // 장표 그림 때문에 스크립트를 다시 받는 최소 간격

// 마지막으로 보낸 저장. 실패한 채로 그 장에 남아 있으면 코치의 넣기를 막음 (쓰던 글이 저장 안 된 채라 넣은 글과 서로 덮어씀)
interface LastSave {
  promise: Promise<unknown>;
  failed: boolean;
  left: boolean; // 저장을 보낸 뒤 다른 장으로 갔는지
}

export function ScriptPage() {
  const proposalId = parseId(useParams().proposalId);
  if (proposalId === null) return <NotFoundPage />;
  return <Script proposalId={proposalId} />;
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
  // 마지막 저장 — AI 코치가 [스크립트에 넣기]를 하기 전에 이게 끝나기를 기다림
  const lastSaveRef = useRef<LastSave | null>(null);
  const rewrite = useRewriteSlideMutation(proposalId);

  // 지금 쓰는 장의 번호. null = 아직 안 골랐음 → 아래에서 첫 장을 보여 줌
  const [selectedNo, setSelectedNo] = useState<number | null>(null);

  // AI로 고치는 중 (고치기 전에 하는 저장까지). 이 동안은 다른 장으로 못 가게 막음 — 답이 안 보이는 장에 들어가지 않게
  const [isRewriting, setIsRewriting] = useState(false);

  function handleSelect(slideNo: number) {
    if (isRewriting) return;
    // 앞 장의 저장이 아직 가는 중이면 그대로 둠 → 코치가 그 장에 넣을 때 끝나기를 기다림 (#195 승민 님 1)
    // 이미 실패한 저장만 치움: 장을 옮기면 쓰던 글은 버려져서, 그 실패가 코치의 넣기를 계속 막을 이유가 없음
    const last = lastSaveRef.current;
    if (last !== null) {
      if (last.failed) lastSaveRef.current = null;
      else last.left = true;
    }
    setSelectedNo(slideNo);
  }

  // 훅을 모두 부른 뒤에 돌려줌 (받는 중 · 못 받음)
  if (isPending) return <Loading />;
  if (error) return <p className={shared.error}>{error.message}</p>;

  const { slides, keywords } = script;
  const current = findSlide(slides, selectedNo) ?? slides[0]; // 안 골랐으면 첫 장. 장이 없으면 undefined
  const nextNo = current === undefined ? null : getNextSlideNo(slides, current.slideNo);

  function handleSave(text: string) {
    if (current === undefined) return;
    const save: LastSave = {
      promise: saveSlide.mutateAsync({ slideNo: current.slideNo, text }),
      failed: false,
      left: false,
    };
    lastSaveRef.current = save;
    // 실패 문구는 saveError가 보여 줌. 그 장을 이미 떠났으면 실패한 저장을 치움 (위 handleSelect와 같은 이유)
    save.promise.catch(() => {
      save.failed = true;
      if (save.left && lastSaveRef.current === save) lastSaveRef.current = null;
    });
  }

  // AI 코치가 추천 문장을 넣기 직전 — 쓰던 글이 먼저 저장돼 있어야 넣은 글과 서로 덮어쓰지 않음
  // [스크립트에 넣기]를 누르면 입력 칸에서 나가면서 저장이 시작됨 → 그 저장이 끝나기를 기다림
  async function handleBeforeCoachInsert() {
    if (isRewriting) throw new Error('AI가 스크립트를 고치는 중이에요. 끝난 뒤에 넣어 주세요.');
    try {
      await lastSaveRef.current?.promise;
    } catch {
      throw new Error('쓰던 스크립트를 저장하지 못해서 넣지 않았어요. 다시 시도해 주세요.');
    }
  }

  // 서버는 저장된 글을 고침 → 쓰던 글이 저장 전이면 먼저 저장하고 고침. 고친 글은 저장하지 않고 돌려주기만 함
  // 실패하면 null (문구는 아래 errorMessage가 보여 줌)
  async function handleRewrite(mode: ScriptRewriteMode, draft: string): Promise<string | null> {
    if (current === undefined || isRewriting) return null;
    const slideNo = current.slideNo;
    setIsRewriting(true);
    try {
      if (draft !== current.text) await saveSlide.mutateAsync({ slideNo, text: draft });
      const slide = await rewrite.mutateAsync({ slideNo, mode });
      return slide.text;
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

  function handleExport() {
    const text = buildExportText(slides);
    downloadText('발표 스크립트.txt', text);
  }

  return (
    <PageHero
      eyebrow={<ProposalSwitch proposalId={proposalId} />}
      title="발표 스크립트"
      subtitle="PPT로 쓴 초안이에요. 내 말투로 고쳐 쓰세요."
      actionsAtBottom
      actions={
        <button
          type="button"
          className={styles.exportButton}
          disabled={slides.length === 0}
          onClick={handleExport}
        >
          스크립트 내보내기
        </button>
      }
    >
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
            key={current.slideNo}
            slide={current}
            total={slides.length}
            isSaving={saveSlide.isPending}
            isSaveFailed={saveError !== null}
            isRewriting={isRewriting}
            errorMessage={saveError?.message ?? rewriteError?.message ?? null}
            hasNext={nextNo !== null}
            onSave={handleSave}
            onRewrite={handleRewrite}
            onNext={handleNext}
            onImageError={handleImageError}
          />
          <div className={styles.side}>
            <KeywordCheckCard keywords={keywords} />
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
