// pages/Overview/components/OverviewSidePanel.tsx — 개요 왼쪽 패널: 제안 정보 + 문서 올리기
import type { DocumentResponse, DocumentType } from '@/types/api';
import { DOCUMENT_TYPES, findDocument } from '../documentMeta';
import { DocumentUploadRow } from './DocumentUploadRow';
import styles from './OverviewSidePanel.module.css';

interface OverviewSidePanelProps {
  documents: DocumentResponse[];
  uploadingType: DocumentType | null; // 지금 올리는 중인 종류
  onUpload: (type: DocumentType, file: File) => void;
  onStartAnalysis: () => void;
}

interface SectionTitleProps {
  number: number;
  title: string;
}

function SectionTitle({ number, title }: SectionTitleProps) {
  return (
    <div className={styles.section}>
      <span className={styles.number}>{number}</span>
      <h2 className={styles.title}>{title}</h2>
    </div>
  );
}

interface FieldProps {
  label: string;
  value: string;
}

function Field({ label, value }: FieldProps) {
  return (
    <div className={styles.field}>
      <span className={styles.label}>{label}</span>
      <span className={styles.value}>{value}</span>
    </div>
  );
}

export function OverviewSidePanel({
  documents,
  uploadingType,
  onUpload,
  onStartAnalysis,
}: OverviewSidePanelProps) {
  return (
    <>
      <SectionTitle number={1} title="제안 정보" />
      {/* 제안 이름·발주처·발표일은 제안 상세 API가 생기면 채움 */}
      <Field label="제안 이름" value="—" />
      <div className={styles.fieldRow}>
        <Field label="발주처" value="—" />
        <Field label="제안 발표" value="—" />
      </div>

      <SectionTitle number={2} title="문서" />
      <div className={styles.segment}>
        <span className={`${styles.pill} ${styles.pillActive}`}>파일 업로드</span>
        {/* 문서함에서 선택은 중간점검 이후 */}
        <button type="button" className={styles.pill} disabled>
          문서함에서 선택
        </button>
      </div>
      {DOCUMENT_TYPES.map((type) => (
        <DocumentUploadRow
          key={type}
          type={type}
          document={findDocument(documents, type)}
          isUploading={uploadingType === type}
          disabled={uploadingType !== null}
          onUpload={onUpload}
        />
      ))}
      <p className={styles.note}>
        세 문서를 올리면 RFP 분석이 열려요. 문서는 사내 클라우드에 암호화 저장돼요.
      </p>

      <button type="button" className={styles.cta} onClick={onStartAnalysis}>
        ⚡ 문서 읽고 RFP 분석 시작
      </button>
    </>
  );
}
