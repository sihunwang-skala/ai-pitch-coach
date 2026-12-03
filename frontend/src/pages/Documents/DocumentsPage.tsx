// pages/Documents/DocumentsPage.tsx — 자료 올리기 (피그마 v3-B · 자료 올리기)
// 왼쪽: 1. 자료 올리기 · 2. 핵심 키워드 정리 / 오른쪽: 3. 발표 조건 · 다음 단계
import { useState } from 'react';
import { useParams } from 'react-router';
import { PageHero } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import shared from '@/pages/Rehearsal/shared.module.css';
import {
  useDeleteDocumentMutation,
  useDocumentsQuery,
  useUploadDocumentMutation,
} from '@/queries/documents';
import {
  useKeyMessagesQuery,
  useSaveKeyMessagesMutation,
  useSuggestKeyMessagesMutation,
} from '@/queries/keyMessages';
import { useProposalQuery } from '@/queries/proposals';
import type { DocumentResponse, DocumentType } from '@/types/api';
import { parseId } from '@/utils/params';
import { ConditionsCard } from './components/ConditionsCard';
import { DocumentsSkeleton } from './components/DocumentsSkeleton';
import { KeywordsCard } from './components/KeywordsCard';
import { NextStepCard } from './components/NextStepCard';
import { ReplaceSlidesDialog } from './components/ReplaceSlidesDialog';
import { ScriptImportRow } from './components/ScriptImportRow';
import { UploadCard, type RowError } from './components/UploadCard';
import { checkDocumentSize, isScriptRequired, uploadRows } from './documentRows';
import { useRequirementContext } from './useRequirementContext';
import { hasSuggestion, withAdded, withRemoved, withSuggestions } from './keywordList';
import styles from './DocumentsPage.module.css';

// 위 제목 줄 부제 — 진짜 화면과 받는 중(회색 자리) 화면이 같이 씀
const SUBTITLE =
  '제안서와 발표 자료(PPT)를 올리면 발표 스크립트 초안을 만들어 드려요. 발표 대본이 있으면 같이 올려 주세요.';

export function DocumentsPage() {
  const proposalId = parseId(useParams().proposalId);
  if (proposalId === null) return <NotFoundPage />;
  return <Documents proposalId={proposalId} />;
}

function Documents({ proposalId }: { proposalId: number }) {
  const { data: documents, error, isPending } = useDocumentsQuery(proposalId);
  const { data: proposal } = useProposalQuery(proposalId); // 받기 전에는 undefined → 발표 조건이 '미정'
  const requirement = useRequirementContext(proposalId); // 제안 전략마다 필수 자료가 다름 (12/3)
  const strategy = requirement.context.strategy;

  // 자료 올리기 · 지우기
  const upload = useUploadDocumentMutation(proposalId);
  const remove = useDeleteDocumentMutation(proposalId);
  const uploadingType = upload.isPending ? upload.variables.type : null; // 지금 올리는 중인 종류
  const [rowError, setRowError] = useState<RowError | null>(null); // 줄 아래 빨간 문장

  function handleUpload(type: DocumentType, file: File) {
    setRowError(null); // 지난 실패 문장을 지우고 다시 올림
    // 너무 큰 파일은 업로드 주소도 받지 않고 바로 알림
    const sizeError = checkDocumentSize(type, file.size);
    if (sizeError !== null) {
      setRowError({ type, message: sizeError });
      return;
    }
    upload.mutate(
      { type, file },
      { onError: (error) => setRowError({ type, message: error.message }) },
    );
  }

  // 발표 자료는 지우면 써 둔 스크립트도 지워져서, ✕를 누르면 확인 창부터 띄움 (값이 있으면 창이 열린 것)
  const [slidesToReplace, setSlidesToReplace] = useState<DocumentResponse | null>(null);

  function deleteDocument(document: DocumentResponse) {
    setRowError(null);
    remove.mutate(document.id, {
      onError: (error) => setRowError({ type: document.type, message: error.message }),
    });
  }

  function handleDelete(document: DocumentResponse) {
    if (document.type === 'SLIDES') {
      setSlidesToReplace(document);
      return;
    }
    deleteDocument(document);
  }

  function handleConfirmReplace() {
    if (slidesToReplace === null) return;
    deleteDocument(slidesToReplace);
    setSlidesToReplace(null);
  }

  // 핵심 키워드 — 받기 전에는 빈 목록. 더하거나 지울 때마다 목록을 통째로 저장
  const keyMessages = useKeyMessagesQuery(proposalId);
  const keywords = keyMessages.data ?? [];
  const saveKeywords = useSaveKeyMessagesMutation(proposalId);
  const suggest = useSuggestKeyMessagesMutation(proposalId);
  // AI 추천이 새로 넣을 키워드를 하나도 못 줬을 때 (저장하지 않고 이 문장만 보여 줌)
  const [noSuggestion, setNoSuggestion] = useState(false);
  const keywordError =
    keyMessages.error?.message ??
    suggest.error?.message ??
    saveKeywords.error?.message ??
    (noSuggestion ? '자료에서 추천할 키워드를 찾지 못했어요' : null);

  function handleAddKeyword(text: string) {
    setNoSuggestion(false);
    saveKeywords.mutate(withAdded(keywords, text));
  }

  function handleRemoveKeyword(id: number) {
    setNoSuggestion(false);
    saveKeywords.mutate(withRemoved(keywords, id));
  }

  // AI 추천: 후보를 받아 직접 추가한 줄 아래에 추천 줄로 넣고 저장 (받는 동안 목록은 못 고침)
  // 새로 넣을 추천이 하나도 없으면(엔진이 빈 목록을 줌 등) 저장하지 않음 — 저장하면 예전 추천 줄이 다 지워짐 (#146 승민 님)
  function handleDraftKeywords() {
    saveKeywords.reset(); // 지난 저장 실패 문장을 지움
    setNoSuggestion(false);
    suggest.mutate(undefined, {
      onSuccess: (suggestions) => {
        const next = withSuggestions(keywords, suggestions);
        if (!hasSuggestion(next)) {
          setNoSuggestion(true);
          return;
        }
        saveKeywords.mutate(next);
      },
    });
  }

  // 위 제목 줄은 받는 중에도 그대로 보여 줌
  const hero = {
    eyebrow: <ProposalSwitch proposalId={proposalId} />,
    title: '발표 자료를 올려 주세요',
    subtitle: SUBTITLE,
  };

  // 훅을 모두 부른 뒤에 돌려줌 (받는 중: 카드 자리를 회색으로 · 못 받음)
  if (isPending) {
    return (
      <PageHero {...hero}>
        <DocumentsSkeleton />
      </PageHero>
    );
  }
  if (error) return <p className={shared.error}>{error.message}</p>;

  return (
    <PageHero {...hero}>
      <div className={styles.row}>
        <div className={styles.main}>
          <UploadCard
            rows={uploadRows(strategy)}
            documents={documents}
            uploadingType={uploadingType}
            busy={upload.isPending || remove.isPending}
            rowError={rowError}
            onUpload={handleUpload}
            onDelete={handleDelete}
            extraRow={
              <ScriptImportRow
                proposalId={proposalId}
                hasSlides={documents.some((document) => document.type === 'SLIDES')}
                disabled={upload.isPending || remove.isPending}
                required={isScriptRequired(strategy)}
              />
            }
          />
          <KeywordsCard
            keywords={keywords}
            isSaving={saveKeywords.isPending || keyMessages.isPending || suggest.isPending}
            isDrafting={suggest.isPending}
            errorMessage={keywordError}
            onAdd={handleAddKeyword}
            onRemove={handleRemoveKeyword}
            onDraft={handleDraftKeywords}
          />
        </div>
        <div className={styles.side}>
          <ConditionsCard
            presentationMinutes={proposal?.presentationMinutes}
            qaMinutes={proposal?.qaMinutes}
          />
          <NextStepCard
            proposalId={proposalId}
            documents={documents}
            requirement={requirement.context}
          />
        </div>
      </div>
      {slidesToReplace !== null && (
        <ReplaceSlidesDialog
          fileName={slidesToReplace.fileName}
          onConfirm={handleConfirmReplace}
          onClose={() => setSlidesToReplace(null)}
        />
      )}
    </PageHero>
  );
}
