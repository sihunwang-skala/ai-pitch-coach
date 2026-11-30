// pages/Script/ScriptPage.tsx — 발표 스크립트 (피그마 v4 · 발표 스크립트)
// 왼쪽: 장표 목록 / 가운데: 큰 장표 + 스크립트 입력 / 오른쪽: 키워드 반영 / 아래: 발표 리허설로 가는 버튼
// ※ 피그마의 'AI 코치' 카드와 '빠진 키워드 넣을 위치 추천'은 API 모양이 아직 없어서 넣지 않거나 꺼 둠
import { useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { Loading, PageHero } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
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

export function ScriptPage() {
  const proposalId = parseId(useParams().proposalId);
  if (proposalId === null) return <NotFoundPage />;
  return <Script proposalId={proposalId} />;
}

function Script({ proposalId }: { proposalId: number }) {
  const navigate = useNavigate();
  const { data: script, error, isPending } = useScriptQuery(proposalId);
  const saveSlide = useSaveSlideScriptMutation(proposalId);
  const rewrite = useRewriteSlideMutation(proposalId);

  // 지금 쓰는 장의 번호. null = 아직 안 골랐음 → 아래에서 첫 장을 보여 줌
  const [selectedNo, setSelectedNo] = useState<number | null>(null);

  function handleSelect(slideNo: number) {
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
    saveSlide.mutate({ slideNo: current.slideNo, text });
  }

  function handleRewrite(mode: ScriptRewriteMode, onDone: (text: string) => void) {
    if (current === undefined) return;
    rewrite.mutate(
      { slideNo: current.slideNo, mode },
      { onSuccess: (slide) => onDone(slide.text) },
    );
  }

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
          <SlideList slides={slides} currentNo={current.slideNo} onSelect={handleSelect} />
          <EditorCard
            key={current.slideNo}
            slide={current}
            total={slides.length}
            isSaving={saveSlide.isPending}
            isRewriting={rewrite.isPending}
            errorMessage={saveSlide.error?.message ?? rewrite.error?.message ?? null}
            hasNext={nextNo !== null}
            onSave={handleSave}
            onRewrite={handleRewrite}
            onNext={handleNext}
          />
          <div className={styles.side}>
            <KeywordCheckCard keywords={keywords} />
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
