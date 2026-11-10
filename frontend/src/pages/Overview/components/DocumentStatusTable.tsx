// pages/Overview/components/DocumentStatusTable.tsx — 문서 종류별 버전·분량·추출 상태 표
import { Badge } from '@/components';
import type { BadgeLevel, DocumentResponse, ExtractStatus } from '@/types/api';
import { DOCUMENT_META, DOCUMENT_TYPES, findDocument, formatPageCount } from '../documentMeta';
import styles from './DocumentStatusTable.module.css';

interface DocumentStatusTableProps {
  documents: DocumentResponse[];
}

interface StatusBadge {
  level: BadgeLevel | null;
  text: string;
}

const STATUS_BADGE: Record<ExtractStatus, StatusBadge> = {
  PENDING: { level: 'WARN', text: '추출 중' },
  DONE: { level: 'GOOD', text: '완료' },
  FAILED: { level: 'BAD', text: '실패' },
};
const MISSING_BADGE: StatusBadge = { level: null, text: '없음' };

export function DocumentStatusTable({ documents }: DocumentStatusTableProps) {
  return (
    <div className={styles.wrap}>
      <table className={styles.table}>
        <thead>
          <tr>
            <th className={styles.name}>문서</th>
            <th className={styles.version}>버전</th>
            <th className={styles.pages}>분량</th>
            <th>추출</th>
          </tr>
        </thead>
        <tbody>
          {DOCUMENT_TYPES.map((type) => {
            const document = findDocument(documents, type);
            const badge =
              document === undefined ? MISSING_BADGE : STATUS_BADGE[document.extractStatus];

            return (
              <tr key={type}>
                <th scope="row">{DOCUMENT_META[type].label}</th>
                <td>{document === undefined ? '—' : `v${document.version}`}</td>
                <td>{document === undefined ? '—' : formatPageCount(document)}</td>
                <td>
                  <Badge level={badge.level} text={badge.text} />
                </td>
              </tr>
            );
          })}
          {/* 발표 영상(선택)은 중간점검 이후 */}
          <tr>
            <th scope="row">발표 영상</th>
            <td>—</td>
            <td>—</td>
            <td>
              <Badge level={null} text="선택" />
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}
