// pages/Overview/OverviewPage.tsx — 개요 화면: 문서 3종을 올리고 상태를 확인
import { useParams } from 'react-router';
import { Button, Card, Loading, PaneBody, SplitPane, Toast } from '@/components';
import { useToast } from '@/hooks/useToast';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { useDocumentsQuery, useUploadDocumentMutation } from '@/queries/documents';
import type { DocumentType } from '@/types/api';
import { parseId } from '@/utils/params';
import { DocumentStatusTable } from './components/DocumentStatusTable';
import { NextStepList } from './components/NextStepList';
import { OverviewSidePanel } from './components/OverviewSidePanel';
import { RfpSummary } from './components/RfpSummary';
import { DOCUMENT_TYPES, findDocument } from './documentMeta';
import styles from './OverviewPage.module.css';

const INCOMPLETE_MESSAGE = '문서 3개를 모두 올려 주세요';
const RFP_NOT_READY_MESSAGE = 'RFP 분석은 준비 중이에요';

export function OverviewPage() {
  const proposalId = parseId(useParams().proposalId);

  if (proposalId === null) return <NotFoundPage />;
  return <OverviewContent proposalId={proposalId} />;
}

interface OverviewContentProps {
  proposalId: number;
}

function OverviewContent({ proposalId }: OverviewContentProps) {
  const { toast, showToast } = useToast();
  const { data: documents, error, isPending } = useDocumentsQuery(proposalId);
  const uploadMutation = useUploadDocumentMutation(proposalId);

  if (isPending) return <Loading />;
  if (error) return <p className={styles.error}>{error.message}</p>;

  const uploadingType = uploadMutation.isPending ? uploadMutation.variables.type : null;
  const isComplete = DOCUMENT_TYPES.every((type) => findDocument(documents, type) !== undefined);

  function handleUpload(type: DocumentType, file: File) {
    uploadMutation.mutate(
      { type, file },
      { onError: (uploadError) => showToast(uploadError.message) },
    );
  }

  // RFP 분석 화면은 중간점검 이후라, 문서가 다 있어도 안내만 띄움
  function handleGoRfp() {
    showToast(isComplete ? RFP_NOT_READY_MESSAGE : INCOMPLETE_MESSAGE);
  }

  return (
    <SplitPane
      left={
        <OverviewSidePanel
          documents={documents}
          uploadingType={uploadingType}
          onUpload={handleUpload}
          onStartAnalysis={handleGoRfp}
        />
      }
    >
      <PaneBody
        footer={
          <>
            <span>문서 3종 · 발표 영상 선택</span>
            <div className={styles.footerActions}>
              {/* 문서 3종을 한 번에 바꾸는 창은 중간점검 이후 */}
              <Button variant="outline" disabled onClick={() => {}}>
                문서 바꾸기
              </Button>
              <Button variant={isComplete ? 'primary' : 'outline'} onClick={handleGoRfp}>
                RFP 분석으로 →
              </Button>
            </div>
          </>
        }
      >
        <h1 className={styles.title}>제안 개요</h1>
        <RfpSummary />
        <div className={styles.cards}>
          <Card title="다음에 할 일">
            <NextStepList currentIndex={isComplete ? 1 : 0} />
          </Card>
          <Card title="문서 상태">
            <DocumentStatusTable documents={documents} />
          </Card>
        </div>
      </PaneBody>
      {toast !== null && <Toast message={toast} />}
    </SplitPane>
  );
}
