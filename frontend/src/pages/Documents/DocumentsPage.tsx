// pages/Documents/DocumentsPage.tsx — 자료 올리기 (피그마 v3-B · 자료 올리기)
// 왼쪽: 1. 자료 올리기 · 2. 핵심 키워드 정리 / 오른쪽: 3. 발표 조건 · 다음 단계 / 제목 오른쪽: 진행 칩
import { useState } from 'react';
import { useParams } from 'react-router';
import { Loading, PageHero } from '@/components';
import { ProposalSwitch } from '@/layouts/ProposalSwitch';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import shared from '@/pages/Rehearsal/shared.module.css';
import { useDocumentsQuery, useUploadDocumentMutation } from '@/queries/documents';
import { useKeyMessagesQuery, useSaveKeyMessagesMutation } from '@/queries/keyMessages';
import { useProposalQuery } from '@/queries/proposals';
import type { DocumentType } from '@/types/api';
import { parseId } from '@/utils/params';
import { ConditionsCard } from './components/ConditionsCard';
import { KeywordsCard } from './components/KeywordsCard';
import { NextStepCard } from './components/NextStepCard';
import { UploadCard, type UploadError } from './components/UploadCard';
import { countUploaded, findDocument } from './documentRows';
import { withAdded, withRemoved } from './keywordList';
import { getProgressText } from './sideCards';
import styles from './DocumentsPage.module.css';

export function DocumentsPage() {
  const proposalId = parseId(useParams().proposalId);
  if (proposalId === null) return <NotFoundPage />;
  return <Documents proposalId={proposalId} />;
}

function Documents({ proposalId }: { proposalId: number }) {
  const { data: documents, error, isPending } = useDocumentsQuery(proposalId);
  const { data: proposal } = useProposalQuery(proposalId); // 받기 전에는 undefined → 발표 조건이 '미정'

  // 자료 올리기
  const upload = useUploadDocumentMutation(proposalId);
  const uploadingType = upload.isPending ? upload.variables.type : null; // 지금 올리는 중인 종류
  const [uploadError, setUploadError] = useState<UploadError | null>(null); // 줄 아래 빨간 문장

  function handleUpload(type: DocumentType, file: File) {
    setUploadError(null); // 지난 실패 문장을 지우고 다시 올림
    upload.mutate(
      { type, file },
      { onError: (error) => setUploadError({ type, message: error.message }) },
    );
  }

  // 핵심 키워드 — 받기 전에는 빈 목록. 더하거나 지울 때마다 목록을 통째로 저장
  const keyMessages = useKeyMessagesQuery(proposalId);
  const keywords = keyMessages.data ?? [];
  const saveKeywords = useSaveKeyMessagesMutation(proposalId);
  const keywordError = keyMessages.error?.message ?? saveKeywords.error?.message ?? null;

  function handleAddKeyword(text: string) {
    saveKeywords.mutate(withAdded(keywords, text));
  }

  function handleRemoveKeyword(id: number) {
    saveKeywords.mutate(withRemoved(keywords, id));
  }

  // 훅을 모두 부른 뒤에 돌려줌 (받는 중 · 못 받음)
  if (isPending) return <Loading />;
  if (error) return <p className={shared.error}>{error.message}</p>;

  const hasSlides = findDocument(documents, 'SLIDES') !== undefined;

  return (
    <PageHero
      eyebrow={<ProposalSwitch proposalId={proposalId} />}
      title="발표 자료를 올려 주세요"
      subtitle="PPT를 올리면 장표를 읽어 발표 스크립트 초안을 써 드려요."
      actionsAtBottom
      actions={
        <span className={styles.meta}>
          진행 <strong>{getProgressText(countUploaded(documents), keywords.length)}</strong>
        </span>
      }
    >
      <div className={styles.row}>
        <div className={styles.main}>
          <UploadCard
            documents={documents}
            uploadingType={uploadingType}
            uploadError={uploadError}
            onUpload={handleUpload}
          />
          <KeywordsCard
            keywords={keywords}
            isSaving={saveKeywords.isPending || keyMessages.isPending}
            errorMessage={keywordError}
            onAdd={handleAddKeyword}
            onRemove={handleRemoveKeyword}
          />
        </div>
        <div className={styles.side}>
          <ConditionsCard
            presentationMinutes={proposal?.presentationMinutes}
            qaMinutes={proposal?.qaMinutes}
          />
          <NextStepCard proposalId={proposalId} hasSlides={hasSlides} />
        </div>
      </div>
    </PageHero>
  );
}
